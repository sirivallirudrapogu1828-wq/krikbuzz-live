from app.services.predictions import score_prediction
from tests.conftest import login_user, signup_fan


def test_prediction_scoring_rules():
    assert score_prediction("0-5", 3) == (10, "0-5")
    assert score_prediction("6-10", 5) == (3, "0-5")
    assert score_prediction("6-10", 11) == (3, "11+")
    assert score_prediction("0-5", 14) == (0, "11+")
    assert score_prediction("11+", 2) == (0, "0-5")
    assert score_prediction("11+", 11) == (10, "11+")


def test_prediction_locking_duplicates_and_leaderboard(client):
    f1 = signup_fan(client, "p1@example.com", "pass123", "Alpha").json()
    f2 = signup_fan(client, "p2@example.com", "pass123", "Beta").json()
    admin = login_user(client).json()

    h1 = {"Authorization": f"Bearer {f1['token']}"}
    h2 = {"Authorization": f"Bearer {f2['token']}"}
    ha = {"Authorization": f"Bearer {admin['token']}"}

    # Over 1 has already started (4 seeded balls) -> MUST be locked
    locked = client.post("/api/matches/demo/predictions", json={"innings": 1, "over": 1, "bucket": "6-10"}, headers=h1)
    assert locked.status_code == 400

    # Invalid bucket rejected
    bad_bucket = client.post("/api/matches/demo/predictions", json={"innings": 1, "over": 2, "bucket": "99+"}, headers=h1)
    assert bad_bucket.status_code == 422

    # Valid predictions for Over 2
    p1 = client.post("/api/matches/demo/predictions", json={"innings": 1, "over": 2, "bucket": "6-10"}, headers=h1)
    assert p1.status_code == 201

    # Duplicate prediction prevented
    dup = client.post("/api/matches/demo/predictions", json={"innings": 1, "over": 2, "bucket": "11+"}, headers=h1)
    assert dup.status_code == 409

    p2 = client.post("/api/matches/demo/predictions", json={"innings": 1, "over": 2, "bucket": "6-10"}, headers=h2)
    assert p2.status_code == 201

    # Emit enough balls to finish Over 1 and Over 2
    client.post("/api/matches/demo/simulate", json={"action": "step", "count": 12}, headers=ha)

    # Check leaderboard returns both users ranked consistently (tied on same bucket)
    lb = client.get("/api/matches/demo/leaderboard", headers=h1)
    assert lb.status_code == 200
    rows = lb.json()["leaderboard"]
    assert len(rows) == 2
    assert rows[0]["total_points"] == rows[1]["total_points"]
    assert rows[0]["rank"] == 1
    assert rows[1]["rank"] == 1
    assert lb.json()["current_user"]["username"] == "Alpha"
