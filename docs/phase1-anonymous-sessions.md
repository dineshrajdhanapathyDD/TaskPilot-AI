# TaskPilot AI Phase 1 - Anonymous Sessions

## API contract

Every demo data request requires:

```text
X-Demo-Session: 123e4567-e89b-42d3-a456-426614174000
```

The header must be a canonical UUID v4. Missing or malformed values return HTTP 400:

```json
{
  "error": {
    "code": "bad_request",
    "message": "A valid X-Demo-Session UUID v4 header is required.",
    "request_id": "<request-id>"
  }
}
```

Valid sessions map to the DynamoDB partition `USER#demo-<uuid>`. The partition is derived only
from the header and is never supplied as a client user ID.

`POST /auth/register` and `POST /auth/login` return HTTP 410 with the consistent response:

```json
{
  "error": {
    "code": "gone",
    "message": "Account authentication is unavailable in the demo version.",
    "request_id": null
  }
}
```

`POST /voice/transcribe` remains available and requires `X-Demo-Session`.

## Session lifecycle

- The browser creates one cryptographically secure UUID v4 on first visit.
- The UUID is stored under `taskpilot.demoSession` in localStorage.
- Every applicable API request sends `X-Demo-Session`.
- The backend writes a `DEMO_SESSION` marker in the session partition on each valid demo
  request and sets `expires_at` to seven days after that activity.
- Repository writes for demo partitions also set `expires_at` to seven days after the write.
- This policy documents idle expiry and is ready for DynamoDB TTL. TTL is not enabled by this
  implementation.

## Isolation

Task, goal, plan, execution, dashboard, history, settings, and tool-output routes derive their
repository partition from the validated demo session. A session cannot read or write another
session's records. Tool output folders are also restricted to strict account or demo-session IDs.
Existing email/password records and account partitions are not migrated or rewritten.

## Validation

Phase 1 local validation covers:

- UUID header validation and 400 responses.
- Auth endpoint 410 responses.
- Cross-session task read and update isolation.
- Plan, execution, dashboard, history, and settings isolation.
- Frontend session creation/persistence and request headers.
- No frontend Authorization bearer header.
- Mocked Sarvam and local in-memory repository infrastructure.

Live Sarvam calls, AWS deployments, DynamoDB TTL changes, S3 bucket creation, live Reorder
batches, and live budget changes were not performed.
