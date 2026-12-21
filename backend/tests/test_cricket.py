from app.services.cricket import (
    calc_run_rate,
    compute_over_runs,
    compute_scoreboard,
    format_overs,
    get_next_delivery_position,
)


def _ball(seq, innings, over, ball, batsman, bowler, runs=0, extras=0, extra_type=None, is_legal=True, wicket=False):
    return {
        "match_id": "demo",
        "cycle": 1,
        "innings": innings,
        "seq": seq,
        "over": over,
        "ball": ball,
        "batsman": batsman,
        "non_striker": "Virat Kohli",
        "bowler": bowler,
        "runs": runs,
        "extras": extras,
        "extra_type": extra_type,
        "is_legal": is_legal,
        "wicket": wicket,
        "wicket_type": "caught" if wicket else None,
        "dismissed_batsman": batsman if wicket else None,
        "batting_team": "Team A" if innings == 1 else "Team B",
        "bowling_team": "Team B" if innings == 1 else "Team A",
        "timestamp": "2026-12-21T12:00:00+00:00",
        "commentary": "",
    }


def _match(max_overs=2):
    return {
        "match_id": "demo",
        "title": "Test Match",
        "team_a": "Team A",
        "team_b": "Team B",
        "max_overs": max_overs,
        "current_cycle": 1,
        "status": "live",
        "players_a": ["Rohit Sharma", "Virat Kohli", "Hardik Pandya"],
        "players_b": ["Jos Buttler", "Phil Salt", "Sam Curran"],
    }


def test_format_overs_and_run_rate():
    assert format_overs(0) == "0.0"
    assert format_overs(3) == "0.3"
    assert format_overs(6) == "1.0"
    assert format_overs(11) == "1.5"
    assert calc_run_rate(0, 0) == 0.0
    assert calc_run_rate(12, 6) == 12.0
    assert calc_run_rate(10, 4) == 15.0


def test_wides_and_no_balls_do_not_count_as_legal():
    balls = [
        _ball(1, 1, 1, 1, "Rohit Sharma", "Archer", runs=4),
        _ball(2, 1, 1, 2, "Rohit Sharma", "Archer", runs=0, extras=1, extra_type="wide", is_legal=False),
        _ball(3, 1, 1, 2, "Rohit Sharma", "Archer", runs=2, extras=1, extra_type="no_ball", is_legal=False),
        _ball(4, 1, 1, 2, "Rohit Sharma", "Archer", runs=0, wicket=True),
    ]
    sb = compute_scoreboard(_match(max_overs=5), balls)
    # Legal balls = 2 (ball 1 and ball 4), total runs = 4 + 1 + 3 + 0 = 8, wickets = 1
    assert sb["runs"] == 8
    assert sb["wickets"] == 1
    assert sb["overs"] == "0.2"
    assert sb["extras"] == 2
    assert sb["run_rate"] == 24.0
    assert get_next_delivery_position(balls) == (1, 3, 2)


def test_innings_transition_and_target_chase():
    # Complete 1-over innings 1 with 10 runs, then innings 2 starts chasing 11
    inn1 = [
        _ball(i, 1, 1, i, "Rohit Sharma", "Archer", runs=2 if i <= 5 else 0)
        for i in range(1, 7)
    ]
    sb1 = compute_scoreboard(_match(max_overs=1), inn1)
    assert sb1["current_innings"] == 2
    assert sb1["target"] == 11
    assert sb1["batting_team"] == "Team B"

    # Innings 2 chases 11 in 2 sixes
    inn2 = [
        _ball(7, 2, 1, 1, "Jos Buttler", "Bumrah", runs=6),
        _ball(8, 2, 1, 2, "Jos Buttler", "Bumrah", runs=6),
    ]
    sb2 = compute_scoreboard(_match(max_overs=1), inn1 + inn2)
    assert sb2["status"] == "completed"
    assert "Team B won by 10 wickets" in sb2["result"]

    total, done = compute_over_runs(inn1, cycle=1, innings=1, over=1)
    assert total == 10
    assert done is True
