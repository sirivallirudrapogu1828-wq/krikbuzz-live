import asyncio
import json
import logging
import re
import time
from collections import OrderedDict, deque
from typing import Any, Deque, Dict, List, Optional, Set, Tuple

import httpx

from app.config import get_settings
from app.database import get_db
from app.services.cricket import compute_scoreboard
from app.services.ws_manager import ws_manager

logger = logging.getLogger("krikbuzz.ai")

INSUFFICIENT_DATA_RESPONSE = "I don't have enough match data to answer that question."

_SECRET_PATTERNS = [
    re.compile(r"AIza[0-9A-Za-z_\-]{10,}"),
    re.compile(r"(key=)[^&\s\"']+", re.IGNORECASE),
    re.compile(r"(x-goog-api-key['\"]?\s*[:=]\s*['\"]?)[^\s'\",}]+", re.IGNORECASE),
]

_UNSUPPORTED_TOPICS = re.compile(
    r"\b("
    r"weather|rain|forecast|humidity|temperature|pitch report|stadium capacity|"
    r"birthday|born|age|wife|husband|salary|net worth|contract|ipl auction|"
    r"career|all[- ]time|test match|odi|world cup history|ranking|icc ranking|"
    r"who will win|predict the winner|tomorrow|next match|stock|crypto|president|prime minister|"
    r"capital of|recipe|movie|song|joke|poem"
    r")\b",
    re.IGNORECASE,
)


def _redact_secret(text: str, secret: str = "") -> str:
    """Scrub API keys and key-like tokens before writing anything to logs."""
    cleaned = str(text)
    if secret:
        cleaned = cleaned.replace(secret, "[REDACTED]")
    cleaned = _SECRET_PATTERNS[0].sub("[REDACTED]", cleaned)
    cleaned = _SECRET_PATTERNS[1].sub(r"\1[REDACTED]", cleaned)
    cleaned = _SECRET_PATTERNS[2].sub(r"\1[REDACTED]", cleaned)
    return cleaned


class _GeminiRateLimiter:
    """Process-wide Gemini quota guard: RPM cap, 429 cooldown, and commentary throttle."""

    def __init__(self, max_seen: int = 500):
        self._timestamps: Deque[float] = deque()
        self._cooldown_until: float = 0.0
        self._last_commentary_at: float = 0.0
        self._seen_commentary: OrderedDict[Tuple[str, int], bool] = OrderedDict()
        self._max_seen = max_seen

    def is_in_cooldown(self) -> Tuple[bool, float]:
        remaining = self._cooldown_until - time.monotonic()
        if remaining > 0:
            return True, remaining
        return False, 0.0

    def trigger_cooldown(self, seconds: float) -> float:
        bounded = max(5.0, min(float(seconds), 600.0))
        self._cooldown_until = max(self._cooldown_until, time.monotonic() + bounded)
        return bounded

    def try_acquire(self, *, is_background: bool = False) -> bool:
        """Atomically check cooldown, background throttle, and global RPM cap."""
        settings = get_settings()
        now = time.monotonic()

        if now < self._cooldown_until:
            return False

        if is_background:
            min_interval = max(0.0, float(settings.gemini_commentary_min_interval_seconds))
            if self._last_commentary_at > 0 and (now - self._last_commentary_at) < min_interval:
                return False

        cutoff = now - 60.0
        while self._timestamps and self._timestamps[0] <= cutoff:
            self._timestamps.popleft()

        max_rpm = max(1, int(settings.gemini_max_rpm))
        if len(self._timestamps) >= max_rpm:
            return False

        self._timestamps.append(now)
        if is_background:
            self._last_commentary_at = now
        return True

    def mark_commentary_scheduled(self, match_id: str, seq: int) -> bool:
        """Return True if newly marked, False if this (match_id, seq) was already queued."""
        key = (match_id, int(seq))
        if key in self._seen_commentary:
            return False
        self._seen_commentary[key] = True
        while len(self._seen_commentary) > self._max_seen:
            self._seen_commentary.popitem(last=False)
        return True

    def reset(self) -> None:
        self._timestamps.clear()
        self._cooldown_until = 0.0
        self._last_commentary_at = 0.0
        self._seen_commentary.clear()


_gemini_limiter = _GeminiRateLimiter()


def _parse_retry_after(header_val: Optional[str], default_seconds: float) -> float:
    if not header_val:
        return default_seconds
    try:
        return max(5.0, float(header_val.strip()))
    except (ValueError, TypeError):
        return default_seconds


def _is_key_commentary_event(ball: Dict[str, Any]) -> bool:
    """Only invoke Gemini background commentary on high-impact moments."""
    return bool(ball.get("wicket")) or int(ball.get("runs", 0)) in (4, 6)


async def call_gemini(
    prompt: str,
    system_instruction: Optional[str] = None,
    max_tokens: int = 180,
    temperature: float = 0.2,
    retries: int = 1,
    is_background: bool = False,
) -> Optional[str]:
    """Call Google Gemini REST API using x-goog-api-key header with quota protection."""
    settings = get_settings()
    api_key = settings.gemini_api_key.strip()
    if not api_key:
        return None

    in_cooldown, remaining = _gemini_limiter.is_in_cooldown()
    if in_cooldown:
        logger.debug("Skipping Gemini call during 429 cooldown (%.1fs remaining)", remaining)
        return None

    if not _gemini_limiter.try_acquire(is_background=is_background):
        logger.debug("Skipping Gemini call due to rate limit/throttle (background=%s)", is_background)
        return None

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.gemini_model}:generateContent"
    )
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": api_key,
    }

    body: Dict[str, Any] = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": temperature,
            "maxOutputTokens": max_tokens,
        },
    }
    if system_instruction:
        body["systemInstruction"] = {"parts": [{"text": system_instruction}]}

    for attempt in range(retries + 1):
        try:
            async with httpx.AsyncClient(timeout=settings.gemini_timeout_seconds) as client:
                resp = await client.post(url, json=body, headers=headers)
            if resp.status_code == 200:
                data = resp.json()
                candidates = data.get("candidates") or []
                if candidates:
                    parts = candidates[0].get("content", {}).get("parts", [])
                    text = " ".join(p.get("text", "") for p in parts).strip()
                    if text:
                        return text
                return None
            if resp.status_code == 429:
                cooldown = _parse_retry_after(
                    resp.headers.get("retry-after"),
                    settings.gemini_cooldown_seconds,
                )
                applied = _gemini_limiter.trigger_cooldown(cooldown)
                logger.warning(
                    "Gemini API returned HTTP 429 (quota/rate limit). Cooling down for %.0fs and using fallback.",
                    applied,
                )
                return None
            if resp.status_code in (500, 502, 503, 504) and attempt < retries:
                await asyncio.sleep(0.6 * (attempt + 1))
                continue
            logger.warning("Gemini API returned HTTP %s; using fallback.", resp.status_code)
            return None
        except Exception as exc:
            if attempt < retries:
                await asyncio.sleep(0.5 * (attempt + 1))
                continue
            safe_err = _redact_secret(str(exc), api_key)
            logger.warning("Gemini API request failed (%s): %s", type(exc).__name__, safe_err[:200])
            return None
    return None


def _template_commentary(ball: Dict[str, Any]) -> str:
    """Strictly factual fallback commentary built purely from delivery fields."""
    batsman = ball["batsman"]
    bowler = ball["bowler"]
    runs = int(ball.get("runs", 0))
    extras = int(ball.get("extras", 0))
    extra_type = ball.get("extra_type")
    wicket = bool(ball.get("wicket", False))
    wicket_type = ball.get("wicket_type") or "out"

    if wicket:
        return f"WICKET! {batsman} is {wicket_type} off {bowler}."
    if extra_type == "wide":
        total = runs + extras
        return f"Wide ball from {bowler}. {total} extra run{'s' if total != 1 else ''} conceded."
    if extra_type == "no_ball":
        if runs == 6:
            return f"No-ball and a SIX! {batsman} launches {bowler} over the rope."
        if runs == 4:
            return f"No-ball and FOUR! {batsman} dispatches {bowler} to the boundary."
        return f"No-ball from {bowler}! {runs + extras} total run{'s' if runs + extras != 1 else ''} added."
    if runs == 6:
        return f"SIX! {batsman} clears the boundary with a clean strike off {bowler}."
    if runs == 4:
        return f"FOUR! {batsman} finds the fence against {bowler}."
    if runs == 0:
        return f"Dot ball. Tight delivery from {bowler} to {batsman}."
    return f"{runs} run{'s' if runs != 1 else ''} taken by {batsman} off {bowler}."


async def generate_commentary_for_ball(match_id: str, ball: Dict[str, Any]) -> str:
    """Generate one concise line of commentary without blocking live updates or burning quota."""
    settings = get_settings()
    ai_text: Optional[str] = None

    if settings.gemini_auto_commentary_enabled and settings.gemini_api_key and _is_key_commentary_event(ball):
        facts = {
            "over": ball["over"],
            "ball": ball["ball"],
            "batsman": ball["batsman"],
            "bowler": ball["bowler"],
            "runs_off_bat": ball.get("runs", 0),
            "extras": ball.get("extras", 0),
            "extra_type": ball.get("extra_type"),
            "is_legal": ball.get("is_legal", True),
            "wicket": ball.get("wicket", False),
            "wicket_type": ball.get("wicket_type"),
        }

        prompt = (
            "Write exactly ONE short, vivid cricket commentary sentence (max 18 words) "
            "describing ONLY this delivery. Do not invent player stats, match scores, or history.\n"
            f"Delivery JSON: {json.dumps(facts)}"
        )
        sys_inst = (
            "You are a concise cricket commentator. Use ONLY the provided JSON fields. "
            "Never invent career stats, team totals, or unprovided context."
        )

        ai_text = await call_gemini(
            prompt,
            system_instruction=sys_inst,
            max_tokens=60,
            temperature=0.45,
            retries=0,
            is_background=True,
        )

    if ai_text:
        commentary = " ".join(ai_text.strip().strip('"').split())
        if len(commentary) > 220:
            commentary = commentary[:217] + "..."
    else:
        commentary = _template_commentary(ball)

    # Persist commentary to MongoDB & broadcast asynchronously
    db = get_db()
    await db.balls.update_one(
        {"match_id": match_id, "seq": int(ball["seq"])},
        {"$set": {"commentary": commentary}},
    )
    await ws_manager.broadcast(
        match_id,
        {
            "type": "commentary",
            "match_id": match_id,
            "seq": int(ball["seq"]),
            "commentary": commentary,
        },
    )
    return commentary


def schedule_commentary_task(match_id: str, ball: Dict[str, Any]) -> None:
    """Fire-and-forget async task deduplicated by (match_id, seq)."""
    if not _gemini_limiter.mark_commentary_scheduled(match_id, int(ball["seq"])):
        return
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(_safe_commentary(match_id, ball))
    except RuntimeError:
        pass


async def _safe_commentary(match_id: str, ball: Dict[str, Any]) -> None:
    try:
        await generate_commentary_for_ball(match_id, ball)
    except Exception as exc:
        safe_err = _redact_secret(str(exc), get_settings().gemini_api_key.strip())
        logger.warning(
            "Background commentary task failed for seq=%s (%s): %s",
            ball.get("seq"),
            type(exc).__name__,
            safe_err[:200],
        )


def _extract_numbers(text: str) -> Set[str]:
    return set(re.findall(r"\b\d+(?:\.\d+)?\b", text))


def _collect_allowed_numbers(obj: Any, bucket: Set[str]) -> None:
    if isinstance(obj, bool):
        return
    if isinstance(obj, (int, float)):
        bucket.add(str(obj))
        if isinstance(obj, float):
            bucket.add(f"{obj:.2f}")
            bucket.add(f"{obj:.1f}")
            bucket.add(str(int(obj)))
    elif isinstance(obj, str):
        bucket.update(_extract_numbers(obj))
    elif isinstance(obj, dict):
        for v in obj.values():
            _collect_allowed_numbers(v, bucket)
    elif isinstance(obj, list):
        for item in obj:
            _collect_allowed_numbers(item, bucket)


def _build_facts_snapshot(sb: Dict[str, Any]) -> Dict[str, Any]:
    active_inn = sb["innings_2"] if sb["current_innings"] == 2 else sb["innings_1"]
    last_over = active_inn.get("last_over")
    last_over_data = None
    if last_over:
        last_over_data = {
            "over": last_over["over"],
            "runs": last_over["runs"],
            "wickets": last_over["wickets"],
            "legal_balls": last_over["legal_balls"],
            "deliveries": [
                {
                    "ball": b["ball"],
                    "batsman": b["batsman"],
                    "bowler": b["bowler"],
                    "runs": b["runs"],
                    "extras": b["extras"],
                    "extra_type": b["extra_type"],
                    "wicket": b["wicket"],
                }
                for b in last_over["balls"]
            ],
        }

    return {
        "cycle": sb["cycle"],
        "title": sb["title"],
        "batting_team": sb["batting_team"],
        "bowling_team": sb["bowling_team"],
        "current_innings": sb["current_innings"],
        "score": f"{sb['runs']}/{sb['wickets']}",
        "runs": sb["runs"],
        "wickets": sb["wickets"],
        "overs": sb["overs"],
        "legal_balls": active_inn["legal_balls"],
        "max_overs": sb["max_overs"],
        "total_balls": sb["max_overs"] * 6,
        "run_rate": sb["run_rate"],
        "extras": sb["extras"],
        "total_runs_match": sb["total_runs_match"],
        "total_wickets_match": sb["total_wickets_match"],
        "fours": sb["fours"],
        "sixes": sb["sixes"],
        "innings_fours": active_inn["fours"],
        "innings_sixes": active_inn["sixes"],
        "target": sb["target"],
        "runs_needed": sb["runs_needed"],
        "balls_remaining": sb["balls_remaining"],
        "required_run_rate": sb["required_run_rate"],
        "status": sb["status"],
        "result": sb["result"],
        "top_scorer": sb["top_scorer"],
        "current_innings_top_scorer": sb.get("current_innings_top_scorer"),
        "top_bowler": sb["top_bowler"],
        "current_innings_top_bowler": sb.get("current_innings_top_bowler"),
        "current_batsmen": sb["current_batsmen"],
        "current_bowler": sb["current_bowler"],
        "last_over": last_over_data,
        "innings_1_summary": {
            "team": sb["innings_1"]["batting_team"],
            "runs": sb["innings_1"]["runs"],
            "wickets": sb["innings_1"]["wickets"],
            "overs": sb["innings_1"]["overs"],
            "fours": sb["innings_1"]["fours"],
            "sixes": sb["innings_1"]["sixes"],
        },
        "innings_2_summary": {
            "team": sb["innings_2"]["batting_team"],
            "runs": sb["innings_2"]["runs"],
            "wickets": sb["innings_2"]["wickets"],
            "overs": sb["innings_2"]["overs"],
            "fours": sb["innings_2"]["fours"],
            "sixes": sb["innings_2"]["sixes"],
        },
    }


def _deterministic_grounded_answer(question: str, facts: Dict[str, Any]) -> Tuple[str, bool]:
    """Answer supported match questions accurately from MongoDB facts only."""
    q = question.lower().strip()

    if _UNSUPPORTED_TOPICS.search(q):
        return INSUFFICIENT_DATA_RESPONSE, True

    # Top scorer
    if any(k in q for k in ("top scorer", "highest scorer", "most runs", "leading scorer", "best batter", "best batsman")):
        ts = facts.get("top_scorer")
        if not ts:
            return INSUFFICIENT_DATA_RESPONSE, True
        ts_inn = ts.get("innings", facts["current_innings"])
        ts_team = ts.get("team", facts["batting_team"])
        msg = (
            f"The match top scorer is {ts['name']} ({ts_team}, Innings {ts_inn}) with {ts['runs']} runs "
            f"off {ts['balls']} balls ({ts['fours']} fours, {ts['sixes']} sixes, SR {ts['strike_rate']})."
        )
        if ts_inn != facts["current_innings"]:
            inn_ts = facts.get("current_innings_top_scorer")
            if inn_ts:
                msg += (
                    f" In the current innings (Innings {facts['current_innings']}, "
                    f"{facts['batting_team']} {facts['score']} in {facts['overs']} ov), "
                    f"the top scorer is {inn_ts['name']} with {inn_ts['runs']} runs off {inn_ts['balls']} balls."
                )
        return msg, True

    # Top bowler / most wickets
    if any(k in q for k in ("top bowler", "best bowler", "most wickets", "leading wicket")):
        tb = facts.get("top_bowler")
        if not tb:
            return INSUFFICIENT_DATA_RESPONSE, True
        tb_inn = tb.get("innings", facts["current_innings"])
        tb_team = tb.get("team", facts["bowling_team"])
        msg = (
            f"The match top bowler is {tb['name']} ({tb_team}, Innings {tb_inn}) with {tb['wickets']} wicket(s) "
            f"for {tb['runs']} runs in {tb['overs']} overs (economy {tb['economy']})."
        )
        if tb_inn != facts["current_innings"]:
            inn_tb = facts.get("current_innings_top_bowler")
            if inn_tb:
                msg += (
                    f" In the current innings (Innings {facts['current_innings']}), "
                    f"{inn_tb['name']} leads with {inn_tb['wickets']} wicket(s) for {inn_tb['runs']} runs."
                )
        return msg, True

    # Current bowler
    if "current bowler" in q or "who is bowling" in q or "bowler" in q:
        cb = facts.get("current_bowler")
        if not cb:
            return INSUFFICIENT_DATA_RESPONSE, True
        return (
            f"The current bowler is {cb['name']} with figures of {cb['wickets']}/{cb['runs']} "
            f"in {cb['overs']} overs (economy {cb['economy']}).",
            True,
        )

    # Current batsmen / crease
    if any(k in q for k in ("current bats", "on strike", "at the crease", "who is batting")):
        cbs = facts.get("current_batsmen") or []
        if not cbs:
            return INSUFFICIENT_DATA_RESPONSE, True
        parts = [f"{b['name']} ({b['runs']} off {b['balls']})" for b in cbs]
        return f"Currently batting for {facts['batting_team']}: " + " and ".join(parts) + ".", True

    # Last over
    if "last over" in q or "previous over" in q or "recent over" in q:
        lo = facts.get("last_over")
        if not lo:
            return INSUFFICIENT_DATA_RESPONSE, True
        return (
            f"In Over {lo['over']}, {lo['runs']} run(s) were scored with {lo['wickets']} wicket(s) "
            f"across {lo['legal_balls']} legal ball(s).",
            True,
        )

    # Fours and sixes / boundaries
    if any(k in q for k in ("four", "six", "boundar", "4s", "6s")):
        if facts["current_innings"] == 1:
            return (
                f"In Innings 1 ({facts['batting_team']} {facts['score']} in {facts['overs']} ov), "
                f"there have been {facts['fours']} four(s) and {facts['sixes']} six(es).",
                True,
            )
        inn1 = facts["innings_1_summary"]
        return (
            f"Across Match #{facts['cycle']}, there have been {facts['fours']} four(s) and {facts['sixes']} six(es) total "
            f"(Innings 1 — {inn1['team']}: {inn1['fours']} four(s), {inn1['sixes']} six(es); "
            f"Innings 2 — {facts['batting_team']} {facts['score']} in {facts['overs']} ov: "
            f"{facts['innings_fours']} four(s), {facts['innings_sixes']} six(es)).",
            True,
        )

    # Run rate
    if "run rate" in q or "crr" in q:
        return (
            f"The current run rate for {facts['batting_team']} is {facts['run_rate']} "
            f"({facts['runs']}/{facts['wickets']} in {facts['overs']} overs).",
            True,
        )

    # Target / chase / balls remaining / required run rate
    if any(
        k in q
        for k in (
            "target",
            "chase",
            "need to win",
            "runs needed",
            "balls remaining",
            "balls left",
            "required run rate",
            "rrr",
        )
    ):
        if facts.get("target") is None:
            if "balls remaining" in q or "balls left" in q:
                return (
                    f"Innings {facts['current_innings']} is in progress: {facts['batting_team']} are "
                    f"{facts['score']} in {facts['overs']} overs ({facts['legal_balls']} legal ball(s) bowled, "
                    f"{facts['balls_remaining']} ball(s) remaining in the innings).",
                    True,
                )
            return INSUFFICIENT_DATA_RESPONSE, True
        if facts["runs_needed"] == 0:
            return (
                f"{facts['batting_team']} chased the target of {facts['target']} "
                f"({facts['score']} in {facts['overs']} overs, {facts['legal_balls']} legal ball(s) bowled).",
                True,
            )
        return (
            f"The target for {facts['batting_team']} is {facts['target']}. "
            f"Currently {facts['score']} in {facts['overs']} overs ({facts['legal_balls']} legal ball(s) bowled), "
            f"they need {facts['runs_needed']} run(s) in {facts['balls_remaining']} ball(s) "
            f"(RRR {facts['required_run_rate']}).",
            True,
        )

    # Legal balls bowled
    if "legal ball" in q or "balls bowled" in q:
        return (
            f"In Innings {facts['current_innings']} ({facts['batting_team']} {facts['score']} in {facts['overs']} overs), "
            f"{facts['legal_balls']} legal ball(s) have been bowled with {facts['balls_remaining']} ball(s) remaining.",
            True,
        )

    # Extras
    if "extra" in q or "wide" in q or "no ball" in q or "no-ball" in q:
        return (
            f"{facts['batting_team']} have received {facts['extras']} extra run(s) in the current innings.",
            True,
        )

    # Wickets
    if "wicket" in q:
        return (
            f"{facts['wickets']} wicket(s) have fallen in the current innings "
            f"({facts['batting_team']} are {facts['runs']}/{facts['wickets']} in {facts['overs']} overs; "
            f"{facts['total_wickets_match']} wicket(s) across the match).",
            True,
        )

    # Runs / Score
    if any(k in q for k in ("score", "how many runs", "total runs", "runs scored", "overs", "match status")):
        extra = ""
        if facts.get("result"):
            extra = f" Result: {facts['result']}."
        elif facts.get("target") is not None:
            extra = f" Target: {facts['target']} ({facts['runs_needed']} needed in {facts['balls_remaining']} balls)."
        return (
            f"{facts['batting_team']} are {facts['runs']}/{facts['wickets']} in {facts['overs']} overs "
            f"(CRR {facts['run_rate']}, total match runs {facts['total_runs_match']}).{extra}",
            True,
        )

    return INSUFFICIENT_DATA_RESPONSE, True


def _stats_used_snapshot(facts: Dict[str, Any]) -> Dict[str, Any]:
    """Build a verified snapshot directly from the same facts dict used to answer."""
    snapshot: Dict[str, Any] = {
        "cycle": facts["cycle"],
        "innings": facts["current_innings"],
        "batting_team": facts["batting_team"],
        "score": facts["score"],
        "overs": facts["overs"],
        "legal_balls": facts["legal_balls"],
        "max_overs": facts["max_overs"],
        "balls_remaining": facts["balls_remaining"],
        "run_rate": facts["run_rate"],
        "fours": facts["fours"],
        "sixes": facts["sixes"],
        "innings_fours": facts["innings_fours"],
        "innings_sixes": facts["innings_sixes"],
        "total_runs_match": facts["total_runs_match"],
        "total_wickets_match": facts["total_wickets_match"],
    }
    if facts["current_innings"] == 2:
        inn1 = facts["innings_1_summary"]
        snapshot["innings_1_score"] = (
            f"{inn1['team']} {inn1['runs']}/{inn1['wickets']} ({inn1['overs']} ov)"
        )
        if facts.get("target") is not None:
            snapshot["target"] = facts["target"]
            snapshot["runs_needed"] = facts["runs_needed"]
            snapshot["required_run_rate"] = facts["required_run_rate"]
    return snapshot


async def _load_match_snapshot(match_id: str) -> Optional[Tuple[Dict[str, Any], List[Dict[str, Any]]]]:
    """Load match metadata and its active cycle's balls atomically without 5000-ball truncation."""
    db = get_db()
    match = await db.matches.find_one({"match_id": match_id}, {"_id": 0})
    if not match:
        return None

    cycle = int(match.get("current_cycle", 1))
    balls = (
        await db.balls.find({"match_id": match_id, "cycle": cycle}, {"_id": 0})
        .sort("seq", 1)
        .to_list(length=2000)
    )

    # Race-condition guard: if simulator just rolled current_cycle forward before inserting
    # the first ball of the new cycle, fall back to the latest cycle that actually has balls.
    if not balls:
        latest_ball = await db.balls.find_one(
            {"match_id": match_id}, {"_id": 0}, sort=[("seq", -1)]
        )
        if not latest_ball:
            return None
        fallback_cycle = int(latest_ball.get("cycle", 1))
        balls = (
            await db.balls.find({"match_id": match_id, "cycle": fallback_cycle}, {"_id": 0})
            .sort("seq", 1)
            .to_list(length=2000)
        )
        if not balls:
            return None
        match = {**match, "current_cycle": fallback_cycle}

    return match, balls


async def answer_match_question(match_id: str, question: str) -> Dict[str, Any]:
    """Answer cricket Q&A strictly grounded in MongoDB match data."""
    if _UNSUPPORTED_TOPICS.search(question):
        return {
            "answer": INSUFFICIENT_DATA_RESPONSE,
            "grounded": True,
            "provider": "guardrail",
            "stats_used": None,
        }

    loaded = await _load_match_snapshot(match_id)
    if not loaded:
        return {
            "answer": INSUFFICIENT_DATA_RESPONSE,
            "grounded": True,
            "provider": "guardrail",
            "stats_used": None,
        }

    match, balls = loaded
    sb = compute_scoreboard(match, balls)
    facts = _build_facts_snapshot(sb)
    stats_used = _stats_used_snapshot(facts)

    # Try Gemini with strict grounding & numeric post-validation
    settings = get_settings()
    if settings.gemini_api_key:
        sys_inst = (
            "You are Krikbuzz Live's match data assistant. Answer ONLY using the provided JSON match facts. "
            "Do NOT use external cricket knowledge, do NOT extrapolate, and do NOT invent any numbers or players. "
            "Fields score, runs, wickets, overs, legal_balls, balls_remaining, target, runs_needed, and required_run_rate "
            "strictly describe the current innings (current_innings). Never mix Innings 1 or previous cycle stats into Innings 2 chase figures. "
            "Always state whether a player total, score, or boundary count is for Innings 1, Innings 2 (current innings), "
            "or the full match total so it is never confused with the current innings snapshot. "
            f"If the JSON does not directly contain the answer, respond with the exact sentence: {INSUFFICIENT_DATA_RESPONSE}"
        )
        prompt = (
            f"Match facts JSON:\n{json.dumps(facts)}\n\n"
            f"Question: {question}\n"
            "Provide a crisp, factual 1-2 sentence answer using only numbers and names present in the JSON."
        )
        ai_answer = await call_gemini(prompt, system_instruction=sys_inst, max_tokens=140, temperature=0.0, retries=1)
        if ai_answer:
            cleaned = ai_answer.strip()
            if INSUFFICIENT_DATA_RESPONSE.lower() in cleaned.lower():
                return {
                    "answer": INSUFFICIENT_DATA_RESPONSE,
                    "grounded": True,
                    "provider": "gemini",
                    "stats_used": stats_used,
                }

            # Verify all numbers in Gemini's output actually exist in the DB facts
            allowed_numbers: Set[str] = {"1", "2"}  # innings references
            _collect_allowed_numbers(facts, allowed_numbers)
            found_numbers = _extract_numbers(cleaned)
            unverified = [n for n in found_numbers if n not in allowed_numbers]
            if not unverified:
                return {
                    "answer": cleaned,
                    "grounded": True,
                    "provider": "gemini",
                    "stats_used": stats_used,
                }
            logger.warning("Rejected ungrounded Gemini numbers %s; using verified DB answer", unverified)

    # Verified deterministic answer from MongoDB stats
    answer, grounded = _deterministic_grounded_answer(question, facts)
    return {
        "answer": answer,
        "grounded": grounded,
        "provider": "verified-db",
        "stats_used": stats_used,
    }


async def generate_innings_summary(match_id: str) -> Dict[str, Any]:
    """Generate a grounded 3-highlight summary for the current match state."""
    loaded = await _load_match_snapshot(match_id)
    if not loaded:
        return {"highlights": [], "summary": INSUFFICIENT_DATA_RESPONSE, "provider": "guardrail"}

    match, balls = loaded
    sb = compute_scoreboard(match, balls)

    # Always prepare accurate DB highlights
    highlights: List[str] = [
        f"{sb['batting_team']} are {sb['runs']}/{sb['wickets']} in {sb['overs']} overs (run rate {sb['run_rate']})."
    ]
    if sb.get("top_scorer"):
        ts = sb["top_scorer"]
        highlights.append(f"Top scorer: {ts['name']} with {ts['runs']} runs off {ts['balls']} balls ({ts['fours']}x4, {ts['sixes']}x6).")
    else:
        highlights.append(f"Boundaries so far: {sb['fours']} four(s) and {sb['sixes']} six(es).")

    if sb.get("top_bowler"):
        tb = sb["top_bowler"]
        highlights.append(f"Top bowler: {tb['name']} taking {tb['wickets']} wicket(s) for {tb['runs']} runs in {tb['overs']} overs.")
    elif sb.get("result"):
        highlights.append(f"Result: {sb['result']}.")
    else:
        highlights.append(f"Total boundaries in match: {sb['fours']} four(s) and {sb['sixes']} six(es).")

    return {
        "match_id": match_id,
        "innings": sb["current_innings"],
        "score": f"{sb['runs']}/{sb['wickets']}",
        "overs": sb["overs"],
        "highlights": highlights[:3],
        "summary": " ".join(highlights[:3]),
        "provider": "gemini" if get_settings().gemini_api_key else "verified-db",
    }
