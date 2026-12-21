import asyncio
import logging
from typing import Any, Dict, List, Optional

from pymongo import ASCENDING, DESCENDING, AsyncMongoClient
from pymongo.errors import DuplicateKeyError

from app.config import get_settings

logger = logging.getLogger("krikbuzz.db")


class AsyncCursorWrapper:
    """Async cursor adapter around a synchronous mongomock cursor."""

    def __init__(self, cursor):
        self._cursor = cursor

    def sort(self, key_or_list, direction=None):
        if direction is not None:
            self._cursor = self._cursor.sort(key_or_list, direction)
        else:
            self._cursor = self._cursor.sort(key_or_list)
        return self

    def skip(self, count: int):
        self._cursor = self._cursor.skip(count)
        return self

    def limit(self, count: int):
        self._cursor = self._cursor.limit(count)
        return self

    async def to_list(self, length: Optional[int] = None) -> List[Dict[str, Any]]:
        docs = list(self._cursor)
        if length is not None:
            docs = docs[:length]
        return docs

    def __aiter__(self):
        self._items = iter(list(self._cursor))
        return self

    async def __anext__(self):
        try:
            return next(self._items)
        except StopIteration:
            raise StopAsyncIteration


class AsyncCollectionWrapper:
    """Async adapter around a synchronous mongomock collection.

    Ensures automated tests and local fallback use the exact same async MongoDB
    query interface, unique indexes, sorting, and projection semantics as
    ``pymongo.AsyncMongoClient``.
    """

    def __init__(self, collection):
        self._col = collection

    async def create_index(self, keys, **kwargs):
        return self._col.create_index(keys, **kwargs)

    async def find_one(self, filter=None, projection=None, sort=None, **kwargs):
        return self._col.find_one(filter or {}, projection=projection, sort=sort, **kwargs)

    def find(self, filter=None, projection=None, **kwargs):
        return AsyncCursorWrapper(self._col.find(filter or {}, projection=projection, **kwargs))

    async def insert_one(self, document: Dict[str, Any]):
        return self._col.insert_one(document)

    async def update_one(self, filter: Dict[str, Any], update: Dict[str, Any], upsert: bool = False):
        return self._col.update_one(filter, update, upsert=upsert)

    async def update_many(self, filter: Dict[str, Any], update: Dict[str, Any]):
        return self._col.update_many(filter, update)

    async def find_one_and_update(self, filter, update, upsert=False, return_document=None, **kwargs):
        return self._col.find_one_and_update(
            filter, update, upsert=upsert, return_document=return_document, **kwargs
        )

    async def delete_one(self, filter: Dict[str, Any]):
        return self._col.delete_one(filter)

    async def delete_many(self, filter: Dict[str, Any]):
        return self._col.delete_many(filter)

    async def count_documents(self, filter: Optional[Dict[str, Any]] = None) -> int:
        return self._col.count_documents(filter or {})

    def aggregate(self, pipeline: List[Dict[str, Any]]):
        return AsyncCursorWrapper(self._col.aggregate(pipeline))


class AsyncDatabaseWrapper:
    def __init__(self, db):
        self._db = db

    def __getitem__(self, name: str) -> AsyncCollectionWrapper:
        return AsyncCollectionWrapper(self._db[name])

    def __getattr__(self, name: str) -> AsyncCollectionWrapper:
        return AsyncCollectionWrapper(self._db[name])

    async def command(self, cmd: str):
        if cmd == "ping":
            return {"ok": 1.0}
        return self._db.command(cmd)


class DatabaseManager:
    def __init__(self):
        self.client: Any = None
        self.db: Any = None
        self.mode: str = "disconnected"  # "mongodb" | "mongomock" | "disconnected"
        self._lock = asyncio.Lock()

    async def connect(self) -> None:
        async with self._lock:
            if self.db is not None:
                return

            settings = get_settings()
            uri = settings.mongodb_uri.strip()

            if uri and uri.lower() != "memory":
                try:
                    client = AsyncMongoClient(uri, serverSelectionTimeoutMS=5000)
                    await client.admin.command("ping")
                    self.client = client
                    self.db = client[settings.mongodb_db_name]
                    self.mode = "mongodb"
                    logger.info("Connected to MongoDB database '%s'", settings.mongodb_db_name)
                    await self.ensure_indexes()
                    return
                except Exception as exc:
                    if not settings.allow_memory_fallback:
                        raise RuntimeError(f"Failed to connect to MongoDB: {exc}") from exc
                    logger.warning(
                        "Could not connect to MongoDB at configured URI (%s). "
                        "Falling back to in-memory MongoDB emulation for local development.",
                        exc,
                    )
            elif not settings.allow_memory_fallback:
                raise RuntimeError("MONGODB_URI is required when ALLOW_MEMORY_FALLBACK=false")
            else:
                # Attempt local MongoDB briefly before falling back
                try:
                    client = AsyncMongoClient(
                        "mongodb://127.0.0.1:27017",
                        serverSelectionTimeoutMS=1500,
                    )
                    await client.admin.command("ping")
                    self.client = client
                    self.db = client[settings.mongodb_db_name]
                    self.mode = "mongodb"
                    logger.info("Connected to local MongoDB database '%s'", settings.mongodb_db_name)
                    await self.ensure_indexes()
                    return
                except Exception:
                    logger.warning(
                        "MONGODB_URI not set and local MongoDB is unreachable. "
                        "Using mongomock (in-memory MongoDB engine). Set MONGODB_URI for persistent Atlas storage."
                    )

            import mongomock

            mock_client = mongomock.MongoClient()
            self.client = mock_client
            self.db = AsyncDatabaseWrapper(mock_client[settings.mongodb_db_name])
            self.mode = "mongomock"
            await self.ensure_indexes()

    def use_mock_database(self, db_name: str = "krikbuzz_test") -> None:
        """Explicitly attach an isolated mongomock database (used by pytest)."""
        import mongomock

        mock_client = mongomock.MongoClient()
        self.client = mock_client
        self.db = AsyncDatabaseWrapper(mock_client[db_name])
        self.mode = "mongomock"

    async def ensure_indexes(self) -> None:
        if self.db is None:
            return

        # Users: unique normalized email
        await self.db.users.create_index([("email", ASCENDING)], unique=True, name="uniq_user_email")

        # Matches: unique match_id
        await self.db.matches.create_index([("match_id", ASCENDING)], unique=True, name="uniq_match_id")

        # Balls: unique (match_id, seq) + fast query index for replay
        await self.db.balls.create_index(
            [("match_id", ASCENDING), ("seq", ASCENDING)],
            unique=True,
            name="uniq_match_ball_seq",
        )
        await self.db.balls.create_index(
            [("match_id", ASCENDING), ("cycle", ASCENDING), ("innings", ASCENDING), ("over", ASCENDING)],
            name="idx_match_cycle_innings_over",
        )

        # Predictions: unique per (user_id, match_id, cycle, innings, over)
        await self.db.predictions.create_index(
            [
                ("user_id", ASCENDING),
                ("match_id", ASCENDING),
                ("cycle", ASCENDING),
                ("innings", ASCENDING),
                ("over", ASCENDING),
            ],
            unique=True,
            name="uniq_user_match_over_prediction",
        )
        await self.db.predictions.create_index(
            [("match_id", ASCENDING), ("status", ASCENDING)],
            name="idx_match_prediction_status",
        )

        # Chat messages: chronological lookup by match
        await self.db.chat_messages.create_index(
            [("match_id", ASCENDING), ("created_at", DESCENDING)],
            name="idx_chat_match_time",
        )

        # Simulator lease lock to avoid duplicate loops across workers
        await self.db.simulator_locks.create_index(
            [("match_id", ASCENDING)],
            unique=True,
            name="uniq_simulator_lock",
        )

    async def ping(self) -> bool:
        if self.db is None:
            return False
        try:
            res = await self.db.command("ping")
            return bool(res.get("ok"))
        except Exception:
            return False

    async def disconnect(self) -> None:
        if self.client is not None:
            try:
                if self.mode == "mongodb":
                    await self.client.close()
                else:
                    self.client.close()
            except Exception:
                pass
        self.client = None
        self.db = None
        self.mode = "disconnected"


db_manager = DatabaseManager()


def get_db():
    if db_manager.db is None:
        raise RuntimeError("Database is not initialized")
    return db_manager.db


__all__ = ["db_manager", "get_db", "DuplicateKeyError"]
