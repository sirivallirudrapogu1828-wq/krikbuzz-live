import logging
import uuid
from datetime import datetime, timezone

from app.config import get_settings
from app.database import get_db
from app.security import hash_password

logger = logging.getLogger("krikbuzz.seed")

DEMO_MATCH = {
    "match_id": "demo",
    "title": "India Warriors vs Royal Strikers — T5 Live Showcase",
    "venue": "M. Chinnaswamy Stadium, Bengaluru",
    "team_a": "India Warriors",
    "team_b": "Royal Strikers",
    "team_a_short": "IND",
    "team_b_short": "RST",
    "max_overs": 5,
    "current_cycle": 1,
    "status": "live",
    "players_a": [
        "Rohit Sharma",
        "Virat Kohli",
        "Suryakumar Yadav",
        "Hardik Pandya",
        "Rishabh Pant",
        "Ravindra Jadeja",
        "Axar Patel",
        "Kuldeep Yadav",
        "Jasprit Bumrah",
        "Mohammed Siraj",
        "Arshdeep Singh",
    ],
    "players_b": [
        "Jos Buttler",
        "Phil Salt",
        "Will Jacks",
        "Harry Brook",
        "Liam Livingstone",
        "Sam Curran",
        "Moeen Ali",
        "Jofra Archer",
        "Adil Rashid",
        "Mark Wood",
        "Reece Topley",
    ],
    "bowlers_a": ["Jasprit Bumrah", "Arshdeep Singh", "Mohammed Siraj", "Kuldeep Yadav", "Hardik Pandya"],
    "bowlers_b": ["Jofra Archer", "Mark Wood", "Sam Curran", "Adil Rashid", "Reece Topley"],
}


async def seed_admin_and_demo() -> None:
    """Idempotently ensure the configured admin account and live 'demo' match exist."""
    settings = get_settings()
    db = get_db()
    now = datetime.now(timezone.utc).isoformat()

    # 1. Seed admin account from environment (never via public signup)
    admin_email = settings.admin_email.strip().lower()
    existing_admin = await db.users.find_one({"email": admin_email})
    if not existing_admin:
        await db.users.insert_one(
            {
                "id": str(uuid.uuid4()),
                "name": settings.admin_name,
                "email": admin_email,
                "password_hash": hash_password(settings.admin_password),
                "role": "admin",
                "created_at": now,
            }
        )
        logger.info("Seeded admin account: %s", admin_email)

    # 2. Seed demo match
    demo_id = settings.demo_match_id
    existing_match = await db.matches.find_one({"match_id": demo_id})
    if not existing_match:
        match_doc = {
            **DEMO_MATCH,
            "match_id": demo_id,
            "last_seq": 0,
            "created_at": now,
            "updated_at": now,
        }
        await db.matches.insert_one(match_doc)
        logger.info("Seeded demo match '%s'", demo_id)

        # Seed 4 opening deliveries so visitors immediately see a realistic live scoreboard
        opening_balls = [
            {
                "match_id": demo_id,
                "cycle": 1,
                "innings": 1,
                "seq": 1,
                "over": 1,
                "ball": 1,
                "batsman": "Rohit Sharma",
                "non_striker": "Virat Kohli",
                "bowler": "Jofra Archer",
                "runs": 4,
                "extras": 0,
                "extra_type": None,
                "is_legal": True,
                "wicket": False,
                "wicket_type": None,
                "dismissed_batsman": None,
                "batting_team": "India Warriors",
                "bowling_team": "Royal Strikers",
                "timestamp": now,
                "commentary": "FOUR! Rohit Sharma punches Jofra Archer through the covers to open the match.",
            },
            {
                "match_id": demo_id,
                "cycle": 1,
                "innings": 1,
                "seq": 2,
                "over": 1,
                "ball": 2,
                "batsman": "Rohit Sharma",
                "non_striker": "Virat Kohli",
                "bowler": "Jofra Archer",
                "runs": 1,
                "extras": 0,
                "extra_type": None,
                "is_legal": True,
                "wicket": False,
                "wicket_type": None,
                "dismissed_batsman": None,
                "batting_team": "India Warriors",
                "bowling_team": "Royal Strikers",
                "timestamp": now,
                "commentary": "1 run taken by Rohit Sharma with a gentle nudge off Jofra Archer.",
            },
            {
                "match_id": demo_id,
                "cycle": 1,
                "innings": 1,
                "seq": 3,
                "over": 1,
                "ball": 3,
                "batsman": "Virat Kohli",
                "non_striker": "Rohit Sharma",
                "bowler": "Jofra Archer",
                "runs": 0,
                "extras": 1,
                "extra_type": "wide",
                "is_legal": False,
                "wicket": False,
                "wicket_type": None,
                "dismissed_batsman": None,
                "batting_team": "India Warriors",
                "bowling_team": "Royal Strikers",
                "timestamp": now,
                "commentary": "Wide ball from Jofra Archer. 1 extra run conceded.",
            },
            {
                "match_id": demo_id,
                "cycle": 1,
                "innings": 1,
                "seq": 4,
                "over": 1,
                "ball": 3,
                "batsman": "Virat Kohli",
                "non_striker": "Rohit Sharma",
                "bowler": "Jofra Archer",
                "runs": 6,
                "extras": 0,
                "extra_type": None,
                "is_legal": True,
                "wicket": False,
                "wicket_type": None,
                "dismissed_batsman": None,
                "batting_team": "India Warriors",
                "bowling_team": "Royal Strikers",
                "timestamp": now,
                "commentary": "SIX! Virat Kohli lofts Jofra Archer effortlessly over long-on!",
            },
        ]
        for b in opening_balls:
            await db.balls.insert_one(b)
        await db.matches.update_one({"match_id": demo_id}, {"$set": {"last_seq": 4}})
        logger.info("Seeded %d opening deliveries for '%s'", len(opening_balls), demo_id)
