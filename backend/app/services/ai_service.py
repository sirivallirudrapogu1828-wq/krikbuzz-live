import asyncio
import json
import logging
import re
from typing import Any, Dict, List, Optional, Set, Tuple

import httpx

from app.config import get_settings
from app.database import get_db
from app.services.cricket import compute_scoreboard
from app.services.ws_manager import ws_manager

logger = logging.getLogger("krikbuzz.ai")

INSUFFICIENT_DATA_RESPONSE = "I don't have enough match data to answer that question."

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


async def call_gemini(
    prompt: str,
    system_instruction: Optional[str] = None,
    max_tokens: int = 180,
    temperature: float = 0.2,
    retries: int = 2,
) -> Optional[str]:
    """Call Google Gemini REST API asynchronously with retries and timeouts."""
    settings = get_settings()
    if not settings.gemini_api_key:
        return None

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.gemini_model}:generateContent?key={settings.gemini_api_key}"
    )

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
                resp = await client.post(url, json=body)
            if resp.status_code == 200:
                data = resp.json()
                candidates = data.get("candidates") or []
                if candidates:
                    parts = candidates[0].get("content", {}).get("parts", [])
                    text = " ".join(p.get("text", "") for p in parts).strip()
                    if text:
                        return text
                return None
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < retries:
                await asyncio.sleep(0.6 * (attempt + 1))
                continue
            logger.warning("Gemini API returned status %s: %s", resp.status_code, resp.text[:200])
            return None
        except Exception as exc:
            if attempt < retries:
                await asyncio.sleep(0.5 * (attempt + 1))
                continue
            logger.warning("Gemini API request failed: %s", exc)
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
    """Generate one concise line of AI commentary without blocking live updates."""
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

    ai_text = await call_gemini(prompt, system_instruction=sys_inst, max_tokens=60, temperature=0.45, retries=1)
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
    """Fire-and-forget async task so live scoreboard and WS fan-out are never delayed."""
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(_safe_commentary(match_id, ball))
    except RuntimeError:
        pass


async def _safe_commentary(match_id: str, ball: Dict[str, Any]) -> None:
    try:
        await generate_commentary_for_ball(match_id, ball)
    except Exception as exc:
        logger.warning("Background commentary task failed for seq=%s: %s", ball.get("seq"), exc)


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
        "title": sb["title"],
        "batting_team": sb["batting_team"],
        "bowling_team": sb["bowling_team"],
        "current_innings": sb["current_innings"],
        "score": f"{sb['runs']}/{sb['wickets']}",
        "runs": sb["runs"],
        "wickets": sb["wickets"],
        "overs": sb["overs"],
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
        "status": sb["status"],
        "result": sb["result"],
        "top_scorer": sb["top_scorer"],
        "top_bowler": sb["top_bowler"],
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
        return (
            f"The top scorer is {ts['name']} with {ts['runs']} runs off {ts['balls']} balls "
            f"({ts['fours']} fours, {ts['sixes']} sixes, SR {ts['strike_rate']}).",
            True,
        )

    # Top bowler / most wickets
    if any(k in q for k in ("top bowler", "best bowler", "most wickets", "leading wicket")):
        tb = facts.get("top_bowler")
        if not tb:
            return INSUFFICIENT_DATA_RESPONSE, True
        return (
            f"The top bowler is {tb['name']} with {tb['wickets']} wicket(s) for {tb['runs']} runs "
            f"in {tb['overs']} overs (economy {tb['economy']}).",
            True,
        )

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
        return (
            f"In the current match cycle, there have been {facts['fours']} four(s) and {facts['sixes']} six(es) "
            f"({facts['innings_fours']} four(s) and {facts['innings_sixes']} six(es) in the current innings).",
            True,
        )

    # Run rate
    if "run rate" in q or "crr" in q:
        return (
            f"The current run rate for {facts['batting_team']} is {facts['run_rate']} "
            f"({facts['runs']}/{facts['wickets']} in {facts['overs']} overs).",
            True,
        )

    # Target / chase
    if "target" in q or "need to win" in q or "runs needed" in q:
        if facts.get("target") is None:
            return INSUFFICIENT_DATA_RESPONSE, True
        return (
            f"The target for {facts['batting_team']} is {facts['target']}. "
            f"They need {facts['runs_needed']} run(s) in {facts['balls_remaining']} ball(s).",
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


async def answer_match_question(match_id: str, question: str) -> Dict[str, Any]:
    """Answer cricket Q&A strictly grounded in MongoDB match data."""
    if _UNSUPPORTED_TOPICS.search(question):
        return {
            "answer": INSUFFICIENT_DATA_RESPONSE,
            "grounded": True,
            "provider": "guardrail",
            "stats_used": None,
        }

    db = get_db()
    match = await db.matches.find_one({"match_id": match_id}, {"_id": 0})
    if not match:
        return {
            "answer": INSUFFICIENT_DATA_RESPONSE,
            "grounded": True,
            "provider": "guardrail",
            "stats_used": None,
        }

    balls = await db.balls.find({"match_id": match_id}, {"_id": 0}).sort("seq", 1).to_list(length=5000)
    if not balls:
        return {
            "answer": INSUFFICIENT_DATA_RESPONSE,
            "grounded": True,
            "provider": "guardrail",
            "stats_used": None,
        }

    sb = compute_scoreboard(match, balls)
    facts = _build_facts_snapshot(sb)

    # Try Gemini with strict grounding & numeric post-validation
    settings = get_settings()
    if settings.gemini_api_key:
        sys_inst = (
            "You are Krikbuzz Live's match data assistant. Answer ONLY using the provided JSON match facts. "
            "Do NOT use external cricket knowledge, do NOT extrapolate, and do NOT invent any numbers or players. "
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
                    "stats_used": {
                        "score": facts["score"],
                        "overs": facts["overs"],
                        "run_rate": facts["run_rate"],
                    },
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
                    "stats_used": {
                        "score": facts["score"],
                        "overs": facts["overs"],
                        "run_rate": facts["run_rate"],
                        "fours": facts["fours"],
                        "sixes": facts["sixes"],
                    },
                }
            logger.warning("Rejected ungrounded Gemini numbers %s; using verified DB answer", unverified)

    # Verified deterministic answer from MongoDB stats
    answer, grounded = _deterministic_grounded_answer(question, facts)
    return {
        "answer": answer,
        "grounded": grounded,
        "provider": "verified-db",
        "stats_used": {
            "score": facts["score"],
            "overs": facts["overs"],
            "run_rate": facts["run_rate"],
            "fours": facts["fours"],
            "sixes": facts["sixes"],
        },
    }


async def generate_innings_summary(match_id: str) -> Dict[str, Any]:
    """Generate a grounded 3-highlight summary for the current match state."""
    db = get_db()
    match = await db.matches.find_one({"match_id": match_id}, {"_id": 0})
    if not match:
        return {"highlights": [], "summary": INSUFFICIENT_DATA_RESPONSE, "provider": "guardrail"}

    balls = await db.balls.find({"match_id": match_id}, {"_id": 0}).sort("seq", 1).to_list(length=5000)
    if not balls:
        return {"highlights": [], "summary": INSUFFICIENT_DATA_RESPONSE, "provider": "guardrail"}

    sb = compute_scoreboard(match, balls)
    facts = _build_facts_snapshot(sb)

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
