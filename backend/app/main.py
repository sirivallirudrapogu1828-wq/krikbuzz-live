import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.database import db_manager
from app.routers import admin, ask, auth, chat, health, matches, predictions
from app.seed import seed_admin_and_demo
from app.services.simulator import ball_simulator
from app.services.ws_manager import ws_manager

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("krikbuzz")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    await db_manager.connect()
    await seed_admin_and_demo()
    await ws_manager.start_redis_if_configured()

    if settings.simulator_enabled:
        await ball_simulator.start(
            match_id=settings.demo_match_id,
            interval=settings.simulator_interval_seconds,
        )

    logger.info(
        "Krikbuzz Live started (db=%s, simulator=%s, gemini=%s)",
        db_manager.mode,
        settings.simulator_enabled,
        bool(settings.gemini_api_key),
    )
    try:
        yield
    finally:
        await ball_simulator.stop()
        await ws_manager.stop_redis()
        await db_manager.disconnect()
        logger.info("Krikbuzz Live shutdown complete")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        description="Real-time AI-powered cricket scoreboard, predictions, fan chat, and grounded match Q&A.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(matches.router)
    app.include_router(predictions.router)
    app.include_router(chat.router)
    app.include_router(ask.router)
    app.include_router(admin.router)

    @app.websocket("/ws")
    async def websocket_endpoint(
        websocket: WebSocket,
        matchId: str = Query(default="demo"),
        since: int = Query(default=0, ge=0),
    ):
        conn = None
        try:
            conn = await ws_manager.connect_and_replay(websocket, match_id=matchId, since=since)
            # Keep connection alive; listen for pings or client seq updates
            while True:
                data = await websocket.receive_json()
                msg_type = data.get("type")
                if msg_type == "ping":
                    await websocket.send_json({"type": "pong"})
                elif msg_type == "ack" and isinstance(data.get("seq"), int):
                    if data["seq"] > conn.last_seq:
                        conn.last_seq = data["seq"]
        except WebSocketDisconnect:
            pass
        except Exception as exc:
            logger.debug("WebSocket closed (%s): %s", matchId, exc)
        finally:
            if conn is not None:
                await ws_manager.disconnect(conn)

    @app.get("/")
    async def root():
        return {
            "service": "Krikbuzz Live API",
            "status": "ok",
            "docs": "/docs",
            "health": "/api/health",
        }

    return app


app = create_app()
