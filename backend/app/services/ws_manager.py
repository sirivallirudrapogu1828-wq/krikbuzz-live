import asyncio
import json
import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set

from fastapi import WebSocket

from app.config import get_settings
from app.database import get_db
from app.services.cricket import serialize_ball

logger = logging.getLogger("krikbuzz.ws")


@dataclass(eq=False)
class ClientConnection:
    websocket: WebSocket
    match_id: str
    last_seq: int = 0
    replaying: bool = True
    pending: List[Dict[str, Any]] = field(default_factory=list)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


class WebSocketManager:
    """Native WebSocket hub with gap-free, duplicate-free reconnect replay.

    Optional Redis Pub/Sub support allows horizontal scaling across multiple
    FastAPI worker instances when ``REDIS_URL`` is configured.
    """

    def __init__(self):
        self._rooms: Dict[str, Set[ClientConnection]] = {}
        self._rooms_lock = asyncio.Lock()
        self._redis = None
        self._pubsub_task: Optional[asyncio.Task] = None
        self._instance_id: str = str(id(self))

    async def start_redis_if_configured(self) -> None:
        settings = get_settings()
        if not settings.redis_url:
            return
        try:
            import redis.asyncio as aioredis

            self._redis = aioredis.from_url(settings.redis_url, decode_responses=True)
            await self._redis.ping()
            self._pubsub_task = asyncio.create_task(self._redis_listener())
            logger.info("Connected to Redis Pub/Sub for WebSocket scaling")
        except Exception as exc:
            logger.warning("Redis Pub/Sub unavailable (%s); continuing in single-node mode", exc)
            self._redis = None

    async def stop_redis(self) -> None:
        if self._pubsub_task:
            self._pubsub_task.cancel()
            try:
                await self._pubsub_task
            except asyncio.CancelledError:
                pass
            self._pubsub_task = None
        if self._redis is not None:
            try:
                await self._redis.close()
            except Exception:
                pass
            self._redis = None

    async def _redis_listener(self) -> None:
        if not self._redis:
            return
        pubsub = self._redis.pubsub()
        await pubsub.psubscribe("krikbuzz:match:*")
        try:
            async for message in pubsub.listen():
                if message.get("type") != "pmessage":
                    continue
                try:
                    envelope = json.loads(message["data"])
                    if envelope.get("origin") == self._instance_id:
                        continue
                    match_id = envelope["match_id"]
                    payload = envelope["payload"]
                    await self._local_broadcast(match_id, payload)
                except Exception as exc:
                    logger.debug("Ignoring malformed Redis message: %s", exc)
        except asyncio.CancelledError:
            await pubsub.punsubscribe("krikbuzz:match:*")
            raise

    async def connect_and_replay(
        self,
        websocket: WebSocket,
        match_id: str,
        since: int = 0,
    ) -> ClientConnection:
        """Accept socket, replay missed balls (> since), and transition cleanly to live.

        Registering the client in ``replaying`` mode BEFORE querying MongoDB guarantees
        that any ball emitted during replay is buffered and delivered in order after
        the historical slice, deduplicating strictly on ``seq``.
        """
        await websocket.accept()
        conn = ClientConnection(websocket=websocket, match_id=match_id, last_seq=max(0, int(since)))

        async with self._rooms_lock:
            self._rooms.setdefault(match_id, set()).add(conn)

        # Replay all missed balls from MongoDB in strictly increasing seq order
        try:
            db = get_db()
            cursor = (
                db.balls.find(
                    {"match_id": match_id, "seq": {"$gt": conn.last_seq}},
                    {"_id": 0},
                )
                .sort("seq", 1)
            )
            missed = await cursor.to_list(length=5000)

            for ball in missed:
                payload = serialize_ball(ball, include_type=True)
                seq = int(payload["seq"])
                if seq > conn.last_seq:
                    await self._send_raw(conn, payload)
                    conn.last_seq = seq

            # Drain any live ball messages queued during replay without duplicates/gaps
            while True:
                async with conn.lock:
                    if not conn.pending:
                        conn.replaying = False
                        break
                    queued = list(conn.pending)
                    conn.pending.clear()

                queued_sorted = sorted(
                    queued,
                    key=lambda p: (0 if p.get("type") == "ball" else 1, int(p.get("seq", 0))),
                )
                for msg in queued_sorted:
                    if msg.get("type") == "ball":
                        seq = int(msg.get("seq", 0))
                        if seq <= conn.last_seq:
                            continue
                        conn.last_seq = seq
                    await self._send_raw(conn, msg)

        except Exception:
            await self.disconnect(conn)
            raise

        return conn

    async def disconnect(self, conn: ClientConnection) -> None:
        async with self._rooms_lock:
            room = self._rooms.get(conn.match_id)
            if room and conn in room:
                room.remove(conn)
                if not room:
                    self._rooms.pop(conn.match_id, None)

    async def broadcast(self, match_id: str, payload: Dict[str, Any]) -> None:
        """Broadcast to local sockets immediately and publish to Redis if enabled."""
        await self._local_broadcast(match_id, payload)
        if self._redis is not None:
            try:
                envelope = json.dumps(
                    {
                        "origin": self._instance_id,
                        "match_id": match_id,
                        "payload": payload,
                    }
                )
                await self._redis.publish(f"krikbuzz:match:{match_id}", envelope)
            except Exception as exc:
                logger.warning("Redis publish failed: %s", exc)

    async def _local_broadcast(self, match_id: str, payload: Dict[str, Any]) -> None:
        async with self._rooms_lock:
            clients = list(self._rooms.get(match_id, set()))

        if not clients:
            return

        async def deliver(conn: ClientConnection) -> None:
            async with conn.lock:
                if conn.replaying:
                    conn.pending.append(payload)
                    return
                if payload.get("type") == "ball":
                    seq = int(payload.get("seq", 0))
                    if seq <= conn.last_seq:
                        return
                    conn.last_seq = seq
            try:
                await self._send_raw(conn, payload)
            except Exception:
                await self.disconnect(conn)

        await asyncio.gather(*(deliver(c) for c in clients), return_exceptions=True)

    async def _send_raw(self, conn: ClientConnection, payload: Dict[str, Any]) -> None:
        await asyncio.wait_for(conn.websocket.send_json(payload), timeout=2.5)

    def connection_count(self, match_id: Optional[str] = None) -> int:
        if match_id:
            return len(self._rooms.get(match_id, set()))
        return sum(len(v) for v in self._rooms.values())


ws_manager = WebSocketManager()
