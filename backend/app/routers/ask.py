from fastapi import APIRouter, HTTPException, status

from app.database import get_db
from app.schemas import AskRequest, AskResponse
from app.services.ai_service import answer_match_question

router = APIRouter(prefix="/api/matches", tags=["ai"])


@router.post("/{match_id}/ask", response_model=AskResponse)
async def ask_the_match(match_id: str, payload: AskRequest):
    db = get_db()
    match = await db.matches.find_one({"match_id": match_id}, {"_id": 0})
    if not match:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Match '{match_id}' not found",
        )
    return await answer_match_question(match_id, payload.question)
