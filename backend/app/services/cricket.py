from typing import Any, Dict, List, Optional, Tuple


def format_overs(legal_balls: int) -> str:
    return f"{legal_balls // 6}.{legal_balls % 6}"


def calc_run_rate(total_runs: int, legal_balls: int) -> float:
    if legal_balls <= 0:
        return 0.0
    return round((total_runs * 6.0) / legal_balls, 2)


def ball_total_runs(ball: Dict[str, Any]) -> int:
    return int(ball.get("runs", 0)) + int(ball.get("extras", 0))


def serialize_ball(ball: Dict[str, Any], include_type: bool = False) -> Dict[str, Any]:
    """Return a clean JSON-serializable ball document without Mongo _id."""
    doc = {
        "match_id": ball["match_id"],
        "cycle": int(ball.get("cycle", 1)),
        "innings": int(ball["innings"]),
        "seq": int(ball["seq"]),
        "over": int(ball["over"]),
        "ball": int(ball["ball"]),
        "batsman": ball["batsman"],
        "non_striker": ball.get("non_striker", ""),
        "bowler": ball["bowler"],
        "runs": int(ball.get("runs", 0)),
        "extras": int(ball.get("extras", 0)),
        "extra_type": ball.get("extra_type"),
        "total_runs": ball_total_runs(ball),
        "is_legal": bool(ball.get("is_legal", True)),
        "wicket": bool(ball.get("wicket", False)),
        "wicket_type": ball.get("wicket_type"),
        "dismissed_batsman": ball.get("dismissed_batsman"),
        "batting_team": ball.get("batting_team", ""),
        "bowling_team": ball.get("bowling_team", ""),
        "timestamp": ball["timestamp"],
        "commentary": ball.get("commentary", ""),
    }
    if include_type:
        doc["type"] = "ball"
    return doc


def compute_innings_summary(
    balls: List[Dict[str, Any]],
    batting_team: str,
    bowling_team: str,
    batting_order: List[str],
    max_overs: int,
    target: Optional[int] = None,
) -> Dict[str, Any]:
    total_runs = 0
    wickets = 0
    legal_balls = 0
    extras_total = 0
    wides = 0
    no_balls = 0
    fours = 0
    sixes = 0

    batters: Dict[str, Dict[str, Any]] = {}
    bowlers: Dict[str, Dict[str, Any]] = {}
    fow: List[Dict[str, Any]] = []
    overs_map: Dict[int, Dict[str, Any]] = {}

    def ensure_batter(name: str) -> Dict[str, Any]:
        if name not in batters:
            batters[name] = {
                "name": name,
                "runs": 0,
                "balls": 0,
                "fours": 0,
                "sixes": 0,
                "out": False,
                "dismissal": "not out",
                "strike_rate": 0.0,
            }
        return batters[name]

    def ensure_bowler(name: str) -> Dict[str, Any]:
        if name not in bowlers:
            bowlers[name] = {
                "name": name,
                "legal_balls": 0,
                "overs": "0.0",
                "runs": 0,
                "wickets": 0,
                "wides": 0,
                "no_balls": 0,
                "economy": 0.0,
            }
        return bowlers[name]

    last_striker = batting_order[0] if batting_order else "Batsman 1"
    last_non_striker = batting_order[1] if len(batting_order) > 1 else "Batsman 2"
    last_bowler = ""
    last_updated = None

    for b in balls:
        r = int(b.get("runs", 0))
        ex = int(b.get("extras", 0))
        ex_type = b.get("extra_type")
        is_legal = bool(b.get("is_legal", True))
        is_wicket = bool(b.get("wicket", False))
        ov = int(b["over"])
        bat_name = b["batsman"]
        ns_name = b.get("non_striker") or last_non_striker
        bowl_name = b["bowler"]

        total_runs += r + ex
        extras_total += ex
        if ex_type == "wide":
            wides += ex
        elif ex_type == "no_ball":
            no_balls += ex
        if r == 4:
            fours += 1
        elif r == 6:
            sixes += 1

        if is_legal:
            legal_balls += 1

        bat = ensure_batter(bat_name)
        ensure_batter(ns_name)
        bat["runs"] += r
        if ex_type != "wide":
            bat["balls"] += 1
        if r == 4:
            bat["fours"] += 1
        elif r == 6:
            bat["sixes"] += 1

        bowl = ensure_bowler(bowl_name)
        if is_legal:
            bowl["legal_balls"] += 1
        bowl["runs"] += r + ex
        if ex_type == "wide":
            bowl["wides"] += 1
        elif ex_type == "no_ball":
            bowl["no_balls"] += 1

        if is_wicket:
            wickets += 1
            bowl["wickets"] += 1
            dismissed = b.get("dismissed_batsman") or bat_name
            dismissed_entry = ensure_batter(dismissed)
            dismissed_entry["out"] = True
            dismissed_entry["dismissal"] = b.get("wicket_type") or "out"
            fow.append(
                {
                    "wicket": wickets,
                    "runs": total_runs,
                    "overs": format_overs(legal_balls),
                    "batsman": dismissed,
                }
            )

        over_entry = overs_map.setdefault(
            ov, {"over": ov, "runs": 0, "wickets": 0, "legal_balls": 0, "balls": []}
        )
        over_entry["runs"] += r + ex
        if is_wicket:
            over_entry["wickets"] += 1
        if is_legal:
            over_entry["legal_balls"] += 1
        over_entry["balls"].append(serialize_ball(b))

        last_striker = bat_name
        last_non_striker = ns_name
        last_bowler = bowl_name
        last_updated = b.get("timestamp")

    # Compute strike rates & economies
    for bat in batters.values():
        bat["strike_rate"] = round((bat["runs"] * 100.0) / bat["balls"], 2) if bat["balls"] > 0 else 0.0

    for bowl in bowlers.values():
        bowl["overs"] = format_overs(bowl["legal_balls"])
        bowl["economy"] = calc_run_rate(bowl["runs"], bowl["legal_balls"])

    # Determine currently active batsmen
    not_out = [b for b in batters.values() if not b["out"]]
    if len(not_out) >= 2:
        active_batsmen = not_out[:2]
    elif len(not_out) == 1:
        active_batsmen = not_out
    elif batting_order:
        active_batsmen = [
            {
                "name": batting_order[0],
                "runs": 0,
                "balls": 0,
                "fours": 0,
                "sixes": 0,
                "out": False,
                "dismissal": "not out",
                "strike_rate": 0.0,
            }
        ]
    else:
        active_batsmen = []

    current_over_num = (legal_balls // 6) + 1
    if current_over_num > max_overs:
        current_over_num = max_overs

    is_all_out = wickets >= 10
    is_overs_done = legal_balls >= max_overs * 6
    is_target_chased = target is not None and total_runs >= target
    completed = is_all_out or is_overs_done or is_target_chased

    balls_remaining = max(0, max_overs * 6 - legal_balls)
    runs_needed = max(0, target - total_runs) if target is not None else None
    required_run_rate = (
        round((runs_needed * 6.0) / balls_remaining, 2)
        if runs_needed is not None and runs_needed > 0 and balls_remaining > 0
        else 0.0
    )

    sorted_overs = [overs_map[k] for k in sorted(overs_map.keys())]
    completed_overs_list = [o for o in sorted_overs if o["legal_balls"] >= 6]
    last_over_summary = completed_overs_list[-1] if completed_overs_list else (sorted_overs[-1] if sorted_overs else None)

    return {
        "batting_team": batting_team,
        "bowling_team": bowling_team,
        "runs": total_runs,
        "wickets": wickets,
        "legal_balls": legal_balls,
        "overs": format_overs(legal_balls),
        "max_overs": max_overs,
        "completed_overs": legal_balls // 6,
        "balls_in_current_over": legal_balls % 6,
        "current_over_number": current_over_num,
        "run_rate": calc_run_rate(total_runs, legal_balls),
        "extras": extras_total,
        "wides": wides,
        "no_balls": no_balls,
        "fours": fours,
        "sixes": sixes,
        "target": target,
        "runs_needed": runs_needed,
        "balls_remaining": balls_remaining,
        "required_run_rate": required_run_rate,
        "completed": completed,
        "is_all_out": is_all_out,
        "is_target_chased": is_target_chased,
        "current_batsmen": active_batsmen,
        "striker": last_striker,
        "non_striker": last_non_striker,
        "current_bowler": bowlers.get(last_bowler) if last_bowler else None,
        "batting_card": list(batters.values()),
        "bowling_card": list(bowlers.values()),
        "fall_of_wickets": fow,
        "overs_breakdown": sorted_overs,
        "last_over": last_over_summary,
        "last_updated": last_updated,
    }


def compute_scoreboard(
    match: Dict[str, Any],
    balls: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Compute a complete, authoritative scoreboard strictly from stored balls."""
    max_overs = int(match.get("max_overs", 5))
    cycle = int(match.get("current_cycle", 1))
    team_a = match["team_a"]
    team_b = match["team_b"]
    players_a = match.get("players_a", [])
    players_b = match.get("players_b", [])

    # Filter to current cycle & sort monotonically by seq
    cycle_balls = sorted(
        [b for b in balls if int(b.get("cycle", 1)) == cycle],
        key=lambda x: int(x["seq"]),
    )

    inn1_balls = [b for b in cycle_balls if int(b["innings"]) == 1]
    inn2_balls = [b for b in cycle_balls if int(b["innings"]) == 2]

    inn1 = compute_innings_summary(
        inn1_balls,
        batting_team=team_a,
        bowling_team=team_b,
        batting_order=players_a,
        max_overs=max_overs,
        target=None,
    )

    target = inn1["runs"] + 1 if inn1["completed"] else None
    inn2 = compute_innings_summary(
        inn2_balls,
        batting_team=team_b,
        bowling_team=team_a,
        batting_order=players_b,
        max_overs=max_overs,
        target=target,
    )

    if inn1["completed"] and (inn2_balls or match.get("status") != "completed"):
        current_innings = 2
        active = inn2
    else:
        current_innings = 1
        active = inn1

    # Match status & winner
    result_text = None
    if inn1["completed"] and inn2["completed"]:
        status_str = "completed"
        if inn2["runs"] > inn1["runs"]:
            wkts_left = 10 - inn2["wickets"]
            result_text = f"{team_b} won by {wkts_left} wickets"
        elif inn1["runs"] > inn2["runs"]:
            margin = inn1["runs"] - inn2["runs"]
            result_text = f"{team_a} won by {margin} runs"
        else:
            result_text = "Match tied!"
    elif match.get("status") == "paused":
        status_str = "paused"
    else:
        status_str = "live"

    # Compute top scorer across match cycle (annotated with innings & team)
    inn1_batters = [{**b, "innings": 1, "team": team_a} for b in inn1["batting_card"]]
    inn2_batters = [{**b, "innings": 2, "team": team_b} for b in inn2["batting_card"]]
    all_batters = inn1_batters + inn2_batters
    top_scorer = max(all_batters, key=lambda x: (x["runs"], -x["balls"]), default=None)
    if top_scorer and top_scorer["runs"] == 0 and top_scorer["balls"] == 0:
        top_scorer = None

    active_batters = inn2_batters if current_innings == 2 else inn1_batters
    current_innings_top_scorer = max(active_batters, key=lambda x: (x["runs"], -x["balls"]), default=None)
    if current_innings_top_scorer and current_innings_top_scorer["runs"] == 0 and current_innings_top_scorer["balls"] == 0:
        current_innings_top_scorer = None

    inn1_bowlers = [{**bw, "innings": 1, "team": team_b} for bw in inn1["bowling_card"]]
    inn2_bowlers = [{**bw, "innings": 2, "team": team_a} for bw in inn2["bowling_card"]]
    all_bowlers = inn1_bowlers + inn2_bowlers
    top_bowler = max(all_bowlers, key=lambda x: (x["wickets"], -x["runs"]), default=None)
    if top_bowler and top_bowler["wickets"] == 0:
        top_bowler = None

    active_bowlers = inn2_bowlers if current_innings == 2 else inn1_bowlers
    current_innings_top_bowler = max(active_bowlers, key=lambda x: (x["wickets"], -x["runs"]), default=None)
    if current_innings_top_bowler and current_innings_top_bowler["wickets"] == 0:
        current_innings_top_bowler = None

    last_seq = max(int(match.get("last_seq", 0)), max((int(b["seq"]) for b in balls), default=0))
    last_ball = serialize_ball(cycle_balls[-1]) if cycle_balls else None

    # Active over balls
    active_over_num = active["current_over_number"]
    current_over_balls = [
        serialize_ball(b)
        for b in (inn2_balls if current_innings == 2 else inn1_balls)
        if int(b["over"]) == active_over_num
    ]
    recent_balls = [serialize_ball(b) for b in cycle_balls[-12:]]

    return {
        "match_id": match["match_id"],
        "title": match.get("title", f"{team_a} vs {team_b}"),
        "venue": match.get("venue", "Krikbuzz National Stadium"),
        "format": f"T{max_overs}",
        "cycle": cycle,
        "team_a": team_a,
        "team_b": team_b,
        "team_a_short": match.get("team_a_short", team_a[:3].upper()),
        "team_b_short": match.get("team_b_short", team_b[:3].upper()),
        "status": status_str,
        "result": result_text,
        "current_innings": current_innings,
        "batting_team": active["batting_team"],
        "bowling_team": active["bowling_team"],
        "runs": active["runs"],
        "wickets": active["wickets"],
        "overs": active["overs"],
        "max_overs": max_overs,
        "completed_overs": active["completed_overs"],
        "current_over_number": active["current_over_number"],
        "balls_in_current_over": active["balls_in_current_over"],
        "run_rate": active["run_rate"],
        "target": target if current_innings == 2 else None,
        "runs_needed": active["runs_needed"] if current_innings == 2 else None,
        "balls_remaining": active["balls_remaining"] if current_innings == 2 else None,
        "required_run_rate": active["required_run_rate"] if current_innings == 2 else 0.0,
        "current_batsmen": active["current_batsmen"],
        "current_bowler": active["current_bowler"],
        "extras": active["extras"],
        "fours": inn1["fours"] + inn2["fours"],
        "sixes": inn1["sixes"] + inn2["sixes"],
        "total_runs_match": inn1["runs"] + inn2["runs"],
        "total_wickets_match": inn1["wickets"] + inn2["wickets"],
        "top_scorer": top_scorer,
        "current_innings_top_scorer": current_innings_top_scorer,
        "top_bowler": top_bowler,
        "current_innings_top_bowler": current_innings_top_bowler,
        "innings_1": inn1,
        "innings_2": inn2,
        "current_over_balls": current_over_balls,
        "recent_balls": recent_balls,
        "last_ball": last_ball,
        "last_seq": last_seq,
        "total_balls_stored": len(balls),
        "cycle_balls_count": len(cycle_balls),
        "last_updated": last_ball["timestamp"] if last_ball else match.get("created_at"),
    }


def get_next_delivery_position(
    innings_balls: List[Dict[str, Any]],
) -> Tuple[int, int, int]:
    """Return (over, ball_slot, legal_balls_done) for the next delivery.

    over is 1-based; ball_slot is 1..6 (legal ball index inside the over).
    """
    legal_done = sum(1 for b in innings_balls if bool(b.get("is_legal", True)))
    over = (legal_done // 6) + 1
    ball_slot = (legal_done % 6) + 1
    return over, ball_slot, legal_done


def compute_over_runs(
    balls: List[Dict[str, Any]],
    cycle: int,
    innings: int,
    over: int,
) -> Tuple[int, bool]:
    """Return (total_runs_in_over, is_over_complete)."""
    over_balls = [
        b
        for b in balls
        if int(b.get("cycle", 1)) == cycle
        and int(b["innings"]) == innings
        and int(b["over"]) == over
    ]
    total = sum(ball_total_runs(b) for b in over_balls)
    legal_count = sum(1 for b in over_balls if bool(b.get("is_legal", True)))
    return total, legal_count >= 6
