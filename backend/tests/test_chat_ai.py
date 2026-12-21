from tests.conftest import signup_fan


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
