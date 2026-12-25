# Security review

Final review for phase 8 (task 8.5). Each item lists what was checked and the evidence. Checks
were run against the repository at the phase 8 commit.

## Checklist

| Area | Requirement | Result | Evidence |
|---|---|---|---|
| Sarvam key | Read from env or `.env` on the server only (R12.1) | Pass | No occurrence of the key value in tracked files, the working-tree docs, or `frontend/dist`. `frontend/src` has no reference to `SARVAM`. Key is read in `config.py` and registered with the log redactor. |
| Secrets in repo | No real credentials committed | Pass | `.env` is untracked. Only `backend/.env.example` is tracked, with empty values. No 12-digit account-ID pattern in tracked files or the new docs. |
| Passwords | bcrypt, never stored or logged in plain text (R1.1) | Pass | `security.py` (bcrypt, 72-byte limit). `tests/test_auth.py`. |
| Tokens | Short-lived JWT, required secret outside tests (R1.2) | Pass | Access token default 15 minutes, range 1 to 60 (`JWT_ACCESS_MINUTES`). Startup fails without a secret of 32 characters or more outside `APP_ENV=test`. `tests/test_config.py`. |
| Browser token | Not in storage | Pass | `frontend/src/auth/index.tsx` keeps the token in React state. No `localStorage`, `sessionStorage`, or cookie use in `frontend/src`. |
| Access control | Other users' records return 404 (R1.3) | Pass | `tests/test_authorization.py`, `tests/test_execution_api.py`, `tests/test_tasks_api.py`. |
| Login limits | Per IP and per email (R1.4) | Pass | `@limiter.limit("5/minute")` on login and a per-email counter with the same limit. Both return 429 `rate_limited`. |
| Sarvam and execution limits | 20 Sarvam calls and 30 execution calls per minute per user (R12.3) | Pass | `sarvam_user` covers intake, breakdown, planner generation, voice, and proposals. `execution_user` covers batch approve and reject. |
| Input schemas | Unknown fields rejected (R12.2) | Pass | 24 request and model classes set `extra="forbid"`. The other `extra=` uses are logging fields and Settings env loading. |
| Intake size | 2,000 characters maximum (R2.1) | Pass | `MAX_TEXT_FIELD` in `agents/intent.py`. |
| Audio upload | Type and size checked before Saaras, nothing kept on disk (R2.3, R12.4) | Pass | 415 for other types, 413 above 5 MB by declared or streamed length, 422 for an empty body. `api/voice.py` writes nothing to disk. `tests/test_voice_api.py`. |
| Audio logs | No audio in logs | Pass | Voice code logs status and latency only. Phase 6 check of the logs found no audio. |
| Tool paths | Writes only inside `data/outputs/<user_id>/`, traversal rejected (R12.5) | Pass | User ID must be 32 hex characters. File names match a whitelist. The resolved path must sit directly in the user folder. `tests/test_tool_paths.py` covers `../` and absolute paths. |
| Approval gate | Approval covers one batch, no reuse (R6.3) | Pass | Batch isolation tests in `tests/test_execution_api.py`. Rejected batches move to Failed and are not retried. |
| Model output | Only registered tools with valid args can run (R5.3) | Pass | `tools/registry.py` validates the name and args before anything runs. Unknown tools are rejected and logged. |
| Logs | No key, no full audio, no tool args or outputs in logs (R13.1) | Pass | Redaction filter in `logging_setup.py`. `tests/test_logging.py`. Execution logs hold statuses and actors only. |
| Errors | One JSON shape with request ID (R13.2) | Pass | `errors.py`, `middleware.py`, `tests/test_errors.py`. |
| CORS | Only `FRONTEND_ORIGIN` may call the API | Pass | `main.py` sets `allow_origins` to the one configured origin. `tests/test_cors.py`. |
| Dependencies, npm | No known vulnerabilities | Pass | `npm audit` and `npm audit --omit=dev`: 0 vulnerabilities. |
| Dependencies, Python | Installed set is consistent | Pass | `pip check` reports no broken requirements. `pip-audit` was not run. It is not installed. |

## Open items

- Login rate-limit counters and the Sarvam and execution counters live in process memory. They
  reset on restart and are not shared between instances. Move them to a shared store (for example,
  API Gateway usage plans) before running more than one instance.
- Registration returns 409 for a registered email. That reveals whether an address has an account.
  This is a known trade-off in design section 4.
- Access tokens last 15 minutes and there is no refresh token. Users sign in again after expiry.
- Phase 7 saw one intake call return an empty model reply, which the backend answered with 502.
  It has not been reproduced. Check the cause before the first deployment.
- `SARVAM_CONVERSATION_MODEL` is read into settings, but no code calls it.
- The Python dependency audit (`pip-audit`) was not run.
- The Hindi and Tamil strings have not had a native-speaker review.
