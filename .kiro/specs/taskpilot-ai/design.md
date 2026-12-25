# TaskPilot AI: Design

Implements `requirements.md`. Requirement IDs appear in brackets.

## 1. Architecture

```
React SPA (Vite, TS)  ──HTTPS/JSON + JWT──▶  FastAPI backend
                                              ├─ api/           routes, schemas, auth, rate limits
                                              ├─ agents/
                                              │   ├─ intent.py     Sarvam 105B: intake → tasks
                                              │   ├─ planning.py   Sarvam 105B: goal → subtasks, daily plan
                                              │   ├─ priority.py   Prism (optional) + 105B fallback
                                              │   ├─ execution.py  state machine, approval gate, retries
                                              │   └─ monitoring.py procrastination rules (no LLM)
                                              ├─ tools/         registry + 4 local tools
                                              ├─ sarvam/        thin client: chat, decisions, stt, tts
                                              ├─ storage/       repository interface, DynamoDB impl, in-memory impl
                                              └─ logging/       structured logs, request IDs
                                                     │
                              Sarvam APIs (api.sarvam.ai) ◀┘
                              DynamoDB (tables below)
                              Local output folder: ./data/outputs/<user_id>/
```

Layout in the repo:

```
backend/
  app/            (package above)
  tests/
  pyproject.toml
  .env.example
frontend/
  src/
    pages/        Landing, Dashboard, CommandCenter, Tasks, AgentActivity, Planner, History, Settings
    components/
    api/          typed client, no secrets
    i18n/         en, hi, ta strings
  package.json
README.md
docs/architecture.md
```

The existing `hello_sarvam.py` and `.env` at the repo root stay as the first smoke test. The backend reads the same `.env` file but only from its own directory, so the key stays in one place.

## 2. Technology decisions

| Decision | Choice | Reason |
|---|---|---|
| Backend framework | FastAPI | Pydantic schemas validate every request and structured model output. Runs locally with one command. |
| Database | DynamoDB via boto3 | Matches the AWS target. Repository interface keeps an in-memory implementation for tests. |
| Auth | Email and password, bcrypt, JWT (HS256, 15 min access token, refresh not in MVP) | Self-contained and local-friendly. Cognito is a later option. |
| Rate limiting | slowapi (in-process) | Enough for MVP. Move to API Gateway usage plans on deployment. |
| Frontend state | TanStack Query for server state, React state for UI | Standard, small. |
| Tests | pytest + httpx for backend, Vitest + Testing Library for frontend, Playwright for one demo E2E | Covers NFR4. |

The SDK used is `sarvamai` (already installed). The backend calls it through `app/sarvam/client.py`, so no other module imports the SDK directly.

## 3. Sarvam integration

| Use | Product and model | Entry point | Notes |
|---|---|---|---|
| Intake, breakdown, planning, tool selection | Sarvam 105B, `sarvam-105b` | `chat.completions` with `response_format` as JSON schema | Structured output parsed with Pydantic. One retry on schema failure (R2.5). |
| Conversational summaries | `sarvam-105b-conversations` | `chat.completions` | Used for short replies in the Command Center. |
| Priority scoring (optional) | Sarvam Prism | Decisions API on `/v2` | Enabled by `PRISM_ENABLED=true`. Falls back to 105B (R4.2). Exact request shape confirmed in docs before implementation (Q1). |
| Speech to text | Saaras | speech-to-text endpoint | Input: uploaded audio, validated for type and size (R12.4). Confirm model ID and formats (Q2). |
| Text to speech | Bulbul | text-to-speech endpoint | Returns audio bytes. Language code from user setting (R9.3). Confirm model ID (Q2). |

All Sarvam calls go through `SarvamClient`, which:
- Adds the API key from settings. It never logs it.
- Logs model, latency, and status (R13.1).
- Applies retry with backoff for 429 and 5xx responses.

Structured-output contract for intake (example shape, final schema in code):

```json
{
  "tasks": [
    {"title": "string", "description": "string", "deadline": "YYYY-MM-DD | null", "estimated_minutes": 60}
  ]
}
```

The planning prompt includes the user's current task list and available minutes, so breakdown and planning use the same context.

Phase 3 implementation notes:
- Structured output is requested with a JSON-only prompt and validated with Pydantic. The request does not set `response_format`, so the `/v2` question in section 17 does not block this path. `structured_chat` in `app/agents/structured.py` retries once with a correction note, then raises `SarvamError` and nothing is saved (R2.5).
- Intake and breakdown prompts wrap user text in tags and tell the model to treat it as data. Replies are never logged.
- `POST /intake/text` drafts only. `POST /intake/save` writes one Goal and its Tasks (status `Pending`, GSI1 key `USER#<id>#STATUS#Pending`). New tasks get priority `medium` until the Phase 5 scorer runs.
- `POST /goals/{id}/breakdown` stores the subtasks as `plan` on the Goal record, not as Task records. A new run replaces the old plan. The planner in Phase 5 will read the plan when it needs subtask-level scheduling.
- Sarvam endpoints share one limit of 20 calls per minute per signed-in user (`sarvam_user_limit`, design section 12). Counters live in process memory.
- Intake input is limited to 2,000 characters (R2.1). Saved tasks are limited to 50 per request.

## 4. Data model

DynamoDB single-table design, keyed by user.

| Entity | PK | SK | Attributes |
|---|---|---|---|
| User | `USER#<user_id>` | `PROFILE` | email, password_hash, created_at, lang_ui, lang_voice, theme, daily_minutes |
| Goal | `USER#<user_id>` | `GOAL#<goal_id>` | title, raw_input, created_at, status |
| Task | `USER#<user_id>` | `TASK#<task_id>` | goal_id, title, description, status, priority, priority_override, deadline, estimated_minutes, postpone_count, created_at, updated_at |
| Plan | `USER#<user_id>` | `PLAN#<yyyy-mm-dd>` | items (ordered task IDs with minutes), approved_at, status |
| Execution | `USER#<user_id>` | `EXEC#<exec_id>` | task_id, tool, args, status, output, error, retries, created_at, updated_at |
| LogEntry | `USER#<user_id>` | `LOG#<exec_id>#<ts>` | from_status, to_status, actor, reason, ts |

GSI1 (`GSI1PK = USER#<user_id>#STATUS#<status>`, `GSI1SK = <deadline or created_at>`) supports dashboard and overdue queries.

Email lookup uses a separate item: PK `EMAIL#<email>`, SK `USER`, which stores `user_id`. Registration uses a conditional write so two accounts cannot claim the same email.

Phase 2 implementation notes:
- `POST /auth/register` returns 201 with a token, so the client does not need a second call. A duplicate email returns 409 `conflict`. That reveals that an address is registered. This is a known trade-off.
- Login is limited per IP (slowapi, 5 per minute) and per normalized email (`limits` fixed window, 5 per minute). Both return 429 `rate_limited`. Counters live in process memory, so they reset on restart and are not shared across instances.
- Unknown emails and wrong passwords return the same 401 and take about the same time, because the unknown-email path also runs a bcrypt check.
- Each request loads the signed-in user from storage, so a token for a deleted user stops working.

## 5. Execution state machine [R5.1, R5.2, R5.8]

```
Pending ──▶ Planned ──▶ Awaiting Approval ──▶ Running ──▶ Completed
   │           │               │                 │
   │           │               ▼                 ▼
   └──────────┴──────────────▶ Failed ◀──────── (retry loop inside Running)
```

Allowed transitions only:

| From | To | Actor |
|---|---|---|
| Pending | Planned | agent |
| Planned | Awaiting Approval | agent |
| Awaiting Approval | Running | user (approve) |
| Awaiting Approval | Failed | user (reject) |
| Planned | Running | agent (read-only tools only, no approval) |
| Running | Completed | tool (verified success) |
| Running | Failed | tool or system (non-recoverable or retries exhausted) |
| Pending or Planned | Failed | system (validation error) |

The transition function rejects any other move and raises an error. Every accepted transition writes a LogEntry in the same DynamoDB transaction as the status update, so a status never changes without a log entry.

## 6. Tool registry and tools [R5.3 to R5.7, R12.5]

Registry: a dict of tool name to `ToolSpec` (name, description, Pydantic args model, `requires_approval: bool`, `run(args, ctx) -> ToolResult`). The model never calls code directly. It returns a tool name and arguments, and the execution engine validates them against the registry.

| Tool | Args | Approval | Output on success | Verification |
|---|---|---|---|---|
| `create_calendar_event` | title, start (ISO datetime), duration_minutes | yes | path to .ics file | file exists, parses as iCalendar |
| `generate_document` | title, sections (list of headings and text) | yes | path to .md file | file exists, non-empty |
| `organize_task_list` | task_ids, order, group_by (priority or deadline) | yes (bulk change) | updated count | re-read tasks, order matches |
| `draft_message` | recipient_label, subject, body | no (drafts only) | draft ID | draft stored and readable |

Path safety: every file path is built as `data/outputs/<user_id>/<slug>` where `<slug>` is generated from a whitelist of characters. The tool resolves the final path and checks that it stays inside the user folder (R12.5).

## 7. Execution engine flow [R5, R6]

1. `select_next()` returns the highest-priority task in Pending or Planned that has no open execution.
2. The model proposes an action for that task (tool name and args). The result is validated against the registry. Unknown tool or invalid args moves the execution to Failed.
3. If `requires_approval`, the execution moves to Awaiting Approval and waits. The approval request contains the tool name, args in plain language, and expected output.
4. On approval, the execution moves to Running and the tool runs. Recoverable errors retry up to 3 times with delays of 1, 2, and 4 seconds.
5. The tool's `ToolResult` is verified (table in section 6). Only a verified result moves the execution to Completed and the task to Completed.
6. The Monitoring agent updates postpone counts and progress markers.

Approval is per batch. The batch ID is part of the approval record and is checked before the batch runs. An approval for batch A cannot start batch B (R6.3).

## 8. Planner [R7]

Deterministic scheduler, with the model only proposing the ordering reason text:

1. Candidate tasks: Pending or Planned, not completed, not rejected.
2. Score = priority weight + deadline urgency (days to deadline, capped) + small bonus for tasks already started. Priority override replaces the priority weight.
3. Greedy fill: take tasks in score order while `sum(estimated_minutes) <= daily_minutes`. Tasks that do not fit are listed as "moved to tomorrow".
4. The model writes a one-line reason per task in the user's language. If the call fails, the plain reason from the rules is shown.
5. The plan is stored with status Planned. Approval sets status to Approved and records `approved_at` (R7.4).

## 9. Procrastination rules [R8]

Pure functions over stored tasks:
- `postponed_often`: `postpone_count >= 3`.
- `overdue`: `deadline < today` and status not Completed.
- `stalled`: `created_at` older than 7 days and no `updated_at` change beyond creation.
- `overloaded`: open task count `> 20`.

Each flag maps to a fixed, encouraging suggestion string in the user's language. The strings are stored in the i18n files, not generated by the model.

## 10. Voice flow [R2.3, R9]

- Intake: browser records audio with MediaRecorder, uploads to `POST /voice/transcribe`. The backend validates MIME type (webm, wav, mp3, ogg) and size (max 5 MB), sends to Saaras, deletes the upload, and returns text. The frontend shows the text for review before intake (R2.4).
- Summary: `POST /voice/summary` builds the text from today's plan, sends it to Bulbul with the chosen language code, and returns audio. The frontend plays it with an audio element.

## 11. API surface

| Method | Path | Purpose |
|---|---|---|
| POST | /auth/register | create account |
| POST | /auth/login | get JWT |
| GET | /health | liveness |
| POST | /intake/text | extract tasks from text (returns draft, does not save) |
| POST | /intake/save | save reviewed tasks and create goal |
| POST | /voice/transcribe | audio to text |
| POST | /voice/summary | text to audio |
| GET | /tasks | list tasks, filters |
| PATCH | /tasks/{id} | edit, priority override, postpone |
| POST | /goals/{id}/breakdown | generate subtasks |
| POST | /planner/{date}/generate | build plan |
| GET | /planner/{date} | read plan |
| PUT | /planner/{date} | edit plan |
| POST | /planner/{date}/approve | approve plan |
| POST | /executions | create executions for a batch |
| POST | /executions/batches/{batch_id}/approve | approve batch |
| POST | /executions/batches/{batch_id}/reject | reject batch |
| GET | /executions | activity and history |
| GET | /dashboard | metrics |
| GET | /history | completed tasks and log entries, filters |
| GET | /settings, PUT /settings | preferences |

Errors use one shape: `{"error": {"code": "...", "message": "...", "request_id": "..."}}` (R13.2).

## 12. Security

- Config from environment variables through `pydantic-settings`. `.env.example` lists every variable with no real values.
- The Sarvam key exists only on the backend. The frontend never receives it.
- Schemas reject unknown fields (`extra="forbid"`).
- CORS allows only the configured frontend origin.
- JWT secret is required at startup. The app refuses to start with a default secret outside tests.
- Rate limits: login 5 per minute per IP, Sarvam endpoints 20 per minute per user, execution endpoints 30 per minute per user.
- Uploaded audio is deleted after transcription, including when transcription fails.

## 13. Error handling and logging

- Each request gets a request ID, returned in the `X-Request-ID` header and included in error bodies.
- Structured JSON logs. Sarvam call logs include model, latency, and status only.
- Domain errors (`ValidationError`, `NotFound`, `InvalidTransition`, `ToolError`, `SarvamError`) map to HTTP codes in one handler.

## 14. Testing strategy

- Unit: state machine transitions (valid and invalid), registry validation, path safety, planner packing, procrastination rules, Pydantic schemas.
- Integration: FastAPI test client against in-memory repository, with Sarvam HTTP mocked by recorded fixtures. Covers intake to plan to approval to execution to completion.
- Contract: one live smoke test marked `live`, skipped unless `SARVAM_API_KEY` is set, that runs the intake call.
- Frontend: component tests for the approval gate and task status display, plus one Playwright test for the demo scenario with the backend mocked.

## 15. Deployment (later, after approval)

- Backend packaged for Lambda with Mangum, or run on a small container service. Decision made at deployment time with the user.
- API Gateway in front. DynamoDB on-demand. CloudWatch logs and alarms on error rate.
- Infrastructure defined in AWS CDK (TypeScript), as the user's AWS rules require. No changes to existing AWS resources without approval.
- Before deployment: the region, monthly cost estimate, and teardown command are presented for approval.

## 16. Architecture diagram

Shown in section 1. A rendered diagram goes in `docs/architecture.md` during implementation.

## 17. Sarvam confirmed formats (task 0.3)
Checked against docs.sarvam.ai on the phase 0 date. No live Sarvam call was made for this section. Each feature below stays unverified against the live key until its phase check runs.

### Prism decisions (Q1)
- Model ID `sarvam-prism`. Endpoint `POST https://api.sarvam.ai/v2/systemone`, synchronous JSON, no streaming, no images.
- Python SDK: `client.decisions.create(model="sarvam-prism", state=<str|dict|list>, questions={...})`. Docs require `sarvamai` 0.1.43 or later. The installed 0.1.52 exposes this method.
- Question types: `noul` (yes/no, answer `noul` is the probability of yes), `choice` (criteria is a dict of option ID to description, 2 to 255 options, answer `choice`, `confidence`, `probabilities`), `score` (criteria is a list of levels, 2 to 10, answer `score`, `probabilities`, `legend`).
- Question keys accepted: `type`, `instructions`, `criteria`. Any other key returns 422.
- Limits: 32,768 tokens per question, 60-second timeout. Retry 429, 502 and 503 with backoff. Do not retry other 4xx.
- Use for priority scoring: act automatically when the top probability is at least 0.9. Send lower answers to the 105B fallback (R4.2).
- Cost: 4 rupees per 1M input tokens, 0 per 1M output tokens.

### Chat models
- Model IDs `sarvam-105b` (structured tasks) and `sarvam-105b-conversations` (short replies), as in section 3.
- The docs' agent guidance names `client.chat.completions_v2(...)` for Token Factory models on `/v2`. `hello_sarvam.py` uses the older `client.chat.completions(...)` with `sarvam-105b-conversations`, which works.
- Not confirmed in this check: whether `response_format` with a JSON schema is supported on the `/v2` path. The app does not rely on it. Replies are parsed with Pydantic and retried once on failure (R2.5).

### Saaras speech to text (Q2)
- Model ID `saaras:v4`. Do not use `saaras:v3` (legacy).
- Endpoint `POST https://api.sarvam.ai/speech-to-text`, `multipart/form-data`, header `api-subscription-key`.
- Python SDK: `client.speech_to_text.transcribe(file=<file object>, model="saaras:v4", mode="transcribe")`. Modes: `transcribe`, `translate`, `verbatim`, `translit`, `codemix`.
- Accepted formats include WebM, WAV, MP3, OGG/Opus, M4A/MP4, FLAC and AAC. The design allows webm, wav, mp3 and ogg, which is a subset.
- Limit: 30 seconds of audio per REST request. Longer audio needs the Batch API, which this project does not use. The 5 MB upload cap in section 10 stays.
- Response fields: `request_id`, `transcript`, `language_code`, `language_probability`.
- Errors: 400 for bad input, 403 for a bad key, 429 and 503 are retryable.

### Bulbul text to speech (Q2)
- Model ID `bulbul:v4-flash`. Set `model` explicitly, because the API default is `bulbul:v3`.
- Endpoint `POST https://api.sarvam.ai/text-to-speech`, JSON, header `api-subscription-key`.
- Python SDK: `client.text_to_speech.convert(text=..., language_code=..., model="bulbul:v4-flash", speaker=...)`.
- Speaker IDs for v4 are persona IDs from the voices catalog. Verified examples in the docs: `simran_en_customer`, `ishita_hi_devotional`, and the default `shubh_enhi_ads`. Choose a Hindi and a Tamil persona from the catalog before coding task 6.2.
- Language codes used by the app: `en-IN`, `hi-IN`, `ta-IN`.
- Response is JSON with `request_id` and `audios`, an array of base64 strings. The default format is WAV, set by `output_audio_codec`. The backend decodes the base64 and returns the bytes.
- Limit: 2,500 characters per REST request. Sample rates on REST are 8000 to 48000 Hz. The default is 22050 Hz.

### Open items from this check
- Prism: verified live in phase 5 with one `decisions.create` call (a `choice` question). The app reads `PRISM_ENABLED`, which stays `false` in `.env.example`. Saaras and Bulbul were called live in phase 6 (see "Phase 6 decisions").

### Phase 5 decisions
- Priority: fixed rules set a baseline from deadline and estimate (`rule_priority`). Prism scores every open task without an override in one request, one choice question per task. A top probability below 0.9, a Prism failure, or `PRISM_ENABLED=false` sends those tasks to one Sarvam 105B batch. Each task that used the fallback gets a LogEntry with the reason. Without a Sarvam client, the rules apply and the LogEntry says so. A priority set through `PATCH /tasks/{id}` sets `priority_override` and is never re-scored.
- Planner: candidates are Pending or Planned tasks. Score = priority weight (urgent 40, high 30, medium 20, low 10) + deadline urgency (up to 7) + 1 when the task is Planned. Greedy packing in score order: a task that does not fit moves to tomorrow and the loop continues. Reasons come from one 105B call. If that call fails, rule text is stored instead. Approved plans cannot be regenerated or edited (409).
- Procrastination: `app/agents/monitoring.py` returns flag codes with a `suggestion_key` (`monitor.*`). The frontend maps the key to its i18n string. The English text is the fallback.
- Added to the API surface: `GET /planner/{date}`, `GET /history?from&to&status`. `GET /dashboard` also returns the procrastination flags.

### Open items from this check
- Decided in phase 3: `response_format` on `/v2` is not used. Structured output comes from a JSON-only prompt plus Pydantic validation with one retry. Nothing in the app depends on the `/v2` JSON schema path, so it stays unverified.
- Retries: the SDK built-in retries are off (`request_options={"max_retries": 0}`), so `SarvamClient` applies the only retry policy: 429 and 5xx, 2 retries with 1 s and 2 s delays. Timeouts and connection errors are not retried.
- Phase 1 live check: one `sarvam-105b` chat call passed. `response_format` on `/v2` is still unconfirmed and stays open for task 3.1.

Phase 4 implementation notes:
- Statuses and the transition table (section 5) live in `app/agents/execution.py`. `is_allowed` refuses Planned to Running unless the tool is read-only. Batches have their own table: Awaiting Approval to Approved or Rejected, both by the user.
- Every status change is one `apply_changes` call. The record write checks its expected status, and the LogEntry is a conditional put in the same DynamoDB `transact_write_items` call. The memory repository takes a lock and checks every condition before it writes. A stale change raises `InvalidTransition` (409).
- LogEntry keys are `LOG#<id>#<ts>#<8 hex>`. The random suffix keeps two writes in one clock tick apart. Logs hold statuses, actor and reason, never tool args or output.
- `query_items` strips key attributes, so records carry their own IDs: `task_id` on tasks (added at intake in this phase), `execution_id` and `batch_id` on executions. Tasks also gain `display_position` from `organize_task_list`.
- Records added in this phase: execution (`execution_id`, `task_id`, `tool`, `args`, `status`, `batch_id`, `output`, `error`, `retries`, `created_at`, `updated_at`), batch `BATCH#<id>` (`batch_id`, `status`, `execution_ids`, `created_at`, `updated_at`), and draft `DRAFT#<id>` (`recipient_label`, `subject`, `body`, `status` set to `Draft`).
- `POST /executions` proposes an action for every selected task before it saves anything, so a Sarvam failure leaves no execution behind. Each execution is then created Pending, moved to Planned with a validated tool and args, and then either Failed (unknown tool or bad args), Awaiting Approval (in one batch), or run now (read-only tool).
- Approve moves the batch and its executions together: batch Approved, executions Running. Each tool then runs. Completed is written only with a verified result, in the same transaction as the task becoming Completed. An `OSError` retries with delays of 1, 2 and 4 seconds. Other errors fail at once.
- The .ics checker in `tools/calendar_event.py` parses only what the tool writes: one VEVENT, the required properties, and the DTSTART, DTEND and SUMMARY values. No `icalendar` dependency was added, because design section 2 does not list one. A start time with no offset is read as UTC.
- Path safety: user IDs must be 32 hex characters. File names must match `[a-z0-9][a-z0-9-]{0,99}\.(ics|md)`. The resolved path must sit directly in the user's folder. Names come from the ASCII letters and digits of the title plus 8 random hex characters.
- `OUTPUT_DIR` is resolved from the repo root when it is relative (`Settings.output_root`).
- Execution routes share a limit of 30 per minute per user (`execution_user_limit`). `POST /executions` also counts against the Sarvam limit.
- Approval runs tools inside the HTTP request. A batch of 5 with retries can take up to about 35 seconds. Move this to a background worker if batches grow.
- Not in this phase: Prism (Phase 5), a task list endpoint, and any live Sarvam check of the proposal call. The proposal path is covered by mocked tests only.

### Phase 6 decisions
- Task 6.3 recheck: the Saaras and Bulbul details in sections "Saaras speech to text (Q2)" and "Bulbul text to speech (Q2)" were checked again against the API reference pages (`speech-to-text/transcribe` and `text-to-speech/convert`) and the SDK in `sarvamai` 0.1.52. They match. Nothing was changed.
- Speech input is the raw request body. `POST /voice/transcribe` takes the recording as the body, and `Content-Type` gives its format (`audio/webm` with optional parameters, `audio/wav`, `audio/mpeg`, `audio/mp3`, `audio/ogg`). Multipart was not used, so no `python-multipart` dependency was added.
- Size: the declared `Content-Length` is checked first (413 above 5 MB). The streamed bytes are counted as well, so a body without a length header is also capped. Other types return 415. An empty body returns 422.
- Upload handling: the audio stays in memory for that one request and is passed to Saaras as a multipart part. Nothing is written to disk, so there is no upload file to delete. Tests check the error and success paths, and the logs hold no audio.
- Saaras: `saaras:v4`, `mode=transcribe`. `language_code` is left out, so the service detects the language. Retries apply to 429 and 503 only.
- Bulbul: `bulbul:v4-flash`, `output_audio_codec=wav`. Personas: English `simran_en_customer`, Hindi `shubh_hi_customer`, Tamil `nila_ta_customer`. All three are in the docs catalog. Hindi and Tamil were accepted in one live call each.
- Summary text: built from the stored plan for today (UTC date), with no model call. Only the profile's `lang_voice` is spoken. If it is missing or unknown, English is used. The text stops at 2,500 characters, dropping trailing items. The Hindi and Tamil wording is a first draft and needs review by a native speaker.
- Live calls in phase 6: one Saaras transcription and three Bulbul calls (one round trip for English, then Hindi and Tamil speaker checks).
- Not built: the `/settings` endpoint that sets `lang_voice` is not in this phase. Until it exists, the summary speaks English unless the profile is set by other means.

### Phase 7 decisions
- Frontend stack: React 19, Vite, Tailwind v4 (@tailwindcss/vite), TanStack Query for server state, Framer Motion, Recharts. eact-router-dom is added for the route guards, and Vitest with Testing Library and jsdom for component tests. Playwright is used through the browser tool for the phase check, not added as a package.
- Access token is kept in React memory only. A reload asks the user to sign in again. A 401 from the API ends the session and the sign-in page says so.
- API client: rontend/src/api/. Base URL from VITE_API_URL (default http://localhost:8000). The frontend never holds the Sarvam key.
- Added to the API surface, as section 11 lists them: GET /tasks (optional status filter) and GET /settings, PUT /settings (UI language, voice language, theme, daily minutes). PUT /settings merges into the profile record and never returns the email or password hash.
- CORS: the backend allows only FRONTEND_ORIGIN (section 12). X-Request-ID is exposed to the browser.
- Approval gate: approval is per batch. The UI approves or rejects the whole batch by its ID, as in section 7.
- Voice: recording stops at 30 seconds (Saaras REST limit). Only WebM, WAV, MP3 and OGG are sent. Browsers that record only MP4 (some iOS versions) get the backend's 415 message.
- i18n: English is the source of keys. Hindi and Tamil strings are first drafts and need review by a native speaker.
- Browser check (phase 7 review): run on the built app against the backend without a Sarvam client. Desktop and 360 px were checked for every page. No page scrolls sideways at 360 px. Voice recording and the approval flow with a live proposal were not checked in the browser, because they need the microphone or live Sarvam calls.

### Phase 8 decisions
- Demo test: rontend/e2e/demo.e2e.ts (Playwright 1.66, Chromium 1260) stubs every API route in the browser and walks requirements section 6 through the real UI: intake, plan approval, batch approval, tool outputs, and the spoken summary. It needs no backend and no Sarvam key. Vitest does not pick it up, because the file name ends in .e2e.ts.
- Playwright is the only dependency added in this phase, because section 2 names it for the one demo E2E.
- Goal breakdown has an API route but no frontend control yet.
- SARVAM_CONVERSATION_MODEL is read into settings but no call uses it. Short replies use the chat model. Section 3 is kept as the target, not the state of the code.
- Documentation: README.md, docs/architecture.md, docs/demo-script.md, docs/deployment.md (not deployed, cost estimate not yet priced, teardown command), docs/security-review.md.
