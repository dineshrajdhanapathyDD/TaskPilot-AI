# TaskPilot AI

**Don't just plan it. Do the next thing.**

TaskPilot AI turns a text or spoken goal into tasks, plans the day, and runs supported everyday
actions through real tools. It asks for approval before it creates a calendar file, writes a
document, or reorders tasks. It reports an action as done only after the tool confirms the result.

Team: **DoNext AI**. Built for the Sarvam AI Year-End Hackathon, Resolution 05: Stop Procrastinating.

> **Live Demo:** https://d10mnv9rv6hv0i.cloudfront.net

Languages: English, Hindi, Tamil.

Specification: [`.kiro/specs/taskpilot-ai`](.kiro/specs/taskpilot-ai) (requirements, design, tasks).
Architecture: [`docs/architecture.md`](docs/architecture.md).

## Architecture

```
Browser
  │
  ├── HTTPS ──► Amazon CloudFront ──► private Amazon S3 (React build, read through OAC)
  │
  └── HTTPS ──► Amazon API Gateway (HTTP API, CORS allows the CloudFront origin only)
                    │
                    ▼
               AWS Lambda (Python 3.13, ARM64, 512 MB, FastAPI through Mangum)
                    │              │                    │
                    │              │                    └──► Sarvam AI APIs
                    │              │                         (chat, speech to text, text to speech)
                    │              ▼
                    │         Amazon DynamoDB (one table, on demand, GSI1)
                    ▼
        AWS Systems Manager Parameter Store (SecureString: Sarvam key, JWT secret)

Monitoring: CloudWatch Logs (one log group, 7-day retention), two alarms, SNS email topic,
and an AWS Budget at $5 per month.
```

Infrastructure is defined with AWS CDK in TypeScript (`infra/`). The frontend and backend are
separate CDK stacks: `TaskPilotFrontend` and `TaskPilotDemo`. Both deploy to `ap-south-1` (Mumbai).

## Technology stack

- React, TypeScript, Vite, Tailwind CSS, Framer Motion, Recharts (frontend)
- Python 3.13 with FastAPI, Pydantic and Mangum (backend)
- Amazon API Gateway HTTP API
- AWS Lambda (Python 3.13, ARM64)
- Amazon DynamoDB
- Amazon CloudFront and private Amazon S3
- AWS Systems Manager Parameter Store
- AWS CDK (TypeScript)
- Sarvam AI (see below)

## Sarvam AI products

| Product | Model ID | What TaskPilot uses it for |
|---|---|---|
| Sarvam 105B | `sarvam-105b` | Reads the user's instruction, finds the tasks, breaks goals into subtasks, and proposes plans and tool actions. |
| Sarvam 105B Conversations | `sarvam-105b-conversations` | Short conversational replies. |
| Sarvam Prism | `sarvam-prism` | Priority probabilities in the daily planner. Enabled in the deployed backend. If Prism fails, the planner falls back to rule-based priorities. |
| Saaras | `saaras:v4` | Speech to text for voice instructions in Hindi, Tamil and English. |
| Bulbul | `bulbul:v4-flash` | Text to speech for the spoken task summary. |

The Sarvam key is read by the backend only. The browser never receives it.

## Deployment

**Live Demo:** https://d10mnv9rv6hv0i.cloudfront.net

| Component | Location | Address |
|---|---|---|
| Frontend | CloudFront with private S3 origin (`TaskPilotFrontend`) | https://d10mnv9rv6hv0i.cloudfront.net |
| Backend API | API Gateway HTTP API (`TaskPilotDemo`) | https://wcm87v0big.execute-api.ap-south-1.amazonaws.com |
| Health check | Backend | https://wcm87v0big.execute-api.ap-south-1.amazonaws.com/health |

Deployment details:
- Region: `ap-south-1` (Mumbai).
- Monthly AWS budget: $5, with email alerts at 80% of actual spend and at 100% of forecast spend.
- Lambda concurrency is shared with other functions in the same AWS account, so there is no reserved concurrency cap. API Gateway throttling is 10 requests per second with a burst of 20.
- The CloudFront default certificate sets the TLS policy, so the minimum TLS version is not configurable until a custom domain is added.

## Deployment status

Verified:
- Backend deployed successfully in AWS Mumbai (ap-south-1).
- Latest backend commit: `9ba5cbe` (enables Sarvam Prism; the registration and transaction fixes are in `bf72dc6` and earlier).
- Latest CloudFormation status for `TaskPilotDemo`: `UPDATE_COMPLETE`.
- Health endpoint returns 200: https://wcm87v0big.execute-api.ap-south-1.amazonaws.com/health
- The frontend is served over HTTPS from CloudFront, with single-page-app routing and cache rules.
- CORS allows only the CloudFront origin. The old localhost origin is refused.
- The Lambda invoke permission for API Gateway matches the saved snapshot after each deployment.
- DynamoDB transaction serialization issue fixed. Transactions now use a low-level client, and a wire-level test checks that keys are sent as strings.
- Registration verified with one synthetic account. The email claim and profile records were written to DynamoDB with the expected key structure.
- Transaction cancellation handling updated, so business conflicts (a stale status, a duplicate, a repeated log key) are reported separately from storage failures (validation, throttling, unknown reasons). Logs hold reason codes only.
- Email alerts for CloudWatch alarms are subscribed and confirmed.

Not yet verified in production:
- Sign-in and JWT issuance through the login endpoint. Registration issues a token, but the login path has not been tested against the deployed backend.
- Creating tasks through intake, planning, and execution against the deployed backend.
- Voice input and output from the deployed frontend. Voice recording needs a microphone in a browser.

## Setup for local development

### Requirements

- Python 3.11 or newer (developed on 3.13)
- Node.js 22 (developed on 22.23)
- A Sarvam API key, for live AI calls. Tests and the browser demo run without one.

### Environment variables

Create `.env` in the repository root. It is gitignored. Copy the names from `backend/.env.example`.
Use placeholders only in any file you share. Never commit real values.

| Variable | Used by | Placeholder | Notes |
|---|---|---|---|
| `JWT_SECRET` | Backend | `<at least 32 random characters>` | Required outside tests. Generate it with the command below. |
| `SARVAM_API_KEY` | Backend | `<your Sarvam key>` | Read on the server only. |
| `PRISM_ENABLED` | Backend | `false` | `false` by default. The deployed backend sets `true`. Set `true` only with Sarvam Prism access. |
| `STORAGE_BACKEND` | Backend | `memory` or `dynamodb` | `memory` resets when the backend restarts. |
| `DYNAMODB_TABLE_NAME` | Backend (DynamoDB mode) | `<table name>` | Required when `STORAGE_BACKEND=dynamodb`. |
| `AWS_REGION` | Backend (DynamoDB mode) | `ap-south-1` | |
| `FRONTEND_ORIGIN` | Backend | `http://localhost:5173` | The only browser origin the API accepts. |
| `OUTPUT_DIR` | Backend | `data/outputs` | Where tools write calendar files and documents. |
| `VITE_API_BASE_URL` | Frontend | `http://localhost:8000` | Backend address. Production builds use the deployed API. |

Generate a JWT secret with:

```
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

The backend refuses to start outside tests without a JWT secret of 32 characters or more.
The Sarvam key is read on the server only. It is never sent to the browser.

For the deployed stack, the secrets are not stored in environment variables. They are SecureString
parameters in Systems Manager Parameter Store, and the Lambda reads them at startup. Their names
are `/taskpilot/demo/sarvam-api-key` and `/taskpilot/demo/jwt-secret`.

### Run locally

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
`VITE_API_BASE_URL` to use another address. The backend allows only `FRONTEND_ORIGIN`, which
defaults to `http://localhost:5173`. A local frontend cannot call the deployed API, because the
deployed API allows only the CloudFront origin.

Create an account on the register page, then open the Command Center. Finding tasks calls
Sarvam, so it needs `SARVAM_API_KEY`. Without a key, the backend returns an error. The
step-by-step demo is in [`docs/demo-script.md`](docs/demo-script.md).

### Build and deploy the frontend

```
cd frontend
npm run build      # production build, uses frontend/.env.production
```

The production build reads the public API address from `frontend/.env.production`. It contains no secrets.
The CloudFront stack and its upload are in `infra/` (`TaskPilotFrontend`).

## Tests

Backend (run from `backend/` with the virtual environment active):

```
python -m pytest -m "not live"   # no network calls
python -m pytest                 # also runs the live tests when SARVAM_API_KEY is set
python -m pytest -m live         # only the live Sarvam tests
```

Live tests make real Sarvam calls. Keep them to the phase checks.

Frontend (run from `frontend/`):

```
npm test          # unit and component tests (Vitest)
npm run build     # type check and production build
npm run e2e       # browser tests in Chromium (Playwright)
```

`npm run e2e` builds the app for the browser test, serves it on port 4173, and stubs the API in the
browser. It needs no backend and no key. It covers the demo flow, accessibility checks
(axe, WCAG 2.x A and AA), and responsive layout at phone, tablet and desktop widths.
The first run needs the browser once: `npx playwright install chromium`.

Infrastructure (run from `infra/`):

```
npx tsc --noEmit                              # type check the CDK app
npx cdk diff TaskPilotDemo -c alertEmail=<your email>   # read only
```

Build the Lambda bundle before a backend deployment, with `infra/scripts/build-lambda.ps1`.

## Last verified results

Run on the repository at commit `9ba5cbe`. These are local and stubbed runs. They make no production calls.

| Suite | Command | Result |
|---|---|---|
| Backend, non-live | `python -m pytest -m "not live"` | 453 passed, 6 deselected |
| Backend, live Prism | `python -m pytest -m live -k prism` | 1 passed (one Prism call, earlier run) |
| Frontend unit and component | `npm test` | 20 passed across 3 files |
| Frontend type check and build | `npm run build` | passes |
| Browser demo (stubbed API) | `npm run e2e` | 5 passed |
| Infrastructure type check | `npx tsc --noEmit` in `infra/` | passes |

Not run in this check: the live walkthrough of sign-in, task creation, planner approval, and voice
against the deployed site. It writes data and makes Sarvam calls, so it needs an explicit go-ahead.
## Project layout

```
backend/        FastAPI app (app/), tests (tests/), pyproject.toml, Lambda entry point (app/lambda_handler.py)
frontend/       React, TypeScript, Vite, Tailwind app (src/), Playwright tests (e2e/)
infra/          AWS CDK app (TypeScript): TaskPilotDemo (backend) and TaskPilotFrontend (frontend)
docs/           architecture, demo script, deployment guide, security review, frontend audit
data/outputs/   calendar files and documents written by the tools (gitignored)
hello_sarvam.py first Sarvam smoke test, reads the same .env
```

## Known limits

- **Login and the full task flow are not yet verified in production.** See the deployment status above.
- Hindi and Tamil wording is a first draft for the UI and voice summaries. A native speaker should review it.
- Voice recording needs a microphone, so it has not been checked in a browser against the deployed site.
- Rate-limit counters live in process memory. They reset on restart and are not shared between Lambda instances.
- Tool files are written to `/tmp` in Lambda. They do not persist between invocations.
- Sarvam usage is recorded in DynamoDB per month. Reports come from `backend/scripts/sarvam_usage_report.py`. The app has no usage screen.
- Credit values are estimates. The credit-to-rupee rate is an assumption until it is confirmed on the Sarvam dashboard.
- `docs/deployment.md` describes the plan from before deployment. This README and `infra/README.md` are the current references.
