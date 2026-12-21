from typing import Any, Dict, List, Optional, Tuple

from app.database import get_db
from app.services.cricket import compute_over_runs

BUCKETS = ["0-5", "6-10", "11+"]


def runs_to_bucket(runs: int) -> str:
    if runs <= 5:
        return "0-5"
    if runs <= 10:
        return "6-10"
    return "11+"


def score_prediction(predicted_bucket: str, actual_runs: int) -> Tuple[int, str]:
    """Return (points, actual_bucket): 10 exact, 3 adjacent, 0 otherwise."""
    actual_bucket = runs_to_bucket(actual_runs)
    pred_idx = BUCKETS.index(predicted_bucket)
    actual_idx = BUCKETS.index(actual_bucket)
    diff = abs(pred_idx - actual_idx)
    if diff == 0:
        return 10, actual_bucket
    if diff == 1:
        return 3, actual_bucket
    return 0, actual_bucket


async def settle_completed_overs(match_id: str, cycle: int) -> List[Dict[str, Any]]:
    """Score any pending predictions whose target over has completed.

    Returns list of newly settled prediction summaries.
    """
    db = get_db()
    pending = await db.predictions.find(
        {"match_id": match_id, "cycle": cycle, "status": "pending"},
        {"_id": 0},
    ).to_list(length=5000)

    if not pending:
        return []

    balls = await db.balls.find(
        {"match_id": match_id, "cycle": cycle},
        {"_id": 0},
    ).to_list(length=5000)

    settled: List[Dict[str, Any]] = []
    # Cache over totals
    over_cache: Dict[Tuple[int, int], Tuple[int, bool]] = {}

    for pred in pending:
        inn = int(pred["innings"])
        ov = int(pred["over"])
        key = (inn, ov)
        if key not in over_cache:
            over_cache[key] = compute_over_runs(balls, cycle=cycle, innings=inn, over=ov)

        actual_runs, is_complete = over_cache[key]
        if not is_complete:
            continue

        points, actual_bucket = score_prediction(pred["bucket"], actual_runs)
        is_exact = points == 10

        await db.predictions.update_one(
            {"id": pred["id"]},
            {
                "$set": {
                    "status": "scored",
                    "actual_runs": actual_runs,
                    "actual_bucket": actual_bucket,
                    "points": points,
                    "is_exact": is_exact,
                }
            },
        )
        settled.append(
            {
                "id": pred["id"],
                "user_id": pred["user_id"],
                "innings": inn,
                "over": ov,
                "bucket": pred["bucket"],
                "actual_runs": actual_runs,
                "actual_bucket": actual_bucket,
                "points": points,
                "is_exact": is_exact,
            }
        )

    return settled


async def get_leaderboard(match_id: str, current_user_id: Optional[str] = None) -> Dict[str, Any]:
    """Compute sorted leaderboard from stored predictions with consistent tie ranks."""
    db = get_db()
    preds = await db.predictions.find({"match_id": match_id}, {"_id": 0}).to_list(length=10000)

    stats: Dict[str, Dict[str, Any]] = {}
    for p in preds:
        uid = p["user_id"]
        entry = stats.setdefault(
            uid,
            {
                "user_id": uid,
                "username": p.get("username", "Fan"),
                "total_points": 0,
                "correct_predictions": 0,
                "adjacent_predictions": 0,
                "total_predictions": 0,
                "scored_predictions": 0,
            },
        )
        entry["total_predictions"] += 1
        if p.get("status") == "scored":
            entry["scored_predictions"] += 1
            pts = int(p.get("points", 0))
            entry["total_points"] += pts
            if pts == 10:
                entry["correct_predictions"] += 1
            elif pts == 3:
                entry["adjacent_predictions"] += 1

    # Deterministic sorting: points DESC, correct DESC, total_predictions ASC, username ASC
    ordered = sorted(
        stats.values(),
        key=lambda x: (-x["total_points"], -x["correct_predictions"], x["total_predictions"], x["username"].lower()),
    )

    leaderboard: List[Dict[str, Any]] = []
    prev_key = None
    rank = 0
    current_user_entry = None

    for idx, entry in enumerate(ordered, start=1):
        tie_key = (entry["total_points"], entry["correct_predictions"])
        if tie_key != prev_key:
            rank = idx
            prev_key = tie_key
        row = {
            "rank": rank,
            "user_id": entry["user_id"],
            "username": entry["username"],
            "total_points": entry["total_points"],
            "correct_predictions": entry["correct_predictions"],
            "adjacent_predictions": entry["adjacent_predictions"],
            "total_predictions": entry["total_predictions"],
            "scored_predictions": entry["scored_predictions"],
        }
        leaderboard.append(row)
        if current_user_id and entry["user_id"] == current_user_id:
            current_user_entry = row

    return {
        "match_id": match_id,
        "leaderboard": leaderboard,
        "current_user": current_user_entry,
    }
