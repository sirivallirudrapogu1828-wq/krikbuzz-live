import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.database import get_db
from app.schemas import ChatMessageRequest
from app.security import get_current_user
from app.services.moderation import moderate_chat_message, rate_limiter
from app.services.ws_manager import ws_manager

router = APIRouter(prefix="/api/matches", tags=["chat"])


@router.get("/{match_id}/chat")
async def get_chat_messages(
    match_id: str,
    limit: int = Query(default=60, ge=1, le=200),
):
    db = get_db()
    match = await db.matches.find_one({"match_id": match_id}, {"_id": 0})
    if not match:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Match '{match_id}' not found")

    docs = (
        await db.chat_messages.find({"match_id": match_id}, {"_id": 0})
        .sort("created_at", -1)
        .limit(limit)
        .to_list(length=limit)
    )
    docs.reverse()
    return {"messages": docs}


@router.post("/{match_id}/chat", status_code=status.HTTP_201_CREATED)
async def post_chat_message(
    match_id: str,
    payload: ChatMessageRequest,
    user: dict = Depends(get_current_user),
):
    db = get_db()
    match = await db.matches.find_one({"match_id": match_id}, {"_id": 0})
    if not match:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Match '{match_id}' not found")

    # 1. Rate limiting: max 5 messages per 10 seconds per user -> HTTP 429
    allowed, retry_after = rate_limiter.check_and_record(user["id"])
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded: max 5 messages per 10 seconds. Retry in {retry_after}s.",
            headers={"Retry-After": str(retry_after)},
        )

    # 2. AI Moderation (Gemini + safety filter) -> HTTP 422 if blocked
    mod_result = await moderate_chat_message(payload.text)
    if not mod_result.get("allowed", False):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Message blocked by moderation: {mod_result.get('reason', 'Inappropriate content')}",
        )

    msg_doc = {
        "id": str(uuid.uuid4()),
        "match_id": match_id,
        "user_id": user["id"],
        "username": user["name"],
        "role": user["role"],
        "text": payload.text,
        "moderation_provider": mod_result.get("provider", "safety-filter"),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    await db.chat_messages.insert_one(msg_doc)
    msg_doc.pop("_id", None)

    # 3. Realtime broadcast via WebSocket (never broadcast rejected messages!)
    await ws_manager.broadcast(
        match_id,
        {"type": "chat", "match_id": match_id, "message": msg_doc},
    )

    return {"message": msg_doc}
