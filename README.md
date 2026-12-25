# TaskPilot AI

TaskPilot AI turns a text or spoken goal into tasks, plans the day, and runs supported
everyday actions through real local tools. It asks for approval before it creates a calendar
file, writes a document, or reorders tasks. It reports an action as done only after the tool
confirms the result.

Languages: English, Hindi, Tamil. The AI runs on Sarvam models (chat, Saaras speech to text,
Bulbul text to speech).

Specification: [`.kiro/specs/taskpilot-ai`](.kiro/specs/taskpilot-ai) (requirements, design, tasks).
Architecture: [`docs/architecture.md`](docs/architecture.md).

## Requirements

- Python 3.11 or newer (developed on 3.13)
- Node.js 22 (developed on 22.23)
- A Sarvam API key, for live AI calls. Tests and the browser demo run without one.

## Setup

1. Create `.env` in the repository root. It is gitignored. Copy the keys from
   `backend/.env.example` and fill in the values:

   ```
   JWT_SECRET=<at least 32 random characters>
   SARVAM_API_KEY=<your key>
   ```

   Generate a JWT secret with:

   ```
   python -c "import secrets; print(secrets.token_urlsafe(48))"
   ```

   The backend refuses to start outside tests without a JWT secret of 32 characters or more.
   The Sarvam key is read on the server only. It is never sent to the browser.

2. Leave `PRISM_ENABLED=false` unless you have Sarvam Prism access. The priority rules
   and Sarvam 105B work without it.

3. Storage defaults to `STORAGE_BACKEND=memory`. Data resets when the backend restarts.
   DynamoDB mode (`STORAGE_BACKEND=dynamodb`, `DYNAMODB_TABLE_NAME`, `AWS_REGION`) is
   implemented, but no AWS stack is deployed yet. See [`docs/deployment.md`](docs/deployment.md).

## Run locally

Start the backend (terminal 1):

```
cd backend
python -m venv .venv
.venv\Scripts\activate        (Windows)
source .venv/bin/activate     (macOS or Linux)
pip install -e ".[dev]"
uvicorn app.main:app
```

Uvicorn listens on port 8000 by default. Check it with <http://localhost:8000/health>. It returns `{"status": "ok"}`.

Start the frontend (terminal 2):

```
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173>. The frontend calls `http://localhost:8000` by default. Set
`VITE_API_URL` to use another address. The backend allows only `FRONTEND_ORIGIN`, which
defaults to `http://localhost:5173`.

Create an account on the register page, then open the Command Center. Finding tasks calls
Sarvam, so it needs `SARVAM_API_KEY`. Without a key, the backend returns an error. The
step-by-step demo is in [`docs/demo-script.md`](docs/demo-script.md).

## Tests

Backend (run from `backend/` with the virtual environment active):

```
python -m pytest -m "not live"   # no network calls
python -m pytest                 # also runs 3 live tests when SARVAM_API_KEY is set
python -m pytest -m live         # only the live Sarvam tests
```

Live tests make real Sarvam calls. Keep them to the phase checks.

Frontend (run from `frontend/`):

```
npm test          # unit and component tests (Vitest)
npm run build     # type check and production build
npm run e2e       # demo scenario in Chromium (Playwright)
```

`npm run e2e` builds the app, serves it on port 4173, and stubs the API in the browser.
It needs no backend and no key. The first run needs the browser once:
`npx playwright install chromium`.

## Project layout

```
backend/        FastAPI app (app/), tests (tests/), pyproject.toml
frontend/       React, TypeScript, Vite, Tailwind app (src/), Playwright test (e2e/)
docs/           architecture, demo script, deployment guide, security review
data/outputs/   calendar files and documents written by the tools (gitignored)
hello_sarvam.py first Sarvam smoke test, reads the same .env
```

## Status and known limits

- Sarvam Prism is behind `PRISM_ENABLED`. It was called once live (phase 5).
- Saaras speech to text and Bulbul text to speech were each checked live (phase 6).
- Hindi and Tamil summary wording and UI strings are first drafts. A native speaker should review them.
- Voice recording needs a microphone, so it was not checked in a browser.
- Rate-limit counters live in process memory. They reset on restart and are not shared between instances.
- Nothing is deployed to AWS. Deployment waits for approval of region and cost (see `docs/deployment.md`).
