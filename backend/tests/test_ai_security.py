import logging
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.config import get_settings
from app.services import ai_service


@pytest.fixture(autouse=True)
def reset_gemini_state(monkeypatch):
    ai_service._gemini_limiter.reset()
    yield
    ai_service._gemini_limiter.reset()
    get_settings.cache_clear()


def _mock_response(status_code: int, json_body=None, headers=None):
    resp = MagicMock()
    resp.status_code = status_code
    resp.headers = headers or {}
    resp.json.return_value = json_body or {}
    return resp


def _mock_async_client(post_fn):
    client = AsyncMock()
    client.post = AsyncMock(side_effect=post_fn)
    cm = AsyncMock()
    cm.__aenter__.return_value = client
    cm.__aexit__.return_value = None
    return cm, client


def test_redact_secret_scrubs_keys():
    fake_key = "test-super-secret-gemini-key-12345"
    raw = f"error calling https://example.com?key={fake_key} header x-goog-api-key: {fake_key} AIzaSyFAKEKEY1234567890"
    scrubbed = ai_service._redact_secret(raw, fake_key)
    assert fake_key not in scrubbed
    assert "AIzaSyFAKEKEY1234567890" not in scrubbed
    assert "[REDACTED]" in scrubbed


async def test_call_gemini_uses_header_not_query_param(monkeypatch):
    fake_key = "unit-test-gemini-header-key-999"
    monkeypatch.setenv("GEMINI_API_KEY", fake_key)
    get_settings.cache_clear()

    captured = {}

    async def fake_post(url, json=None, headers=None):
        captured["url"] = url
        captured["headers"] = headers
        return _mock_response(
            200,
            {"candidates": [{"content": {"parts": [{"text": "Clean shot!"}]}}]},
        )

    cm, _ = _mock_async_client(fake_post)
    with patch("app.services.ai_service.httpx.AsyncClient", return_value=cm):
        result = await ai_service.call_gemini("Say hi")

    assert result == "Clean shot!"
    assert "key=" not in captured["url"]
    assert fake_key not in captured["url"]
    assert captured["headers"]["x-goog-api-key"] == fake_key


async def test_call_gemini_429_no_retry_cooldown_redacted_and_db_fallback(client, monkeypatch, caplog):
    fake_key = "unit-test-secret-429-key-xyz"
    monkeypatch.setenv("GEMINI_API_KEY", fake_key)
    monkeypatch.setenv("GEMINI_COOLDOWN_SECONDS", "60")
    get_settings.cache_clear()

    call_count = 0

    async def fake_post(url, json=None, headers=None):
        nonlocal call_count
        call_count += 1
        return _mock_response(429, headers={"retry-after": "30"})

    cm, _ = _mock_async_client(fake_post)
    with caplog.at_level(logging.WARNING, logger="krikbuzz.ai"):
        with patch("app.services.ai_service.httpx.AsyncClient", return_value=cm):
            # First Ask the Match hits 429 -> MUST NOT retry and MUST fall back to MongoDB answer
            r1 = client.post("/api/matches/demo/ask", json={"question": "Who is the top scorer?"})
            # Second call during cooldown -> MUST NOT even invoke HTTP client
            r2 = client.post("/api/matches/demo/ask", json={"question": "What is the current score?"})

    assert call_count == 1
    assert r1.status_code == 200
    assert r1.json()["provider"] == "verified-db"
    assert "Virat Kohli" in r1.json()["answer"]

    assert r2.status_code == 200
    assert r2.json()["provider"] == "verified-db"
    assert "12/0" in r2.json()["answer"]

    # Ensure key never appeared in logs
    assert fake_key not in caplog.text


async def test_exception_log_redacts_secret(monkeypatch, caplog):
    fake_key = "unit-test-secret-exc-key-abc"
    monkeypatch.setenv("GEMINI_API_KEY", fake_key)
    get_settings.cache_clear()

    async def fake_post(url, json=None, headers=None):
        raise RuntimeError(f"boom with {fake_key} and x-goog-api-key={fake_key}")

    cm, _ = _mock_async_client(fake_post)
    with caplog.at_level(logging.WARNING, logger="krikbuzz.ai"):
        with patch("app.services.ai_service.httpx.AsyncClient", return_value=cm):
            res = await ai_service.call_gemini("test", retries=0)

    assert res is None
    assert fake_key not in caplog.text
    assert "[REDACTED]" in caplog.text


async def test_background_commentary_throttled_and_deduplicated(isolated_app, monkeypatch):
    fake_key = "unit-test-secret-comm-key-777"
    monkeypatch.setenv("GEMINI_API_KEY", fake_key)
    monkeypatch.setenv("GEMINI_AUTO_COMMENTARY_ENABLED", "true")
    monkeypatch.setenv("GEMINI_COMMENTARY_MIN_INTERVAL_SECONDS", "60")
    get_settings.cache_clear()

    call_count = 0

    async def fake_post(url, json=None, headers=None):
        nonlocal call_count
        call_count += 1
        return _mock_response(
            200,
            {"candidates": [{"content": {"parts": [{"text": "Massive strike over mid-wicket!"}]}}]},
        )

    cm, _ = _mock_async_client(fake_post)
    dot_ball = {
        "match_id": "demo", "seq": 100, "over": 2, "ball": 1,
        "batsman": "Virat Kohli", "bowler": "Jofra Archer",
        "runs": 0, "extras": 0, "extra_type": None, "is_legal": True, "wicket": False,
    }
    six_ball_1 = {**dot_ball, "seq": 101, "ball": 2, "runs": 6}
    six_ball_2 = {**dot_ball, "seq": 102, "ball": 3, "runs": 4}

    with patch("app.services.ai_service.httpx.AsyncClient", return_value=cm):
        c_dot = await ai_service.generate_commentary_for_ball("demo", dot_ball)
        c_six1 = await ai_service.generate_commentary_for_ball("demo", six_ball_1)
        c_six2 = await ai_service.generate_commentary_for_ball("demo", six_ball_2)

    # Routine dot ball skipped; first key event called Gemini; second key event throttled to template
    assert call_count == 1
    assert "Dot ball" in c_dot
    assert c_six1 == "Massive strike over mid-wicket!"
    assert "FOUR!" in c_six2

    # Dedup guard rejects scheduling same (match_id, seq) twice
    assert ai_service._gemini_limiter.mark_commentary_scheduled("demo", 101) is True
    assert ai_service._gemini_limiter.mark_commentary_scheduled("demo", 101) is False


async def test_global_rpm_cap_blocks_excess_calls(monkeypatch):
    fake_key = "unit-test-secret-rpm-key-333"
    monkeypatch.setenv("GEMINI_API_KEY", fake_key)
    monkeypatch.setenv("GEMINI_MAX_RPM", "2")
    get_settings.cache_clear()

    call_count = 0

    async def fake_post(url, json=None, headers=None):
        nonlocal call_count
        call_count += 1
        return _mock_response(
            200,
            {"candidates": [{"content": {"parts": [{"text": "ok"}]}}]},
        )

    cm, _ = _mock_async_client(fake_post)
    with patch("app.services.ai_service.httpx.AsyncClient", return_value=cm):
        r1 = await ai_service.call_gemini("1", retries=0)
        r2 = await ai_service.call_gemini("2", retries=0)
        r3 = await ai_service.call_gemini("3", retries=0)

    assert [r1, r2, r3] == ["ok", "ok", None]
    assert call_count == 2
