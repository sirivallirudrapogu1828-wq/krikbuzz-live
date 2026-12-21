# Krikbuzz Live — Architecture & Design

This document details the production architecture of **Krikbuzz Live** (India AI Open Round 2), including data modeling, real-time WebSocket replay guarantees, grounded AI pipelines, and horizontal scaling to **100,000+ concurrent fans**.

## 1. High-Level System Architecture

```mermaid
flowchart LR
  subgraph Client["Frontend (Vercel — React + Vite + Tailwind)"]
    UI["12 Pages (Scoreboard, Chat, Predictions, Ask AI, Admin)"]
    WSClient["MatchContext WebSocket Client\n(auto-reconnect + last_seq)"]
    PWA["Service Worker + Offline Scorecard Cache"]
  end

  subgraph Backend["Backend (Render — Python FastAPI)"]
    API["REST Routers\n(Auth, Matches, Predictions, Chat, Ask, Admin)"]
    WS["Native WebSocket Hub (/ws)\natomic replay + live fan-out"]
    Sim["Background Ball Simulator\n(MongoDB lease lock)"]
    AI["Gemini AI Service\n(async commentary, grounded Q&A, moderation)"]
    RL["Sliding-Window Rate Limiter\n(5 msgs / 10s)"]
  end

  subgraph Data["Persistence & Scaling"]
    Mongo[("MongoDB Atlas\nusers, matches, balls, predictions, chat_messages, simulator_locks")]
    Redis[("Redis Pub/Sub\n(optional multi-instance fan-out)")]
  end

  Gemini["Google Gemini API"]

  UI -->|HTTPS + JWT Bearer| API
  WSClient <-->|WSS /ws?matchId=demo&since=seq| WS
  API --> Mongo
  API --> RL --> AI
  AI --> Gemini
  Sim -->|persist ball| Mongo
  Sim -->|immediate broadcast| WS
  Sim -->|non-blocking task| AI
  WS <-->|REDIS_URL configured| Redis
```

## 2. Database Schema & Indexes

All persistent state lives in MongoDB with strict unique indexes:

| Collection | Key Fields | Indexes |
| --- | --- | --- |
| `users` | `id`, `name`, `email`, `password_hash` (Argon2), `role` (`fan` \| `admin`), `created_at` | `uniq_user_email` (unique on normalized lowercase `email`) |
| `matches` | `match_id`, `title`, `team_a`, `team_b`, `players_a/b`, `bowlers_a/b`, `max_overs`, `current_cycle`, `status`, `last_seq` | `uniq_match_id` (unique on `match_id`) |
| `balls` | `match_id`, `cycle`, `innings`, `seq`, `over`, `ball`, `batsman`, `non_striker`, `bowler`, `runs`, `extras`, `extra_type`, `is_legal`, `wicket`, `wicket_type`, `timestamp`, `commentary` | `uniq_match_ball_seq` (unique on `match_id, seq`), `idx_match_cycle_innings_over` |
| `predictions` | `id`, `user_id`, `username`, `match_id`, `cycle`, `innings`, `over`, `bucket` (`0-5`/`6-10`/`11+`), `status`, `actual_runs`, `actual_bucket`, `points`, `is_exact`, `created_at` | `uniq_user_match_over_prediction` (unique on `user_id, match_id, cycle, innings, over`), `idx_match_prediction_status` |
| `chat_messages` | `id`, `match_id`, `user_id`, `username`, `role`, `text`, `moderation_provider`, `created_at` | `idx_chat_match_time` (`match_id, created_at DESC`) |
| `simulator_locks` | `match_id`, `owner`, `expires_at`, `updated_at` | `uniq_simulator_lock` (unique on `match_id`) |

### Authoritative Scoreboard Calculation
The scoreboard is **never** stored as mutable running totals that can drift. Instead, `compute_scoreboard(match, balls)` deterministically aggregates all deliveries in the active `cycle`:
- Only deliveries with `is_legal = true` increment `legal_balls`, overs (`legal_balls // 6 . legal_balls % 6`), and bowler overs.
- Wides (`extra_type="wide"`) and no-balls (`extra_type="no_ball"`) add `extras` to team/bowler totals without advancing the over count.
- `run_rate = (total_runs * 6) / legal_balls`.
- Transitions automatically from Innings 1 → Innings 2 (with `target = inn1.runs + 1`), and loops to a new `cycle` when the match finishes while preserving strictly increasing `seq` for `match_id="demo"`.

## 3. Authentication & Role-Based Access Control (M1)

1. `POST /api/auth/signup` hashes password using **Argon2id** (`argon2-cffi`), normalizes email, rejects duplicates (`409`), and **hardcodes `role = "fan"`** regardless of any client-supplied field.
2. Admin accounts are seeded exclusively from `ADMIN_EMAIL` / `ADMIN_PASSWORD` environment variables during backend startup (`seed_admin_and_demo`).
3. Both signup and login issue signed **HS256 JWT** tokens containing `sub`, `email`, `role`, `name`, `iat`, `exp`.
4. Protected endpoints resolve the current user from MongoDB via Bearer token (`401` on missing/expired/invalid token). Admin endpoints (`POST /api/matches/:id/simulate`, `/api/admin/*`) enforce `role == "admin"` (`403` otherwise).

## 4. Real-Time WebSocket & Gap-Free Reconnect Replay (M3)

Endpoint: `/ws?matchId=<id>&since=<seq>`

```mermaid
sequenceDiagram
  participant C as Client
  participant WS as WebSocketManager
  participant DB as MongoDB

  C->>WS: Connect /ws?matchId=demo&since=10
  WS->>C: accept()
  Note over WS: Register conn in mode=replaying with pending[] buffer
  WS->>DB: find(match_id=demo, seq > 10).sort(seq ASC)
  DB-->>WS: Balls 11, 12, 13
  Note over WS: Meanwhile live ball 14 arrives -> queued in pending[]
  WS->>C: send seq=11, 12, 13 (last_seq=13)
  WS->>WS: Drain pending[] (skip seq <= 13)
  WS->>C: send seq=14 (last_seq=14)
  WS->>WS: Flip conn.replaying = false (Live mode)
```

- Guarantees **zero lost deliveries** and **zero duplicates** during the replay-to-live handover.
- Sub-second fan-out using concurrent `asyncio.gather` across all room sockets with per-socket send timeouts and dead-client pruning.
- Also delivers async `commentary` patches, `chat` messages, `leaderboard` updates, and `match_status` notifications.

## 5. Ball Simulator & Duplicate-Loop Protection

- Runs inside FastAPI lifespan (`SIMULATOR_ENABLED=true`, default interval `2.5s` to guarantee ≥ 1 delivery every 3 seconds).
- Protected by two locks:
  1. In-process `asyncio.Lock` + single background task guard.
  2. Distributed MongoDB lease document (`simulator_locks`) with a 15-second TTL renewed on every tick. If multiple workers or restarts overlap, only the lease owner emits deliveries.
- Admin controls via `POST /api/matches/:id/simulate` support `step`, `start`, `pause`, and `reset`.

## 6. Predictions & Leaderboard Scoring (M4)

- Buckets: `0-5`, `6-10`, `11+`.
- **Locking**: Predictions are rejected (`400`) once the target over starts (or the innings has already passed / match finished).
- **Uniqueness**: Compound unique index prevents duplicate predictions (`409`).
- **Scoring** runs automatically when the 6th legal delivery of an over is persisted:
  - Exact bucket match: **10 points**
  - Adjacent bucket (`0-5` ↔ `6-10` ↔ `11+`): **3 points**
  - Otherwise: **0 points**
- **Leaderboard** (`GET /api/matches/:id/leaderboard`) sorts deterministically by `(total_points DESC, correct_predictions DESC, total_predictions ASC, username ASC)` and assigns consistent competition ranks (`1, 1, 3`) for ties.

## 7. Fan Chat & AI Moderation Pipeline (M5)

1. Verify JWT authentication (`401`).
2. Enforce per-user sliding-window rate limit: **5 messages per 10 seconds** (`429` with `Retry-After` header).
3. Run fast baseline safety filter + **Google Gemini** JSON moderation classifier. Abusive, hateful, threatening, or inappropriate messages return **`422`**, are **never persisted**, and are **never broadcast**.
4. Valid messages are saved in `chat_messages` and broadcast instantaneously over WebSocket.

## 8. Grounded AI Pipelines (M6)

### A. Asynchronous Ball Commentary
- Scheduled via `asyncio.create_task` **after** the delivery is written to MongoDB and broadcast over WebSocket — the live scoreboard is never blocked by AI latency.
- Prompt passes **only the single delivery JSON** (no career stats, no external facts).
- Updates `balls.commentary` in MongoDB and pushes a `{"type": "commentary", "seq": ..., "commentary": "..."}` patch over WebSocket.
- Includes retry logic and a strictly factual template fallback if Gemini is unreachable or unconfigured.

### B. Ask the Match (RAG / Grounded Q&A)
1. **Out-of-scope guard**: Immediately rejects external topics (weather, birthdays, career stats, future predictions) with `"I don't have enough match data to answer that question."`.
2. **Retrieve first**: Computes the live snapshot directly from MongoDB (`compute_scoreboard`).
3. **Generate**: Sends ONLY the JSON facts snapshot to Gemini with temperature `0.0`.
4. **Post-validation guardrail**: Extracts every numeric token from Gemini's response and verifies it exists inside the retrieved MongoDB snapshot. If any ungrounded/hallucinated number appears, falls back cleanly to the verified deterministic DB answer.

## 9. Deployment Architecture

- **Frontend (Vercel)**: Static SPA built with Vite (`frontend/vercel.json` handles SPA rewrites). Uses `VITE_API_URL` and automatically upgrades WebSocket protocol to `wss://` on HTTPS origins.
- **Backend (Render)**: Independent Python FastAPI web service defined in `render.yaml` with health check `/api/health`.
- **Database (MongoDB Atlas)**: Managed replica set with TLS connection string in `MONGODB_URI`.

## 10. Scaling to 100,000 Concurrent Fans

Currently, a single FastAPI worker handles several thousand concurrent WebSockets comfortably in-memory. To scale reliably to **100,000 concurrent fans**:

1. **Multi-Instance WebSocket Fan-Out (Redis Pub/Sub — already implemented behind `REDIS_URL`)**:
   - Run 10–20 horizontally scaled API/WS nodes behind an L7 load balancer (sticky optional, stateless JWT).
   - Ball simulator emits once (via MongoDB lease lock or dedicated worker service) and publishes each delivery to Redis channel `krikbuzz:match:demo`. Every WS node forwards to its local sockets.
2. **Dedicated Simulator Worker**: Extract `BallSimulator` into a standalone singleton worker process so API autoscaling never contends for leases.
3. **Read Caching & CDN**: Cache `GET /api/matches/:id` scoreboard snapshots in Redis for 500ms–1s (or invalidate on each ball) and serve `GET /api/matches/:id/balls?since=<seq>` from read replicas.
4. **Distributed Rate Limiter**: Replace in-memory `SlidingWindowRateLimiter` with a Redis Lua sliding-window counter so rate limits remain accurate across all replicas.
5. **Backpressure & Fan-Out Tiering**: Use slow-consumer eviction queues per WebSocket and optional regional edge WebSocket gateways / SSE fallback for massive burst events (e.g., wickets / final over).
6. **Async Commentary Queue**: Offload Gemini commentary generation to Celery / Redis Streams / SQS workers with dead-letter retry queues and token-bucket quota smoothing.
7. **MongoDB Partitioning**: Index and shard `balls` by `{match_id, seq}` and archive older demo cycles via TTL or cold storage.
