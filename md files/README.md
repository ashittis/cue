# Cue

AI-powered short-form video creation. Two pipelines: generate from idea (A) or upload footage (B).

## Requirements

- Node.js 20+
- Python 3.11+
- PostgreSQL running locally

## Setup

### 1. Database

Create the database:
```
createdb cue
```

### 2. Backend

```bash
cd backend
cp .env.example .env          # edit DATABASE_URL if your postgres credentials differ
python -m venv venv
venv\Scripts\activate         # Windows
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

Backend runs at http://localhost:8000
Health check: http://localhost:8000/health

### 3. Frontend

```bash
cd frontend
cp .env.local.example .env.local    # already set to localhost:8000
npm install
npm run dev
```

Frontend runs at http://localhost:3000

## Running both

Open two terminals:

**Terminal 1 — Backend**
```bash
cd backend && venv\Scripts\activate && uvicorn main:app --reload --port 8000
```

**Terminal 2 — Frontend**
```bash
cd frontend && npm run dev
```

Open http://localhost:3000 → redirects to dashboard. The "API connected" badge in the top-right confirms the backend is reachable.
