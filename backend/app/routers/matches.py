from typing import Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status

from app.database import get_db
from app.schemas import SimulateRequest
from app.security import require_admin
from app.services.ai_service import generate_innings_summary
from app.services.cricket import compute_scoreboard, serialize_ball
from app.services.simulator import ball_simulator

router = APIRouter(prefix="/api/matches", tags=["matches"])


async def _load_match_or_404(match_id: str) -> dict:
    db = get_db()
    match = await db.matches.find_one({"match_id": match_id}, {"_id": 0})
    if not match:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Match '{match_id}' not found",
        )
    return match


async def _load_cycle_balls(match: dict) -> tuple[dict, list]:
    db = get_db()
    match_id = match["match_id"]
    cycle = int(match.get("current_cycle", 1))
    balls = (
        await db.balls.find({"match_id": match_id, "cycle": cycle}, {"_id": 0})
        .sort("seq", 1)
        .to_list(length=2000)
    )
    if not balls and cycle > 1:
        latest = await db.balls.find_one({"match_id": match_id}, {"_id": 0}, sort=[("seq", -1)])
        if latest:
            fallback_cycle = int(latest.get("cycle", 1))
            balls = (
                await db.balls.find({"match_id": match_id, "cycle": fallback_cycle}, {"_id": 0})
                .sort("seq", 1)
                .to_list(length=2000)
            )
            match = {**match, "current_cycle": fallback_cycle}
    return match, balls


@router.get("")
async def list_matches():
    db = get_db()
    matches = await db.matches.find({}, {"_id": 0}).to_list(length=100)
    results = []
    for m in matches:
        snap_match, balls = await _load_cycle_balls(m)
        sb = compute_scoreboard(snap_match, balls)
        results.append(sb)
    return {"matches": results}


@router.get("/{match_id}")
async def get_match_scoreboard(match_id: str):
    match = await _load_match_or_404(match_id)
    snap_match, balls = await _load_cycle_balls(match)
    return compute_scoreboard(snap_match, balls)


@router.get("/{match_id}/balls")
async def get_match_balls(
    match_id: str,
    since: int = Query(default=0, ge=0),
    limit: int = Query(default=500, ge=1, le=2000),
):
    await _load_match_or_404(match_id)
    db = get_db()
    cursor = (
        db.balls.find({"match_id": match_id, "seq": {"$gt": since}}, {"_id": 0})
        .sort("seq", 1)
        .limit(limit)
    )
    docs = await cursor.to_list(length=limit)
    return {"balls": [serialize_ball(d) for d in docs]}


@router.get("/{match_id}/summary")
async def get_match_summary(match_id: str):
    await _load_match_or_404(match_id)
    return await generate_innings_summary(match_id)


@router.post("/{match_id}/simulate")
async def simulate_match(
    match_id: str,
    payload: Optional[SimulateRequest] = Body(default=None),
    _admin: dict = Depends(require_admin),
):
    """Admin-only simulation control: emit ball(s), start, pause, or reset cycle."""
    await _load_match_or_404(match_id)
    req = payload or SimulateRequest()

    if req.action == "pause":
        await ball_simulator.pause(match_id)
        return {
            "status": "paused",
            "match_id": match_id,
            "simulator_running": ball_simulator.is_running,
        }

    if req.action == "start":
        await ball_simulator.resume(match_id, interval=req.interval_seconds)
        return {
            "status": "live",
            "match_id": match_id,
            "simulator_running": ball_simulator.is_running,
            "interval_seconds": ball_simulator.interval_seconds,
        }

    if req.action == "reset":
        info = await ball_simulator.reset_cycle(match_id)
        ball = await ball_simulator.emit_next_ball(match_id)
        return {
            "status": "reset",
            **info,
            "ball": ball,
        }

    # Default: emit `count` deliveries right now
    emitted = []
    for _ in range(req.count):
        emitted.append(await ball_simulator.emit_next_ball(match_id))

    return {
        "status": "ok",
        "match_id": match_id,
        "emitted_count": len(emitted),
        "ball": emitted[-1],
        "balls": emitted,
    }
