# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Running the project

**Backend** (terminal 1):
```bash
cd backend
venv\Scripts\activate          # Windows; use source venv/bin/activate on Mac/Linux
uvicorn main:app --reload --port 8001
```
Health check: `http://localhost:8001/health` — look for `"db": "ok"`.
API explorer: `http://localhost:8001/docs`

**Frontend** (terminal 2):
```bash
cd frontend
npm run dev
```
Opens at `http://localhost:3001` (redirects to `/dashboard`). The `dev` script pins
port 3001 (`next dev -p 3001`); the frontend reaches the backend via
`NEXT_PUBLIC_API_URL` (set to `http://localhost:8001` in `frontend/.env.local`).
Backend CORS allows the frontend origin via `FRONTEND_URL` in `backend/.env`
(`http://localhost:3001`).

**First-time setup:**
```bash
# Backend
cd backend && python -m venv venv && venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env   # fill in API keys

# Database (PostgreSQL must be running)
createdb cue
# Tables are auto-created on first backend start via init_db()

# Frontend
cd frontend && npm install
cp .env.local.example .env.local
```

**Vertex AI credentials (one-time per machine):**
```bash
# Install gcloud CLI from cloud.google.com/sdk/docs/install, then:
gcloud auth application-default login
# Sign in with iamakashsubramanian@gmail.com — no service account key needed
```

**Lint / type-check:**
```bash
cd frontend && npm run lint
cd frontend && npx tsc --noEmit
```

No test suite exists yet.

## Architecture

### Two pipelines
- **Pipeline A** — text-to-video: script → TTS (ElevenLabs) → image b-roll → FFmpeg assembly
- **Pipeline B** — upload-to-reel: raw video upload → transcription (AssemblyAI) → engagement analysis → beat detection → b-roll insertion → render

### Backend layout (`backend/`)
- `main.py` — FastAPI app; mounts 15 routers, runs `init_db()` on startup
- `api/` — one file per route group; thin handlers that call into `services/`
- `services/` — all business logic and AI integrations
- `models/project.py` — all ORM models (Project → ProjectVideo → ProjectBible → BibleCharacter/Location/Prop)
- `utils/config.py` — Pydantic `Settings`; single source of truth for env vars
- `db/database.py` — async SQLAlchemy engine + session factory

Schema is auto-created by SQLAlchemy `create_all()` on startup — no migration files (Alembic is installed but not configured).

### Frontend layout (`frontend/`)
- App Router (`app/`); all routes are client components
- `lib/api.ts` — single fetch-based API client used everywhere
- `store/` — three Zustand stores: `project`, `processing`, `timeline`
- `hooks/` — `useUpload`, `useTimeline`, `useProcessingSocket` (WebSocket for real-time progress)
- `components/studio/` — the main editing UI

> **Next.js version note** (from `frontend/AGENTS.md`): This project runs a Next.js version with breaking API changes. Read `node_modules/next/dist/docs/` before touching framework-level code.

### Project Bible (consistency layer)
Every project has a Bible (characters + locations + props + style preset). B-roll generation injects Face Authority blocks (character reference photos) and Location Authority blocks into prompts, then GPT-4o Vision QC checks the result against the Bible. See `services/broll_prompt_composer.py` and `services/vision_qc.py`.

### Video status lifecycle
`draft → uploaded → transcribing → transcribed → analysing → analysed → rendering → ready`

Real-time progress is pushed over WebSocket at `/ws/{video_id}`.

### Key env vars
| Var | Used by |
|-----|---------|
| `GOOGLE_CLOUD_PROJECT` | Vertex AI Imagen 3 (primary b-roll image gen) |
| `GOOGLE_CLOUD_LOCATION` | Vertex AI region (default: `global`) |
| `GOOGLE_GENAI_USE_VERTEXAI` | Routes `google-genai` SDK to Vertex (set to `true`) |
| `OPENAI_API_KEY` | GPT-4o (analysis, QC, prompts) + fallback image gen |
| `ELEVENLABS_API_KEY` | TTS voiceover + voice list |
| `ASSEMBLYAI_API_KEY` | Transcription |
| `DATABASE_URL` | PostgreSQL via asyncpg |

### B-roll generation priority
1. Vertex AI Imagen 3 (`GOOGLE_CLOUD_PROJECT` set + ADC credentials) — primary
2. OpenAI gpt-image-1 (`OPENAI_API_KEY`) — automatic fallback
3. Stub placeholder — if neither is available

`services/broll_generator.py` handles this dispatch. Credentials flow via ADC (no key in `.env`).
