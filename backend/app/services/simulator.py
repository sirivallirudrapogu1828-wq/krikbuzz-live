import asyncio
import logging
import os
import random
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from app.config import get_settings
from app.database import DuplicateKeyError, get_db
from app.services.ai_service import schedule_commentary_task
from app.services.cricket import (
    compute_scoreboard,
    get_next_delivery_position,
    serialize_ball,
)
from app.services.predictions import get_leaderboard, settle_completed_overs
from app.services.ws_manager import ws_manager

logger = logging.getLogger("krikbuzz.simulator")

WICKET_TYPES = ["caught", "bowled", "lbw", "caught behind", "run out"]


class BallSimulator:
    """Automatic continuous ball simulator with duplicate-loop protection.

    Uses both an in-process asyncio lock/task guard and a MongoDB lease document
    (``simulator_locks``) so restarts or multi-worker deployments do not emit
    duplicate deliveries for ``match_id='demo'``.
    """

    def __init__(self):
        self._owner_id = f"worker-{os.getpid()}-{id(self)}"
        self._task: Optional[asyncio.Task] = None
        self._running = False
        self._paused = False
        self._interval: float = 2.5
        self._emit_lock = asyncio.Lock()
        self._lease_ttl_seconds = 15

    @property
    def is_running(self) -> bool:
        return self._running and not self._paused

    @property
    def interval_seconds(self) -> float:
        return self._interval

    async def start(self, match_id: Optional[str] = None, interval: Optional[float] = None) -> None:
        settings = get_settings()
        target_match = match_id or settings.demo_match_id
        self._interval = interval if interval is not None else settings.simulator_interval_seconds
        self._paused = False

        if self._task and not self._task.done():
            self._running = True
            return

        self._running = True
        self._task = asyncio.create_task(self._loop(target_match))
        logger.info("Ball simulator loop started for match '%s' (interval=%.2fs)", target_match, self._interval)

    async def stop(self) -> None:
        self._running = False
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        self._task = None
        await self._release_lease(get_settings().demo_match_id)

    async def pause(self, match_id: str) -> None:
        self._paused = True
        db = get_db()
        await db.matches.update_one({"match_id": match_id}, {"$set": {"status": "paused"}})
        await ws_manager.broadcast(match_id, {"type": "match_status", "match_id": match_id, "status": "paused"})

    async def resume(self, match_id: str, interval: Optional[float] = None) -> None:
        if interval is not None:
            self._interval = interval
        self._paused = False
        db = get_db()
        await db.matches.update_one({"match_id": match_id}, {"$set": {"status": "live"}})
        await ws_manager.broadcast(match_id, {"type": "match_status", "match_id": match_id, "status": "live"})
        if not self._task or self._task.done():
            await self.start(match_id, self._interval)

    async def _acquire_or_renew_lease(self, match_id: str) -> bool:
        """Prevent duplicate simulator loops across multiple backend processes."""
        db = get_db()
        now = datetime.now(timezone.utc)
        expires = now + timedelta(seconds=self._lease_ttl_seconds)

        existing = await db.simulator_locks.find_one({"match_id": match_id})
        if not existing:
            try:
                await db.simulator_locks.insert_one(
                    {
                        "match_id": match_id,
                        "owner": self._owner_id,
                        "expires_at": expires.isoformat(),
                        "updated_at": now.isoformat(),
                    }
                )
                return True
            except DuplicateKeyError:
                return False

        # Already owned by us -> renew
        if existing.get("owner") == self._owner_id:
            await db.simulator_locks.update_one(
                {"match_id": match_id, "owner": self._owner_id},
                {"$set": {"expires_at": expires.isoformat(), "updated_at": now.isoformat()}},
            )
            return True

        # Expired lease -> attempt takeover
        try:
            exp_dt = datetime.fromisoformat(existing["expires_at"])
            if exp_dt.tzinfo is None:
                exp_dt = exp_dt.replace(tzinfo=timezone.utc)
        except Exception:
            exp_dt = now - timedelta(seconds=1)

        if exp_dt <= now:
            res = await db.simulator_locks.update_one(
                {"match_id": match_id, "owner": existing.get("owner")},
                {"$set": {"owner": self._owner_id, "expires_at": expires.isoformat(), "updated_at": now.isoformat()}},
            )
            return bool(getattr(res, "modified_count", 1))

        return False

    async def _release_lease(self, match_id: str) -> None:
        try:
            db = get_db()
            await db.simulator_locks.delete_one({"match_id": match_id, "owner": self._owner_id})
        except Exception:
            pass

    async def _loop(self, match_id: str) -> None:
        try:
            while self._running:
                await asyncio.sleep(self._interval)
                if self._paused:
                    continue
                try:
                    has_lease = await self._acquire_or_renew_lease(match_id)
                    if not has_lease:
                        continue
                    await self.emit_next_ball(match_id)
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    logger.exception("Error emitting simulated ball for '%s': %s", match_id, exc)
        except asyncio.CancelledError:
            logger.info("Ball simulator loop stopped for '%s'", match_id)
            raise

    def _choose_outcome(self) -> Tuple[int, int, Optional[str], bool, bool, Optional[str]]:
        """Return (runs, extras, extra_type, is_legal, wicket, wicket_type)."""
        roll = random.random()
        if roll < 0.055:
            # Wide
            return 0, 1, "wide", False, False, None
        if roll < 0.085:
            # No-ball (occasionally hit for boundary)
            nb_runs = random.choices([0, 1, 2, 4, 6], weights=[35, 30, 10, 15, 10], k=1)[0]
            return nb_runs, 1, "no_ball", False, False, None
        if roll < 0.145:
            # Wicket
            return 0, 0, None, True, True, random.choice(WICKET_TYPES)

        # Standard legal scoring delivery
        runs = random.choices([0, 1, 2, 3, 4, 6], weights=[28, 30, 12, 3, 18, 9], k=1)[0]
        return runs, 0, None, True, False, None

    def _resolve_players(
        self,
        innings_balls: List[Dict[str, Any]],
        batting_order: List[str],
        bowling_attack: List[str],
        next_over: int,
    ) -> Tuple[str, str, str]:
        """Compute current (striker, non_striker, bowler) cleanly from innings history."""
        out_set = set()
        striker = batting_order[0]
        non_striker = batting_order[1]
        next_idx = 2

        for b in innings_balls:
            runs = int(b.get("runs", 0))
            is_legal = bool(b.get("is_legal", True))
            if b.get("wicket"):
                dismissed = b.get("dismissed_batsman") or b["batsman"]
                out_set.add(dismissed)
                incoming = batting_order[next_idx] if next_idx < len(batting_order) else f"Batter {next_idx + 1}"
                next_idx += 1
                if dismissed == striker:
                    striker = incoming
                else:
                    non_striker = incoming
            elif runs % 2 == 1:
                striker, non_striker = non_striker, striker

            # Rotate strike at end of completed legal over
            if is_legal and int(b.get("ball", 1)) == 6:
                striker, non_striker = non_striker, striker

        bowler = bowling_attack[(next_over - 1) % len(bowling_attack)]
        return striker, non_striker, bowler

    async def reset_cycle(self, match_id: str) -> Dict[str, Any]:
        """Start a fresh demo match cycle while preserving strictly increasing seq."""
        db = get_db()
        match = await db.matches.find_one({"match_id": match_id}, {"_id": 0})
        if not match:
            raise ValueError(f"Match '{match_id}' not found")
        new_cycle = int(match.get("current_cycle", 1)) + 1
        await db.matches.update_one(
            {"match_id": match_id},
            {
                "$set": {
                    "current_cycle": new_cycle,
                    "status": "live",
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }
            },
        )
        await ws_manager.broadcast(
            match_id,
            {"type": "match_status", "match_id": match_id, "status": "live", "cycle": new_cycle},
        )
        return {"match_id": match_id, "cycle": new_cycle, "status": "live"}

    async def emit_next_ball(self, match_id: str) -> Dict[str, Any]:
        """Generate, persist, broadcast one delivery, score completed overs, and queue AI commentary."""
        async with self._emit_lock:
            db = get_db()
            match = await db.matches.find_one({"match_id": match_id}, {"_id": 0})
            if not match:
                raise ValueError(f"Match '{match_id}' not found")

            all_balls = await db.balls.find({"match_id": match_id}, {"_id": 0}).sort("seq", 1).to_list(length=10000)
            cycle = int(match.get("current_cycle", 1))
            max_overs = int(match.get("max_overs", 5))

            sb = compute_scoreboard(match, all_balls)

            # Loop into a fresh demo match cycle automatically once match completes
            if sb["status"] == "completed":
                cycle += 1
                await db.matches.update_one(
                    {"match_id": match_id},
                    {
                        "$set": {
                            "current_cycle": cycle,
                            "status": "live",
                            "updated_at": datetime.now(timezone.utc).isoformat(),
                        }
                    },
                )
                await ws_manager.broadcast(
                    match_id,
                    {"type": "match_status", "match_id": match_id, "status": "live", "cycle": cycle},
                )
                match["current_cycle"] = cycle
                match["status"] = "live"
                sb = compute_scoreboard(match, all_balls)

            current_innings = sb["current_innings"]
            cycle_balls = [b for b in all_balls if int(b.get("cycle", 1)) == cycle]
            innings_balls = [b for b in cycle_balls if int(b["innings"]) == current_innings]

            if current_innings == 1:
                batting_team = match["team_a"]
                bowling_team = match["team_b"]
                batting_order = match["players_a"]
                bowling_attack = match["bowlers_b"]
            else:
                batting_team = match["team_b"]
                bowling_team = match["team_a"]
                batting_order = match["players_b"]
                bowling_attack = match["bowlers_a"]

            over_num, ball_slot, _ = get_next_delivery_position(innings_balls)
            if over_num > max_overs:
                # Edge safety transition to innings 2 or new cycle
                if current_innings == 1:
                    current_innings = 2
                    innings_balls = []
                    batting_team = match["team_b"]
                    bowling_team = match["team_a"]
                    batting_order = match["players_b"]
                    bowling_attack = match["bowlers_a"]
                    over_num, ball_slot = 1, 1
                else:
                    await self.reset_cycle(match_id)
                    return await self.emit_next_ball(match_id)

            striker, non_striker, bowler = self._resolve_players(
                innings_balls, batting_order, bowling_attack, over_num
            )
            runs, extras, extra_type, is_legal, wicket, wicket_type = self._choose_outcome()

            last_seq = max((int(b["seq"]) for b in all_balls), default=0)
            next_seq = last_seq + 1
            now_iso = datetime.now(timezone.utc).isoformat()

            ball_doc = {
                "match_id": match_id,
                "cycle": cycle,
                "innings": current_innings,
                "seq": next_seq,
                "over": over_num,
                "ball": ball_slot,
                "batsman": striker,
                "non_striker": non_striker,
                "bowler": bowler,
                "runs": runs,
                "extras": extras,
                "extra_type": extra_type,
                "is_legal": is_legal,
                "wicket": wicket,
                "wicket_type": wicket_type,
                "dismissed_batsman": striker if wicket else None,
                "batting_team": batting_team,
                "bowling_team": bowling_team,
                "timestamp": now_iso,
                "commentary": "",
            }

            await db.balls.insert_one(ball_doc)
            await db.matches.update_one(
                {"match_id": match_id},
                {
                    "$set": {
                        "last_seq": next_seq,
                        "status": "paused" if self._paused else "live",
                        "updated_at": now_iso,
                    }
                },
            )

            # Immediately broadcast ball over WebSocket (< 1s fan-out)
            ws_payload = serialize_ball(ball_doc, include_type=True)
            await ws_manager.broadcast(match_id, ws_payload)

            # If this delivery completed an over, settle predictions & broadcast leaderboard
            if is_legal and ball_slot == 6:
                settled = await settle_completed_overs(match_id, cycle)
                if settled:
                    lb = await get_leaderboard(match_id)
                    await ws_manager.broadcast(
                        match_id,
                        {
                            "type": "leaderboard",
                            "match_id": match_id,
                            "settled_count": len(settled),
                            "leaderboard": lb["leaderboard"],
                        },
                    )

            # Schedule non-blocking async AI commentary generation
            schedule_commentary_task(match_id, ball_doc)

            return serialize_ball(ball_doc)


ball_simulator = BallSimulator()
