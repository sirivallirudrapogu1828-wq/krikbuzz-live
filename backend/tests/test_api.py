from tests.conftest import login_user, signup_fan


def test_health_endpoint(client):
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_signup_login_and_role_enforcement(client):
    # Attempt to spoof admin role during signup -> server MUST force "fan"
    resp = signup_fan(client, email="fan1@example.com", password="password123", name="Fan One", role="admin")
    assert resp.status_code == 201
    data = resp.json()
    assert "token" in data
    assert data["user"]["role"] == "fan"
    assert data["user"]["email"] == "fan1@example.com"
    fan_token = data["token"]

    # Duplicate email prevented
    dup = signup_fan(client, email="FAN1@example.com", password="password123", name="Dup Fan")
    assert dup.status_code == 409

    # Login with wrong password fails
    bad = login_user(client, email="fan1@example.com", password="wrong")
    assert bad.status_code == 401

    # Login with correct password succeeds
    ok = login_user(client, email="fan1@example.com", password="password123")
    assert ok.status_code == 200
    assert ok.json()["user"]["role"] == "fan"

    # Invalid JWT rejected
    me_bad = client.get("/api/auth/me", headers={"Authorization": "Bearer not-a-jwt"})
    assert me_bad.status_code == 401

    # Fan cannot call admin-only simulate or admin overview
    sim_fan = client.post("/api/matches/demo/simulate", headers={"Authorization": f"Bearer {fan_token}"})
    assert sim_fan.status_code == 403

    adm_fan = client.get("/api/admin/overview", headers={"Authorization": f"Bearer {fan_token}"})
    assert adm_fan.status_code == 403

    # Unauthenticated cannot simulate
    assert client.post("/api/matches/demo/simulate").status_code == 401


def test_admin_simulate_and_balls_sequence(client):
    admin_login = login_user(client)
    assert admin_login.status_code == 200
    admin_data = admin_login.json()
    assert admin_data["user"]["role"] == "admin"
    headers = {"Authorization": f"Bearer {admin_data['token']}"}

    before = client.get("/api/matches/demo/balls?since=0")
    assert before.status_code == 200
    initial_balls = before.json()["balls"]
    assert len(initial_balls) == 4
    last_seq = initial_balls[-1]["seq"]

    sim = client.post("/api/matches/demo/simulate", json={"action": "step", "count": 3}, headers=headers)
    assert sim.status_code == 200
    assert sim.json()["emitted_count"] == 3

    after = client.get(f"/api/matches/demo/balls?since={last_seq}")
    assert after.status_code == 200
    new_balls = after.json()["balls"]
    assert [b["seq"] for b in new_balls] == [last_seq + 1, last_seq + 2, last_seq + 3]

    # Admin overview accessible
    ov = client.get("/api/admin/overview", headers=headers)
    assert ov.status_code == 200
    assert ov.json()["stats"]["total_balls"] == 7
