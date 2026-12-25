from app.database import get_db
from app.services.cricket import calc_run_rate, format_overs
from tests.conftest import login_user, signup_fan


def test_chat_moderation_and_rate_limiting(client):
    fan = signup_fan(client, "chatfan@example.com", "pass123", "ChatFan").json()
    headers = {"Authorization": f"Bearer {fan['token']}"}

    # Unauthenticated chat rejected
    assert client.post("/api/matches/demo/chat", json={"text": "Hello"}).status_code == 401

    # Abusive / threatening message blocked with 422 and NOT saved
    bad = client.post("/api/matches/demo/chat", json={"text": "I will kill you idiot!"}, headers=headers)
    assert bad.status_code == 422
    hist_after_bad = client.get("/api/matches/demo/chat").json()["messages"]
    assert len(hist_after_bad) == 0

    # Rate limit: 5 messages per 10 seconds -> 6th returns 429
    # Note: the blocked message above already consumed 1 slot in the sliding window
    for i in range(4):
        ok = client.post("/api/matches/demo/chat", json={"text": f"What a shot #{i}!"}, headers=headers)
        assert ok.status_code == 201

    sixth = client.post("/api/matches/demo/chat", json={"text": "One too many!"}, headers=headers)
    assert sixth.status_code == 429


def test_ask_the_match_grounding_and_guardrails(client):
    # Top scorer in seeded demo data: Virat Kohli (6 off 1) vs Rohit Sharma (5 off 2)
    r1 = client.post("/api/matches/demo/ask", json={"question": "Who is the top scorer?"})
    assert r1.status_code == 200
    assert "Virat Kohli" in r1.json()["answer"]
    assert "6" in r1.json()["answer"]

    # Current score: 12/0 in 0.3 overs (4 + 1 + 1 wide + 6)
    r2 = client.post("/api/matches/demo/ask", json={"question": "What is the current score?"})
    assert r2.status_code == 200
    assert "12/0" in r2.json()["answer"]

    # Fours and sixes: 1 four, 1 six
    r3 = client.post("/api/matches/demo/ask", json={"question": "How many fours and sixes?"})
    assert r3.status_code == 200
    ans3 = r3.json()["answer"].lower()
    assert "1 four" in ans3 and "1 six" in ans3

    # Current bowler: Jofra Archer
    r4 = client.post("/api/matches/demo/ask", json={"question": "Who is the current bowler?"})
    assert r4.status_code == 200
    assert "Jofra Archer" in r4.json()["answer"]

    # Unsupported / external question MUST return exact fallback string
    r5 = client.post("/api/matches/demo/ask", json={"question": "What is the weather forecast tomorrow?"})
    assert r5.status_code == 200
    assert r5.json()["answer"] == "I don't have enough match data to answer that question."


async def test_ask_match_cross_innings_and_snapshot_consistency(client):
    """Regression: Innings 1 top scorer vs Innings 2 live snapshot must stay mutually consistent."""
    db = get_db()
    # Replace seeded cycle 1 balls with a complete 5-over Innings 1 + partial Innings 2 (8/1 in 1.1 ov)
    await db.balls.delete_many({"match_id": "demo"})
    await db.matches.update_one({"match_id": "demo"}, {"$set": {"current_cycle": 1, "last_seq": 37}})

    balls = []
    seq = 1
    # Innings 1: 5 overs (30 legal balls). Rohit Sharma scores 21 off 15 balls; others score 31 -> 52/2
    for i in range(15):
        over = (i // 6) + 1
        ball = (i % 6) + 1
        runs = 4 if i == 0 else (6 if i == 5 else (2 if i in (2, 7, 10) else (1 if i in (1, 3, 6, 9, 14) else 0)))
        balls.append({
            "match_id": "demo", "cycle": 1, "innings": 1, "seq": seq,
            "over": over, "ball": ball,
            "batsman": "Rohit Sharma", "non_striker": "Virat Kohli", "bowler": "Jofra Archer",
            "runs": runs, "extras": 0, "extra_type": None, "is_legal": True,
            "wicket": False, "wicket_type": None, "dismissed_batsman": None,
            "batting_team": "India Warriors", "bowling_team": "Royal Strikers",
            "timestamp": "2026-12-24T12:00:00+00:00", "commentary": "",
        })
        seq += 1

    # Remaining 15 legal balls in Innings 1: Virat Kohli scores 31 (with 2 wickets)
    for i in range(15, 30):
        over = (i // 6) + 1
        ball = (i % 6) + 1
        is_w = i in (20, 28)
        runs = 0 if is_w else (4 if i in (16, 22) else (2 if i in (17, 18, 19, 21, 23, 24, 25, 26, 27, 29) else 3))
        balls.append({
            "match_id": "demo", "cycle": 1, "innings": 1, "seq": seq,
            "over": over, "ball": ball,
            "batsman": "Virat Kohli" if i <= 20 else "Suryakumar Yadav",
            "non_striker": "Rohit Sharma", "bowler": "Mark Wood",
            "runs": runs, "extras": 0, "extra_type": None, "is_legal": True,
            "wicket": is_w, "wicket_type": "caught" if is_w else None,
            "dismissed_batsman": "Virat Kohli" if i == 20 else ("Suryakumar Yadav" if i == 28 else None),
            "batting_team": "India Warriors", "bowling_team": "Royal Strikers",
            "timestamp": "2026-12-24T12:05:00+00:00", "commentary": "",
        })
        seq += 1

    # Innings 2: 1.1 overs (7 legal balls) -> 8/1 (Jos Buttler 6 off 4, Phil Salt 2 off 3, out)
    inn2_runs = [2, 0, 4, 0, 1, 1, 0]
    for idx, r in enumerate(inn2_runs):
        over = (idx // 6) + 1
        ball = (idx % 6) + 1
        is_w = idx == 6
        batter = "Jos Buttler" if idx in (0, 2, 4, 5) else "Phil Salt"
        balls.append({
            "match_id": "demo", "cycle": 1, "innings": 2, "seq": seq,
            "over": over, "ball": ball,
            "batsman": batter, "non_striker": "Phil Salt" if batter == "Jos Buttler" else "Jos Buttler",
            "bowler": "Jasprit Bumrah",
            "runs": r, "extras": 0, "extra_type": None, "is_legal": True,
            "wicket": is_w, "wicket_type": "bowled" if is_w else None,
            "dismissed_batsman": batter if is_w else None,
            "batting_team": "Royal Strikers", "bowling_team": "India Warriors",
            "timestamp": "2026-12-24T12:10:00+00:00", "commentary": "",
        })
        seq += 1

    for b in balls:
        await db.balls.insert_one(b)

    sb = client.get("/api/matches/demo").json()
    assert sb["current_innings"] == 2
    assert f"{sb['runs']}/{sb['wickets']}" == "8/1"
    assert sb["overs"] == "1.1"

    # Ask for top scorer: answer and verified snapshot must both reflect the same state
    ask_top = client.post("/api/matches/demo/ask", json={"question": "Who is the top scorer?"}).json()
    assert "Rohit Sharma" in ask_top["answer"]
    assert "Innings 1" in ask_top["answer"]
    assert "21 runs off 15 balls" in ask_top["answer"]
    assert "Innings 2" in ask_top["answer"]
    assert "Jos Buttler" in ask_top["answer"]

    snap = ask_top["stats_used"]
    assert snap["innings"] == 2
    assert snap["score"] == "8/1"
    assert snap["overs"] == "1.1"
    assert snap["run_rate"] == calc_run_rate(8, 7)
    assert "innings_1_score" in snap
    assert f"{sb['innings_1']['runs']}/{sb['innings_1']['wickets']}" in snap["innings_1_score"]

    # Ask score, CRR, wickets -> all mutually consistent with scoreboard
    ask_score = client.post("/api/matches/demo/ask", json={"question": "What is the current score?"}).json()
    assert "8/1" in ask_score["answer"]
    assert "1.1 overs" in ask_score["answer"]
    assert ask_score["stats_used"]["score"] == "8/1"

    ask_crr = client.post("/api/matches/demo/ask", json={"question": "What is the current run rate?"}).json()
    assert str(sb["run_rate"]) in ask_crr["answer"]

    # Boundary counts: both match totals and current-innings totals must be explicitly consistent
    ask_bounds = client.post("/api/matches/demo/ask", json={"question": "How many fours and sixes?"}).json()
    ans_b = ask_bounds["answer"]
    assert f"{sb['fours']} four(s) and {sb['sixes']} six(es) total" in ans_b
    assert f"Innings 1 — India Warriors: {sb['innings_1']['fours']} four(s), {sb['innings_1']['sixes']} six(es)" in ans_b
    assert f"Innings 2 — Royal Strikers 8/1 in 1.1 ov: {sb['innings_2']['fours']} four(s), {sb['innings_2']['sixes']} six(es)" in ans_b
    assert ask_bounds["stats_used"]["fours"] == sb["fours"]
    assert ask_bounds["stats_used"]["sixes"] == sb["sixes"]
    assert ask_bounds["stats_used"]["innings_fours"] == sb["innings_2"]["fours"]
    assert ask_bounds["stats_used"]["innings_sixes"] == sb["innings_2"]["sixes"]

    # Mathematical consistency across both innings cards
    for inn_key in ("innings_1", "innings_2"):
        inn = sb[inn_key]
        bat_runs = sum(b["runs"] for b in inn["batting_card"])
        bowl_runs = sum(bw["runs"] for bw in inn["bowling_card"])
        bowl_balls = sum(bw["legal_balls"] for bw in inn["bowling_card"])
        assert bat_runs + inn["extras"] == inn["runs"]
        assert bowl_runs == inn["runs"]
        assert bowl_balls == inn["legal_balls"]
        assert inn["overs"] == format_overs(inn["legal_balls"])
        assert inn["run_rate"] == calc_run_rate(inn["runs"], inn["legal_balls"])


async def test_ask_match_cycle_isolation_and_rollover_guard(client):
    """Regression: Active cycle > 5000 seq must not truncate, and empty rollover cycle falls back safely."""
    db = get_db()
    await db.balls.insert_one({
        "match_id": "demo", "cycle": 99, "innings": 1, "seq": 6001,
        "over": 1, "ball": 1,
        "batsman": "Suryakumar Yadav", "non_striker": "Hardik Pandya", "bowler": "Mark Wood",
        "runs": 6, "extras": 0, "extra_type": None, "is_legal": True,
        "wicket": False, "wicket_type": None, "dismissed_batsman": None,
        "batting_team": "India Warriors", "bowling_team": "Royal Strikers",
        "timestamp": "2026-12-24T12:20:00+00:00", "commentary": "",
    })
    # Simulate rollover where current_cycle just bumped to 100 before ball 6002 is inserted
    await db.matches.update_one({"match_id": "demo"}, {"$set": {"current_cycle": 100, "last_seq": 6001}})

    res = client.post("/api/matches/demo/ask", json={"question": "Who is the top scorer?"})
    assert res.status_code == 200
    body = res.json()
    assert "Suryakumar Yadav" in body["answer"]
    assert body["stats_used"]["cycle"] == 99
    assert body["stats_used"]["score"] == "6/0"
    assert body["stats_used"]["overs"] == "0.1"


async def test_ask_match_chase_scenario_consistency(client):
    """Regression: target, score, wickets, legal balls, remaining balls, and runs needed match 100%."""
    db = get_db()
    await db.balls.delete_many({"match_id": "demo"})

    # Stale Cycle 1 data that MUST be ignored when Cycle 2 is active
    stale_balls = [
        {
            "match_id": "demo", "cycle": 1, "innings": 1, "seq": i,
            "over": 1, "ball": i,
            "batsman": "Rohit Sharma", "non_striker": "Virat Kohli", "bowler": "Jofra Archer",
            "runs": 6, "extras": 0, "extra_type": None, "is_legal": True,
            "wicket": False, "wicket_type": None, "dismissed_batsman": None,
            "batting_team": "India Warriors", "bowling_team": "Royal Strikers",
            "timestamp": "2026-12-25T10:00:00+00:00", "commentary": "",
        }
        for i in range(1, 7)
    ]

    # Active Cycle 2: Innings 1 completes 5.0 overs with 42/2 -> target = 43
    cycle2_balls = []
    seq = 100
    for i in range(30):
        over = (i // 6) + 1
        ball = (i % 6) + 1
        is_w = i in (10, 25)
        runs = 0 if is_w else (4 if i in (0, 6, 12) else (2 if i in (1, 2, 3, 4, 5, 7, 8, 9, 11, 13, 14, 15) else 1))
        # runs = 3*4 + 12*2 + 13*1 = 12 + 24 + 13 = 49? Let's just compute dynamically!
        cycle2_balls.append({
            "match_id": "demo", "cycle": 2, "innings": 1, "seq": seq,
            "over": over, "ball": ball,
            "batsman": "Rohit Sharma" if i < 11 else "Virat Kohli",
            "non_striker": "Suryakumar Yadav", "bowler": "Jofra Archer",
            "runs": runs, "extras": 0, "extra_type": None, "is_legal": True,
            "wicket": is_w, "wicket_type": "caught" if is_w else None,
            "dismissed_batsman": "Rohit Sharma" if i == 10 else ("Virat Kohli" if i == 25 else None),
            "batting_team": "India Warriors", "bowling_team": "Royal Strikers",
            "timestamp": "2026-12-25T11:00:00+00:00", "commentary": "",
        })
        seq += 1

    # Cycle 2, Innings 2 (chase): 7 legal balls + 1 wide = 1.1 overs, 1 wicket, 15 runs
    inn2_events = [
        (1, 1, 4, 0, None, True, False),
        (1, 2, 0, 1, "wide", False, False),  # wide does NOT count as legal ball
        (1, 2, 1, 0, None, True, False),
        (1, 3, 6, 0, None, True, False),
        (1, 4, 0, 0, None, True, True),       # wicket
        (1, 5, 2, 0, None, True, False),
        (1, 6, 0, 0, None, True, False),
        (2, 1, 1, 0, None, True, False),
    ]
    for over, ball, runs, extras, ex_type, is_legal, is_w in inn2_events:
        cycle2_balls.append({
            "match_id": "demo", "cycle": 2, "innings": 2, "seq": seq,
            "over": over, "ball": ball,
            "batsman": "Jos Buttler", "non_striker": "Phil Salt", "bowler": "Jasprit Bumrah",
            "runs": runs, "extras": extras, "extra_type": ex_type, "is_legal": is_legal,
            "wicket": is_w, "wicket_type": "bowled" if is_w else None,
            "dismissed_batsman": "Jos Buttler" if is_w else None,
            "batting_team": "Royal Strikers", "bowling_team": "India Warriors",
            "timestamp": "2026-12-25T11:10:00+00:00", "commentary": "",
        })
        seq += 1

    for b in stale_balls + cycle2_balls:
        await db.balls.insert_one(b)
    await db.matches.update_one({"match_id": "demo"}, {"$set": {"current_cycle": 2, "last_seq": seq - 1}})

    sb = client.get("/api/matches/demo").json()
    expected_inn1_runs = sum(b["runs"] + b["extras"] for b in cycle2_balls if b["innings"] == 1)
    expected_target = expected_inn1_runs + 1
    expected_inn2_runs = 15
    expected_runs_needed = expected_target - expected_inn2_runs

    assert sb["cycle"] == 2
    assert sb["current_innings"] == 2
    assert sb["target"] == expected_target
    assert sb["runs"] == expected_inn2_runs
    assert sb["wickets"] == 1
    assert sb["overs"] == "1.1"
    assert sb["innings_2"]["legal_balls"] == 7
    assert sb["balls_remaining"] == 23
    assert sb["runs_needed"] == expected_runs_needed

    # 1. Target & runs needed
    r_target = client.post("/api/matches/demo/ask", json={"question": "What is the target and runs needed to win?"}).json()
    assert str(expected_target) in r_target["answer"]
    assert "15/1" in r_target["answer"]
    assert "1.1 overs" in r_target["answer"]
    assert "7 legal ball(s)" in r_target["answer"]
    assert f"{expected_runs_needed} run(s)" in r_target["answer"]
    assert "23 ball(s)" in r_target["answer"]

    snap = r_target["stats_used"]
    assert snap["cycle"] == 2
    assert snap["innings"] == 2
    assert snap["score"] == "15/1"
    assert snap["overs"] == "1.1"
    assert snap["legal_balls"] == 7
    assert snap["balls_remaining"] == 23
    assert snap["target"] == expected_target
    assert snap["runs_needed"] == expected_runs_needed
    assert snap["legal_balls"] + snap["balls_remaining"] == snap["max_overs"] * 6
    assert expected_inn2_runs + snap["runs_needed"] == snap["target"]

    # 2. Balls remaining
    r_balls_left = client.post("/api/matches/demo/ask", json={"question": "How many balls remaining?"}).json()
    assert "23 ball(s)" in r_balls_left["answer"]
    assert f"{expected_runs_needed} run(s)" in r_balls_left["answer"]

    # 3. Legal balls bowled
    r_legal = client.post("/api/matches/demo/ask", json={"question": "How many legal balls have been bowled?"}).json()
    assert "7 legal ball(s)" in r_legal["answer"]
    assert "23 ball(s) remaining" in r_legal["answer"]
