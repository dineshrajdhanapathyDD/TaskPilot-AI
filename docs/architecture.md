# Architecture

TaskPilot AI has a React single-page app and a FastAPI backend. The backend is the only part
that holds the Sarvam key, the JWT secret, and the storage credentials. The browser keeps the
access token in memory only.

## Diagram

```mermaid
flowchart LR
    subgraph Browser
        SPA["React SPA<br/>Vite, TypeScript, Tailwind"]
    end

    subgraph Backend["FastAPI backend (backend/app)"]
        API["api/<br/>routes, schemas, auth, rate limits"]
        AGENTS["agents/<br/>intake, planning, priority,<br/>execution, monitoring, voice"]
        TOOLS["tools/<br/>registry and 4 local tools"]
        SARVAM["sarvam/<br/>SarvamClient (only SDK user)"]
        STORE["storage/<br/>repository interface"]
    end

    subgraph External
        SAPI["Sarvam APIs<br/>chat, Prism, Saaras, Bulbul"]
        DDB[("DynamoDB<br/>single table, GSI1")]
    end

    OUT[("data/outputs/&lt;user_id&gt;/<br/>.ics and .md files")]

    SPA -- "HTTPS JSON, Bearer JWT" --> API
    API --> AGENTS
    AGENTS --> TOOLS
    AGENTS --> SARVAM
    API --> STORE
    AGENTS --> STORE
    TOOLS --> OUT
    TOOLS --> STORE
    SARVAM -- "api-subscription-key header" --> SAPI
    STORE -. "STORAGE_BACKEND=dynamodb" .-> DDB
```

The in-memory repository replaces DynamoDB when `STORAGE_BACKEND=memory`, which is the default.
Both repositories pass the same contract tests.

## Components

| Path | Role |
|---|---|
| `backend/app/api/` | Routes for auth, intake, goals, tasks, planner, executions, voice, dashboard, history, settings. |
| `backend/app/agents/` | Intake and breakdown prompts, priority rules and Prism, planner packing, execution engine, procrastination rules, voice summary text. |
| `backend/app/tools/` | Tool registry with Pydantic argument models, path safety, and the four tools. |
| `backend/app/sarvam/client.py` | The only module that imports `sarvamai`. Adds retries for 429 and 5xx, and logs model, latency, and status. |
| `backend/app/storage/` | Repository interface, DynamoDB implementation (boto3), in-memory implementation. |
| `backend/app/config.py` | Settings from environment and `.env`. Requires `JWT_SECRET` outside tests. |
| `frontend/src/api/` | Typed client for every route. Holds no secret. |
| `frontend/src/pages/` | Landing, sign-in, dashboard, Command Center, tasks, agent activity, planner, history, settings. |
| `frontend/e2e/` | Playwright demo scenario with the API stubbed in the browser. |

## Sarvam calls

| Feature | Model or endpoint | Where |
|---|---|---|
| Task intake | `sarvam-105b` chat, JSON reply checked with Pydantic, one retry | `api/intake.py`, `agents/intent.py` |
| Goal breakdown | `sarvam-105b` chat | `api/goals.py`, `agents/planning.py` |
| Priority, optional | `sarvam-prism` decisions, `PRISM_ENABLED=true` only. Low confidence or failure falls back to 105B. | `agents/priority.py`, `sarvam/client.py` |
| Planner reasons | `sarvam-105b` chat. Rule text is used if the call fails. | `api/planner.py`, `agents/planner.py` |
| Proposed agent action | `sarvam-105b` chat, validated against the tool registry | `api/executions.py`, `agents/execution.py` |
| Speech to text | `saaras:v4` `transcribe`, multipart upload | `api/voice.py`, `sarvam/client.py` |
| Spoken summary | `bulbul:v4-flash`, WAV output, persona per language | `api/voice.py`, `agents/voice.py` |

`SARVAM_CONVERSATION_MODEL` is read into settings, but no code path calls
`sarvam-105b-conversations` yet. Short replies use the chat model.

All routes that call Sarvam share one limit of 20 calls per minute per signed-in user.

## Agent execution

```
Pending -> Planned -> Awaiting Approval -> Running -> Completed
   |         |               |                |
   +---------+---------------+----------------+--> Failed
```

- Only the transitions in `agents/execution.py` are allowed. Each change is one storage transaction
  that also writes a log entry with the actor and the reason.
- A tool that writes a file or changes tasks in bulk waits for batch approval. Read-only tools
  can run without one.
- An approval covers one batch. A batch cannot start another batch's actions.
- Completed is written only when the tool's result verifies: the `.ics` file parses, the
  Markdown file exists and is not empty, or the task order matches after a re-read.
- Recoverable I/O errors retry up to 3 times with 1, 2, and 4 second delays.

## Data model

Single-table DynamoDB keys, partitioned by user (`PK = USER#<id>`).

| Record | SK | Notes |
|---|---|---|
| Profile | `PROFILE` | Email, bcrypt hash, settings |
| Goal | `GOAL#<id>` | Raw input, subtask plan |
| Task | `TASK#<id>` | Status, priority, override flag, postpone count, deadline |
| Plan | `PLAN#<yyyy-mm-dd>` | Items, minutes, approval time |
| Execution | `EXEC#<id>` | Tool, arguments, status, output, retries |
| Batch | `BATCH#<id>` | Execution IDs and status |
| Log | `LOG#<id>#<ts>#<rand>` | Status changes only, never arguments or output |
| Email lookup | `EMAIL#<email>` / `USER` | Conditional write keeps emails unique |

GSI1 (`USER#<id>#STATUS#<status>`) serves the dashboard and overdue queries.

## Security boundaries

- The Sarvam key and JWT secret are read from the environment only.
- Every route except register, login, and health needs a valid token. Other users' records return 404.
- Request bodies reject unknown fields.
- Only `FRONTEND_ORIGIN` may call the API from a browser.
- Tool file paths are built from the user ID and a whitelisted file name, then checked to sit inside
  `data/outputs/<user_id>/`.
- Uploaded audio stays in memory. It is never written to disk, and no audio is logged.

The review of these controls is in [`security-review.md`](security-review.md).

## API routes

| Method | Path | Purpose |
|---|---|---|
| POST | `/auth/register` | Create account, returns token |
| POST | `/auth/login` | Sign in, returns token |
| GET | `/health` | Liveness |
| POST | `/intake/text` | Extract task drafts (not saved) |
| POST | `/intake/save` | Save goal and reviewed tasks |
| POST | `/goals/{goal_id}/breakdown` | Subtasks for a goal |
| GET | `/tasks` | List tasks, optional status filter |
| PATCH | `/tasks/{task_id}` | Priority override or postpone |
| GET | `/planner/{date}` | Read plan |
| POST | `/planner/{date}/generate` | Build plan |
| PUT | `/planner/{date}` | Edit plan |
| POST | `/planner/{date}/approve` | Approve plan |
| POST | `/executions` | Propose one action per selected task |
| GET | `/executions` | Activity list |
| POST | `/executions/batches/{batch_id}/approve` | Approve batch |
| POST | `/executions/batches/{batch_id}/reject` | Reject batch |
| GET | `/dashboard` | Metrics, weekly progress, flags |
| GET | `/history` | Completed tasks and log entries, `from`, `to`, `status` filters |
| GET, PUT | `/settings` | Language, voice language, theme, daily minutes |
| POST | `/voice/transcribe` | Audio in, text out (Saaras) |
| POST | `/voice/summary` | Today's plan as WAV audio (Bulbul) |

Errors use one shape: `{"error": {"code", "message", "request_id"}}`. The `X-Request-ID` header
carries the same ID.
