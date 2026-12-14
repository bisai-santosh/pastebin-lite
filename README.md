# Pastebin Lite

A lightweight, full-stack ephemeral text and code-sharing app. Share snippets, logs, or notes behind a clean URL with optional expiration (TTL) and view limits.

**Live demo:** https://pastebin-lite-seven-beige.vercel.app

![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-TypeScript-61DAFB?logo=react&logoColor=black)
![Vite](https://img.shields.io/badge/Vite-646CFF?logo=vite&logoColor=white)
![Postgres](https://img.shields.io/badge/Neon-PostgreSQL-4169E1?logo=postgresql&logoColor=white)

## Table of Contents

- [Features](#features)
- [Tech Stack](#tech-stack)
- [API Reference](#api-reference)
- [Data Model](#data-model)
- [Repository Structure](#repository-structure)
- [Getting Started](#getting-started)
- [Testing](#testing)

## Features

- **Self-destructing links:** optional `ttl_seconds` and `max_views`. Once either limit is reached, API and HTML requests return HTTP `404`.
- **Atomic view counting:** concurrency-safe updates guarantee view limits are never exceeded under parallel requests.
- **Safe dual rendering:** structured JSON via the API, and server-escaped plain text (`<pre>`) for HTML, which prevents XSS and returns a true `404` for unavailable pastes.
- **No caching:** responses are served with `Cache-Control: no-store`.
- **Responsive UI:** light/dark theme, drag-and-drop file loading, clipboard paste shortcut, and a link preview that doesn't consume a view.

## Tech Stack

| Layer | Technology |
|-------|------------|
| Backend | FastAPI, Pydantic, `psycopg` v3 (pooled connections) |
| Frontend | React, TypeScript, Vite |
| Database | Neon Serverless PostgreSQL |
| Hosting | Vercel (Python serverless + static frontend) |
| Testing | pytest, httpx |

## API Reference

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/healthz` | Health check, returns `{"ok": true}` |
| `POST` | `/api/pastes` | Create a paste (`content`, optional `ttl_seconds`, `max_views`) |
| `GET` | `/api/pastes/{id}` | JSON response: `content`, `remaining_views`, `expires_at` |
| `GET` | `/p/{id}` | HTML view with escaped content (`404` if expired or exhausted) |

## Data Model

Schema is created lazily and idempotently by `init_db()` on first database access (`CREATE TABLE IF NOT EXISTS pastes ...`), so no manual migrations are needed locally or on serverless.

**`pastes` table**

| Column | Type | Notes |
|--------|------|-------|
| `id` | `TEXT` | UUID, primary key |
| `content` | `TEXT` | Non-empty |
| `created_at` | `TIMESTAMPTZ` | |
| `expires_at` | `TIMESTAMPTZ` | Nullable |
| `max_views` | `INTEGER` | Nullable |
| `views_used` | `INTEGER` | Default `0` |

### Concurrency & Expiration

Reads and view increments run as a single atomic statement:

```sql
UPDATE pastes
SET views_used = views_used + 1
WHERE id = %s
  AND (expires_at IS NULL OR expires_at > %s)
  AND (max_views IS NULL OR views_used < max_views)
RETURNING id, content, expires_at, max_views, views_used
```

Because state lives in PostgreSQL rather than in memory, view counts and TTLs persist across serverless cold starts and concurrent requests.

## Repository Structure

```text
pastebin-lite/
├── api/
│   └── index.py              # Vercel Python serverless ASGI entrypoint
├── backend/
│   ├── app/
│   │   ├── main.py           # FastAPI app initialization & middleware
│   │   ├── config.py         # Environment & test-mode configuration
│   │   ├── database.py       # PostgreSQL connection & schema bootstrap
│   │   ├── schemas.py        # Pydantic request/response validation
│   │   ├── crud.py           # Atomic SQL for paste creation & retrieval
│   │   └── routes/           # /api/healthz, /api/pastes, /p/{id}
│   ├── tests/
│   │   └── test_pastes.py    # 48 integration tests (pytest + httpx)
│   ├── requirements.txt
│   └── requirements-dev.txt
├── frontend/
│   ├── src/                  # React + TypeScript components & API client
│   ├── index.html
│   ├── package.json
│   └── vite.config.ts
├── requirements.txt          # Root Python deps for Vercel runtime
├── .python-version           # Python 3.12 pin
├── vercel.json               # Monorepo build & rewrite rules
└── README.md
```

## Getting Started

### Prerequisites

- Python 3.11+ (3.12 recommended)
- Node.js 20+ and npm
- A PostgreSQL URL (local Postgres or a [Neon](https://neon.tech) connection string)

### 1. Backend (FastAPI)

```bash
cd backend
python -m venv venv

# Windows (PowerShell)
.\venv\Scripts\activate
# macOS / Linux
# source venv/bin/activate

pip install -r requirements.txt -r requirements-dev.txt
```

Create `backend/.env`:

```env
DATABASE_URL=postgresql://USER:PASSWORD@HOST/DBNAME?sslmode=require
TEST_MODE=1
```

Start the server:

```bash
uvicorn app.main:app --reload --port 8000
```

Verify at http://localhost:8000/api/healthz, which should return `{"ok":true}`.

### 2. Frontend (React)

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. Vite proxies `/api/*` and `/p/*` to `http://localhost:8000`.

## Testing

With the backend running and `TEST_MODE=1`:

```bash
cd backend

# Windows (PowerShell)
$env:BASE_URL = "http://localhost:8000"

python -m pytest -v
```