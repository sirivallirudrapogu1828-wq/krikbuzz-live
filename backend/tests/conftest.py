import os
import pytest
import pytest_asyncio
from fastapi.testclient import TestClient

os.environ["SIMULATOR_ENABLED"] = "false"
os.environ["ALLOW_MEMORY_FALLBACK"] = "true"
os.environ["MONGODB_URI"] = "memory"
os.environ["ADMIN_EMAIL"] = "admin@krikbuzz.live"
os.environ["ADMIN_PASSWORD"] = "Admin@12345"
os.environ["JWT_SECRET"] = "test-secret-key-krikbuzz-live-2026-hmac-sha256-ok"
os.environ["GEMINI_API_KEY"] = ""

from app.config import get_settings
from app.database import db_manager
from app.main import create_app
from app.seed import seed_admin_and_demo
from app.services.moderation import rate_limiter


@pytest_asyncio.fixture()
async def isolated_app():
    get_settings.cache_clear()
    db_manager.use_mock_database("krikbuzz_test")
    await db_manager.ensure_indexes()
    rate_limiter.reset()
    await seed_admin_and_demo()
    app = create_app()
    yield app
    await db_manager.disconnect()


@pytest.fixture()
def client(isolated_app):
    # TestClient enters lifespan, which sees db already connected (mock) and simulator disabled
    with TestClient(isolated_app) as c:
        yield c


def signup_fan(client: TestClient, email="fan@example.com", password="password123", name="Cricket Fan", role=None):
    payload = {"email": email, "password": password, "name": name}
    if role is not None:
        payload["role"] = role
    return client.post("/api/auth/signup", json=payload)


def login_user(client: TestClient, email="admin@krikbuzz.live", password="Admin@12345"):
    return client.post("/api/auth/login", json={"email": email, "password": password})
