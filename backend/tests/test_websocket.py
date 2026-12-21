from tests.conftest import login_user


def test_websocket_replay_and_live_broadcast(client):
    admin = login_user(client).json()
    headers = {"Authorization": f"Bearer {admin['token']}"}

    # Client reconnects with since=2 -> should replay seq 3 and seq 4 in order immediately
    with client.websocket_connect("/ws?matchId=demo&since=2") as ws1, \
         client.websocket_connect("/ws?matchId=demo&since=4") as ws2:

        replayed = [ws1.receive_json(), ws1.receive_json()]
        assert [m["seq"] for m in replayed] == [3, 4]
        assert all(m["type"] == "ball" for m in replayed)

        # Now trigger a live delivery -> both clients must receive seq 5 without dup/miss
        resp = client.post("/api/matches/demo/simulate", json={"action": "step", "count": 1}, headers=headers)
        assert resp.status_code == 200
        emitted_seq = resp.json()["ball"]["seq"]
        assert emitted_seq == 5

        live1 = ws1.receive_json()
        live2 = ws2.receive_json()
        assert live1["type"] == "ball" and live1["seq"] == 5
        assert live2["type"] == "ball" and live2["seq"] == 5
