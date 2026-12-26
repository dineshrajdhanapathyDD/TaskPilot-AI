# TaskPilot AI: Implementation Tasks

Each phase ends with: tests run, Sarvam integration checked against a real call where a key is available, frontend checked in a browser, security review of the changes, and docs updated. Stop after each phase for review before starting the next.

Status key: [ ] not started, [x] done.

## Phase 0: Spec and setup
- [x] 0.1 Confirm defaults (FastAPI, DynamoDB, .ics and Markdown files, email/JWT auth, React stack, English/Hindi/Tamil).
- [x] 0.2 Write requirements.md, design.md, tasks.md.
- [x] 0.3 Confirm Sarvam Prism decisions request format (Q1) and Saaras/Bulbul model IDs and audio formats (Q2) from docs. Record results in design.md.
- [x] 0.4 Create `backend/` and `frontend/` skeletons with `.env.example`, `pyproject.toml`, `package.json`. Extend `.gitignore` for `node_modules`, `data/`, `__pycache__`.
- [x] 0.5 Phase 0 review: confirm skeleton runs (`uvicorn` health check, `vite` dev page).

## Phase 1: Backend core and Sarvam client
- [x] 1.1 Settings with pydantic-settings. Required JWT secret outside tests. Sarvam key read from env only (R12.1).
- [x] 1.2 Error model and handler, request ID middleware, structured logging (R13.1, R13.2).
- [x] 1.3 `SarvamClient` wrapping `sarvamai`: chat completions, retry with backoff for 429/5xx, logging without secrets (R13.1).
- [x] 1.4 Live smoke test for chat call, marked `live`.
- [x] 1.5 Unit tests for client retry and log redaction.

## Phase 2: Auth and storage
- [x] 2.1 Repository interface and in-memory implementation.
- [x] 2.2 DynamoDB implementation with single-table keys, GSI1, and conditional email write (section 4).
- [x] 2.3 Register and login with bcrypt and JWT. Rate limit login (R1.1, R1.2, R1.4, R12.3).
- [x] 2.4 Authorization checks so users only reach their own records (R1.3). Tests for cross-user access returning 404.
- [x] 2.5 Phase 2 review: security check on auth, run tests.

## Phase 3: Task intake and breakdown
- [x] 3.1 Intake schema and 105B prompt returning structured tasks. One retry on schema failure, then error with nothing saved (R2.2, R2.5).
- [x] 3.2 `POST /intake/text` returns draft, `POST /intake/save` stores goal and tasks (R2.4).
- [x] 3.3 Goal breakdown endpoint with 3 to 10 subtasks and estimates (R3.1, R3.2).
- [x] 3.4 Integration test with mocked Sarvam HTTP fixtures for intake and breakdown.
- [x] 3.5 Phase 3 review: run tests, one real intake call with the demo sentence, check output.

## Phase 4: Agent execution engine and tools
- [x] 4.1 Execution state machine with allowed-transition table and transactional logging (R5.2, R5.8).
- [x] 4.2 Tool registry with Pydantic args and `requires_approval` (R5.3).
- [x] 4.3 Tool `create_calendar_event` writing .ics, verified by parsing (R5.4, R5.7).
- [x] 4.4 Tool `generate_document` writing Markdown, verified by file check (R5.4, R5.7).
- [x] 4.5 Tool `organize_task_list` with bulk-change approval and re-read verification (R5.4, R5.5).
- [x] 4.6 Tool `draft_message` storing drafts only, never sending (R5.4).
- [x] 4.7 Path safety for all tool file outputs (R12.5). Tests with `../` and absolute path inputs.
- [x] 4.8 Execution engine: select next, propose action, approval gate per batch, retry for recoverable errors (R5.6, R6.1 to R6.3).
- [x] 4.9 Execution endpoints with batch approve and reject (section 11).
- [x] 4.10 Unit tests for every allowed and disallowed transition. Integration test: approve batch, tool runs, status Completed only after verification.
- [x] 4.11 Phase 4 review: security review of tool paths and approval checks.

## Phase 5: Planner, priority, procrastination
- [x] 5.1 Priority scoring rules and manual override that is never overwritten (R4.1, R4.3).
- [x] 5.2 Prism decisions call behind `PRISM_ENABLED`, fallback to 105B with a log entry (R4.2). Implement only after 0.3 confirms the format.
- [x] 5.3 Deterministic planner packing within `daily_minutes` (R7.1, R7.2).
- [x] 5.4 Plan generate, edit, and approve endpoints. Approval sets status and `approved_at` (R7.3, R7.4).
- [x] 5.5 Procrastination rules and suggestion strings (R8.1 to R8.4). Unit tests for each threshold.
- [x] 5.6 Dashboard metrics endpoint (R10.1). History endpoint with filters (R10.2).
- [x] 5.7 Phase 5 review: run tests, check planner output against the demo scenario.

## Phase 6: Voice
- [x] 6.1 `POST /voice/transcribe` with MIME and size validation, Saaras call, deletion of upload in all paths (R2.3, R12.4).
- [x] 6.2 `POST /voice/summary` with Bulbul, language from user setting, no audio in other languages (R9.1 to R9.3).
- [x] 6.3 Confirm Saaras and Bulbul formats and IDs from docs (Q2) before coding if not done in 0.3.
- [x] 6.4 Live smoke tests for transcription and TTS, marked `live`.
- [x] 6.5 Phase 6 review: check uploads are deleted, check logs contain no audio.

## Phase 7: Frontend
- [x] 7.1 Vite app with Tailwind, typed API client, i18n files for en, hi, ta, theme provider (R11.2, NFR3).
- [x] 7.2 Auth pages, route guards, token handling in memory or secure storage. No Sarvam key in frontend (R12.1).
- [x] 7.3 Landing page and responsive shell (NFR2).
- [x] 7.4 AI Command Center: text input, MediaRecorder voice input, review-before-save list (R2.1, R2.3, R2.4).
- [x] 7.5 Approval gate UI with tool, plain-language args, expected output, approve and reject (R6.1).
- [x] 7.6 Agent Activity page showing live status with the six statuses (R5.2).
- [x] 7.7 Dashboard with metrics and Recharts weekly progress (R10.1).
- [x] 7.8 My Tasks page with overrides and postpone action.
- [x] 7.9 Planner page: generate, edit, approve (R7.3, R7.4).
- [x] 7.10 History page with filters (R10.2).
- [x] 7.11 Settings page: UI language, voice language, theme (R11.1, R11.2).
- [x] 7.12 Voice summary playback button (R9.2).
- [x] 7.13 Component tests for approval gate and status display.
- [x] 7.14 Phase 7 review: run the app in a browser, check each page, check responsive layout at 360 px.

## Phase 8: Demo and documentation
- [x] 8.1 Playwright test for the demo scenario with backend mocked (section 6 of requirements).
- [x] 8.2 README: install steps, env setup, run commands, tests.
- [x] 8.3 `docs/architecture.md` with the diagram.
- [x] 8.4 Demo script and deployment guide, including cost estimate and teardown command.
- [x] 8.5 Final review: full test run, security checklist, docs match code.

## Phase 9: Deployment (only after approval)
- [x] 9.1 Ask for region, monthly cost ceiling, and deployment target. Region ap-south-1, ceiling $5/month, target Lambda behind HTTP API. Mumbai bootstrapped with approval.
- [x] 9.2 CDK stack (infra/, TypeScript) for HTTP API, Lambda, DynamoDB, CloudWatch. `cdk diff` shows 12 new resources and no changes to existing stacks. Not deployed.
- [ ] 9.3 Deploy after approval. Verify with read calls and a health check. Report results.
