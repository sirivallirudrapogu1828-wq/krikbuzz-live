# Krikbuzz Live — India AI Open Round 2

A production-quality, real-time AI cricket live-score platform featuring sub-second WebSocket updates, gap-free reconnect replay, next-over predictions & leaderboard, rate-limited & AI-moderated fan chat, async Gemini ball commentary, strictly grounded Ask the Match Q&A, and a role-enforced Admin Console.

## Tech Stack

- **Frontend:** React 18, Vite, JavaScript, Tailwind CSS, React Router, Axios, Lucide Icons (deployable to **Vercel**)
- **Backend:** Python FastAPI, Native WebSockets, Argon2 (`argon2-cffi`), JWT (`PyJWT`), optional Redis Pub/Sub (deployable to **Render**)
- **Database:** MongoDB (`pymongo.AsyncMongoClient` for **MongoDB Atlas**; isolated `mongomock` adapter for pytest & offline dev fallback)
- **AI:** Google Gemini REST API (`gemini-3.8-flash`) with factual fallbacks & numeric grounding guardrails

## Project Structure

```text
krikbuzz-live/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app, CORS, lifespan, /ws endpoint
│   │   ├── config.py            # Environment settings
│   │   ├── database.py          # Async MongoDB client + unique indexes
│   │   ├── security.py          # Argon2 hashing, JWT auth, RBAC guards
│   │   ├── schemas.py           # Pydantic validation schemas
│   │   ├── seed.py              # Admin seed + demo match ('demo')
│   │   ├── services/
│   │   │   ├── cricket.py       # Accurate cricket score/over/RR engine
│   │   │   ├── simulator.py     # Auto ball simulator + Mongo lease lock
│   │   │   ├── ws_manager.py    # WebSocket hub + atomic missed-ball replay
│   │   │   ├── predictions.py   # Over prediction scoring (10/3/0) + leaderboard
│   │   │   ├── moderation.py    # Rate limiter (5/10s) + Gemini moderation
│   │   │   └── ai_service.py    # Async commentary, grounded Q&A, highlights
│   │   └── routers/             # health, auth, matches, predictions, chat, ask, admin
│   ├── tests/                   # 11 unit & integration tests (pytest)
│   ├── requirements.txt
│   ├── pytest.ini
│   └── .env.example
├── frontend/
│   ├── public/                  # PWA manifest, service worker, SVG icon
│   ├── src/
│   │   ├── components/          # Layout, Scoreboard, BallChip, ProtectedRoute, StateViews
│   │   ├── context/             # AuthContext, MatchContext (WebSocket + replay)
│   │   ├── pages/               # 12 complete responsive pages
│   │   ├── services/api.js      # Axios client + protocol-aware WS URL builder
│   │   └── App.jsx
│   ├── package.json
│   ├── vercel.json
│   └── .env.example
├── ARCHITECTURE.md
├── render.yaml
├── .env.example
└── README.md
```

## Quick Start (Local Development)

### 1. Backend Setup

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\activate      # On macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env        # On macOS/Linux: cp .env.example .env
```

Edit `backend/.env` to set `MONGODB_URI`, `JWT_SECRET`, `GEMINI_API_KEY`, `ADMIN_EMAIL`, and `ADMIN_PASSWORD`.
*(For quick local testing without MongoDB installed, set `ALLOW_MEMORY_FALLBACK=true` and `MONGODB_URI=memory`.)*

Start the backend (auto-seeds admin + live `demo` match and starts the ball simulator):

```powershell
uvicorn app.main:app --reload --port 8000
```

- API Docs: `http://localhost:8000/docs`
- Health Check: `http://localhost:8000/api/health`
- WebSocket: `ws://localhost:8000/ws?matchId=demo&since=0`

### 2. Frontend Setup

```powershell
cd frontend
npm install                   # On Windows PowerShell with blocked .ps1: npm.cmd install
npm run dev                   # Or: npm.cmd run dev
```

Open `http://localhost:5173`. Vite proxies `/api` and `/ws` automatically to `http://localhost:8000`.

### 3. Running Backend Tests

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```

### 4. Production Build (Frontend)

```powershell
cd frontend
npm run build
```

> **Note (Windows Smart App Control):** `frontend/package.json` includes an npm override routing `rollup` to `@rollup/wasm-node` so Vite builds cleanly even when native `.node` binaries are restricted by Windows Application Control policies, as well as on Vercel Linux.

## Required API Endpoints

| Method & Path | Auth | Description |
| --- | --- | --- |
| `GET /api/health` | Public | Returns `{"status": "ok"}` |
| `POST /api/auth/signup` | Public | Creates `fan` account (ignores client role) |
| `POST /api/auth/login` | Public | Returns `{token, user}` |
| `GET /api/auth/me` | Bearer JWT | Validates session & returns user |
| `GET /api/matches` | Public | Lists matches with computed scoreboards |
| `GET /api/matches/:id` | Public | Full live scoreboard computed from stored balls |
| `GET /api/matches/:id/balls?since=<seq>` | Public | Missed/historical balls `{balls: [...]}` |
| `GET /api/matches/:id/summary` | Public | Grounded 3-highlight match pulse |
| `WS /ws?matchId=<id>&since=<seq>` | Public | Live ball/chat/commentary/leaderboard + replay |
| `POST /api/matches/:id/predictions` | Bearer JWT | Submit next-over bucket (`0-5`, `6-10`, `11+`) |
| `GET /api/matches/:id/predictions` | Bearer JWT | Current user's predictions & scores |
| `GET /api/matches/:id/leaderboard` | Optional JWT | Ranked standings with tie handling |
| `POST /api/matches/:id/chat` | Bearer JWT | Rate-limited (429) & AI-moderated (422) fan chat |
| `GET /api/matches/:id/chat` | Public | Recent persisted fan chat history |
| `POST /api/matches/:id/ask` | Public | Grounded AI cricket Q&A |
| `POST /api/matches/:id/simulate` | **Admin only** | `step`, `start`, `pause`, or `reset` demo simulator |
| `GET /api/admin/*` | **Admin only** | `overview`, `users`, `chat`, `predictions`, `health` |

## Deployment

### Database — MongoDB Atlas
1. Create a free M0 cluster on MongoDB Atlas.
2. Create a database user and allow network access (`0.0.0.0/0` for Render dynamic IPs or Render egress IPs).
3. Copy the `mongodb+srv://...` connection string into `MONGODB_URI`.

### Backend — Render
1. Push this repo to GitHub.
2. On Render, click **New → Blueprint** and select `render.yaml` (or create a Web Service with Root Directory `backend`, Build `pip install -r requirements.txt`, Start `uvicorn app.main:app --host 0.0.0.0 --port $PORT`).
3. Set `MONGODB_URI`, `GEMINI_API_KEY`, `FRONTEND_URL` (your Vercel URL), `ADMIN_EMAIL`, and `ADMIN_PASSWORD`.
4. Verify `https://<your-api>.onrender.com/api/health` returns `{"status": "ok"}`.

### Frontend — Vercel
1. Import the repo into Vercel with **Root Directory** set to `frontend`.
2. Framework preset: **Vite**, Build command: `npm run build`, Output directory: `dist`.
3. Add environment variable `VITE_API_URL=https://<your-api>.onrender.com`.
4. Deploy. `frontend/vercel.json` handles SPA client-side routes and `api.js` auto-derives `wss://` for production WebSockets.

## Good-to-Have Features Included
- Optional **Redis Pub/Sub** WebSocket fan-out when `REDIS_URL` is configured.
- **Match Pulse**: 3 verified highlights summary (`GET /api/matches/:id/summary`).
- **PWA Support**: Web App Manifest + Service Worker offline scorecard snapshot caching.
- **Wicket Push Notifications**: Toggleable browser notifications when a wicket falls.
