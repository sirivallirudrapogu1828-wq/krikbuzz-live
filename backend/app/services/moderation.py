import logging
import re
import time
from collections import defaultdict, deque
from typing import Deque, Dict, Tuple

from app.config import get_settings
from app.services.ai_service import call_gemini

logger = logging.getLogger("krikbuzz.moderation")


class SlidingWindowRateLimiter:
    """Thread/async-safe per-user sliding-window rate limiter (5 msgs / 10s)."""

    def __init__(self):
        self._events: Dict[str, Deque[float]] = defaultdict(deque)

    def check_and_record(
        self,
        user_id: str,
        limit: int | None = None,
        window_seconds: int | None = None,
    ) -> Tuple[bool, int]:
        """Return (allowed, retry_after_seconds)."""
        settings = get_settings()
        max_count = limit if limit is not None else settings.chat_rate_limit_count
        window = window_seconds if window_seconds is not None else settings.chat_rate_limit_window_seconds
        now = time.monotonic()
        cutoff = now - window

        dq = self._events[user_id]
        while dq and dq[0] <= cutoff:
            dq.popleft()

        if len(dq) >= max_count:
            retry_after = max(1, int(window - (now - dq[0])) + 1)
            return False, retry_after

        dq.append(now)
        return True, 0

    def reset(self) -> None:
        self._events.clear()


rate_limiter = SlidingWindowRateLimiter()


# Strong local safety baseline (runs even when Gemini API key is missing or slow)
_BLOCKED_PATTERNS = [
    re.compile(r"\b(kill you|murder you|i will kill|hurt you|stab you|shoot you|die bitch|go die|kys)\b", re.I),
    re.compile(r"\b(fuck|fucking|fucker|motherfucker|bitch|asshole|bastard|slut|whore|cunt|dickhead|bullshit)\b", re.I),
    re.compile(r"\b(idiot|moron|stupid bastard|loser go die|scumbag|trash human|hate all|terrorist)\b", re.I),
    re.compile(r"\b(nigger|nigga|faggot|retard|chink|paki|kike)\b", re.I),
    re.compile(r"\b(hate speech|lynch|rape|molest|bomb threat|shoot up)\b", re.I),
]


def _local_moderation_check(text: str) -> Tuple[bool, str]:
    normalized = " ".join(text.lower().split())
    for pat in _BLOCKED_PATTERNS:
        if pat.search(normalized):
            return False, "Message violates community safety guidelines (abusive, hateful, or threatening content)."
    # Excessively loud/aggressive spam heuristics could be added without harming enthusiastic sports talk
    return True, "safe"


async def moderate_chat_message(text: str) -> Dict[str, object]:
    """Moderate fan chat using local safety filter + Google Gemini classifier."""
    local_ok, local_reason = _local_moderation_check(text)
    if not local_ok:
        return {"allowed": False, "reason": local_reason, "provider": "safety-filter"}

    settings = get_settings()
    if settings.gemini_api_key:
        prompt = (
            "Classify the following live cricket fan chat message for moderation.\n"
            "Block ONLY if it contains abuse, profanity, hate speech, harassment, slurs, "
            "threats of violence, sexual explicit content, or dangerous content.\n"
            "Normal cricket excitement (e.g., 'What a shot!', 'Come on India!', 'Oh no, wicket!') is SAFE.\n"
            'Respond strictly with JSON: {"allowed": true|false, "reason": "short reason"}\n\n'
            f"Message: {text}"
        )
        raw = await call_gemini(
            prompt,
            system_instruction="You are a strict, fair chat safety moderator. Output raw JSON only.",
            max_tokens=80,
            temperature=0.0,
            retries=1,
        )
        if raw:
            try:
                # Strip markdown fences if present
                cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.I)
                import json

                parsed = json.loads(cleaned)
                allowed = bool(parsed.get("allowed", True))
                reason = str(parsed.get("reason", "Moderation check complete"))
                return {"allowed": allowed, "reason": reason, "provider": "gemini"}
            except Exception as exc:
                logger.warning("Could not parse Gemini moderation response (%s): %s", exc, raw[:120])

    return {"allowed": True, "reason": "safe", "provider": "safety-filter"}
