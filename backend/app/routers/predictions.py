import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status

from app.database import DuplicateKeyError, get_db
from app.schemas import PredictionRequest
from app.security import get_current_user, get_optional_user
from app.services.cricket import compute_scoreboard
from app.services.predictions import get_leaderboard

router = APIRouter(prefix="/api/matches", tags=["predictions"])


@router.post("/{match_id}/predictions", status_code=status.HTTP_201_CREATED)
async def submit_prediction(
    match_id: str,
    payload: PredictionRequest,
    user: dict = Depends(get_current_user),
):
    db = get_db()
    match = await db.matches.find_one({"match_id": match_id}, {"_id": 0})
    if not match:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Match '{match_id}' not found")

    max_overs = int(match.get("max_overs", 5))
    if payload.over > max_overs:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Target over must be between 1 and {max_overs}",
        )

    all_balls = await db.balls.find({"match_id": match_id}, {"_id": 0}).sort("seq", 1).to_list(length=10000)
    sb = compute_scoreboard(match, all_balls)
    cycle = sb["cycle"]
    current_innings = sb["current_innings"]

    # Lock check: target over must NOT have begun yet
    if sb["status"] == "completed":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Match has completed. Wait for the next match cycle to submit predictions.",
        )

    if payload.innings < current_innings:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Predictions are locked: Innings {payload.innings} has already finished.",
        )

    if payload.innings == current_innings:
        # An over has started as soon as the previous over is completed (or during over 1 if any ball bowled)
        active_inn = sb["innings_2"] if current_innings == 2 else sb["innings_1"]
        inn_balls_exist = active_inn["legal_balls"] > 0 or active_inn["extras"] > 0
        next_open_over = (
            active_inn["completed_overs"] + 2
            if active_inn["balls_in_current_over"] > 0 or (active_inn["completed_overs"] == 0 and inn_balls_exist)
            else active_inn["completed_overs"] + 1
        )
        if payload.over < next_open_over:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Predictions are locked for Innings {payload.innings} Over {payload.over}. "
                    f"Please predict Over {next_open_over} or later."
                ),
            )

    doc = {
        "id": str(uuid.uuid4()),
        "user_id": user["id"],
        "username": user["name"],
        "match_id": match_id,
        "cycle": cycle,
        "innings": payload.innings,
        "over": payload.over,
        "bucket": payload.bucket,
        "status": "pending",
        "points": None,
        "actual_runs": None,
        "actual_bucket": None,
        "is_exact": False,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }

    try:
        await db.predictions.insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"You have already submitted a prediction for Innings {payload.innings} Over {payload.over}.",
        )

    doc.pop("_id", None)
    return {"prediction": doc}


@router.get("/{match_id}/predictions")
async def get_my_predictions(
    match_id: str,
    user: dict = Depends(get_current_user),
):
    db = get_db()
    preds = (
        await db.predictions.find(
            {"match_id": match_id, "user_id": user["id"]},
            {"_id": 0},
        )
        .sort("created_at", -1)
        .to_list(length=200)
    )
    return {"predictions": preds}


@router.get("/{match_id}/leaderboard")
async def leaderboard(
    match_id: str,
    user: Optional[dict] = Depends(get_optional_user),
):
    db = get_db()
    match = await db.matches.find_one({"match_id": match_id}, {"_id": 0})
    if not match:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Match '{match_id}' not found")
    return await get_leaderboard(match_id, current_user_id=user["id"] if user else None)
