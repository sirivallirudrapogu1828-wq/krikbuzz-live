from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query

from app.config import get_settings
from app.database import db_manager, get_db
from app.security import require_admin
from app.services.cricket import compute_scoreboard
from app.services.simulator import ball_simulator
from app.services.ws_manager import ws_manager

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/overview")
async def admin_overview(_admin: dict = Depends(require_admin)):
    db = get_db()
    settings = get_settings()
    users_count = await db.users.count_documents({})
    balls_count = await db.balls.count_documents({})
    preds_count = await db.predictions.count_documents({})
    chat_count = await db.chat_messages.count_documents({})
    matches_count = await db.matches.count_documents({})

    demo_match = await db.matches.find_one({"match_id": settings.demo_match_id}, {"_id": 0})
    demo_sb = None
    if demo_match:
        balls = (
            await db.balls.find({"match_id": settings.demo_match_id}, {"_id": 0})
            .sort("seq", 1)
            .to_list(length=10000)
        )
        demo_sb = compute_scoreboard(demo_match, balls)

    return {
        "stats": {
            "total_users": users_count,
            "total_matches": matches_count,
            "total_balls": balls_count,
            "total_predictions": preds_count,
            "total_chat_messages": chat_count,
            "active_ws_clients": ws_manager.connection_count(),
        },
        "simulator": {
            "running": ball_simulator.is_running,
            "interval_seconds": ball_simulator.interval_seconds,
            "demo_match_id": settings.demo_match_id,
        },
        "demo_match": demo_sb,
        "system": {
            "database_mode": db_manager.mode,
            "database_ok": await db_manager.ping(),
            "gemini_configured": bool(settings.gemini_api_key),
            "redis_configured": bool(settings.redis_url),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
    }


@router.get("/users")
async def admin_users(_admin: dict = Depends(require_admin)):
    db = get_db()
    users = (
        await db.users.find({}, {"_id": 0, "password_hash": 0})
        .sort("created_at", -1)
        .to_list(length=500)
    )
    return {"users": users}


@router.get("/chat")
async def admin_chat(
    limit: int = Query(default=100, ge=1, le=500),
    _admin: dict = Depends(require_admin),
):
    db = get_db()
    messages = (
        await db.chat_messages.find({}, {"_id": 0})
        .sort("created_at", -1)
        .limit(limit)
        .to_list(length=limit)
    )
    return {"messages": messages}


@router.get("/predictions")
async def admin_predictions(
    limit: int = Query(default=100, ge=1, le=500),
    _admin: dict = Depends(require_admin),
):
    db = get_db()
    preds = (
        await db.predictions.find({}, {"_id": 0})
        .sort("created_at", -1)
        .limit(limit)
        .to_list(length=limit)
    )
    return {"predictions": preds}


@router.get("/health")
async def admin_health(_admin: dict = Depends(require_admin)):
    settings = get_settings()
    return {
        "status": "ok",
        "database_mode": db_manager.mode,
        "database_connected": await db_manager.ping(),
        "simulator_running": ball_simulator.is_running,
        "active_ws_clients": ws_manager.connection_count(),
        "gemini_api_configured": bool(settings.gemini_api_key),
        "redis_configured": bool(settings.redis_url),
        "environment": settings.environment,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
