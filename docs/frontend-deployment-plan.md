# Frontend deployment plan: S3 + CloudFront (for approval)

Nothing in this plan has been deployed. Each AWS change below needs your approval before it runs.

## 1. Build inputs

- `frontend/.env.production` sets `VITE_API_BASE_URL` to the deployed API. The URL is public, and no secret is in any `VITE_` variable.
- `npm run build` runs `tsc --noEmit` and `vite build`. The last build passed.
- Checks on the built `dist/`:
  - The API URL is present. The `localhost` fallback is absent.
  - No source maps.
  - No Sarvam key shape, AWS access key, AWS account ID, or private key block in any `.js`, `.html` or `.css` file.

## 2. Proposed AWS resources (CDK, new stack `TaskPilotFrontend`)

| Resource | Setting | Why |
|---|---|---|
| S3 bucket | Block all public access, SSE-S3 encryption, no website hosting | The bucket is reachable only through CloudFront |
| CloudFront origin access control | Signs requests from CloudFront to the bucket | Stops direct bucket reads |
| CloudFront distribution | HTTPS only (redirect HTTP), default root `index.html`, TLS 1.2 minimum | Required HTTPS delivery |
| Custom error responses | 403 and 404 return `/index.html` with status 200 | Lets `/dashboard` reload work on the single-page app |
| Price class | `PriceClass_200` (includes India edge locations) | Indian users are served from the nearest edge |
| Deployment | CDK `BucketDeployment` of `frontend/dist` | Uploads the build with cache headers, and invalidates the distribution |

No Route 53 record or certificate is proposed. The distribution uses its `cloudfront.net` domain. A custom domain can be added later.

## 3. Required backend change (CORS)

The browser will call the API from the CloudFront origin, so the API must allow that origin:

- HTTP API `corsPreflight.allowOrigins` must include the CloudFront origin.
- Lambda `FRONTEND_ORIGIN` must be the same origin. The app checks it for CORS responses.

This changes `TaskPilotDemo`, which is the existing stack. It means a redeploy of that stack with a new `frontendOrigin` context value. The change is small, but it modifies a deployed stack, so it needs its own approval.

Order:
1. Deploy `TaskPilotFrontend` and read its CloudFront domain.
2. Redeploy `TaskPilotDemo` with `-c frontendOrigin=https://<that domain>`.
3. Upload the frontend build and invalidate the distribution.

Step 2 needs the origin from step 1, so the stacks are deployed in that order.

## 4. Caching

| Object | `Cache-Control` | Reason |
|---|---|---|
| `assets/*` (content-hashed JS and CSS) | `public, max-age=31536000, immutable` | Names change on every build |
| `index.html` | `no-cache` | Points at the current hashed assets |
| Everything else | `public, max-age=3600` | Icons and other static files |

Invalidation on each deploy covers `/*`. The first 1,000 invalidation paths each month are free (not verified in this session).

## 5. Cost estimate for the $5 budget

List prices read from the AWS Price List API on 2026-12-26.

| Item | Price used | Demo assumption | Monthly |
|---|---|---|---|
| CloudFront HTTPS requests, India | $0.012 per 10,000 | 100,000 requests | $0.12 |
| CloudFront data out, India, first 10 TB | $0.109 per GB | 2.5 GB (5,000 first visits at about 0.5 MB) | $0.27 |
| S3 storage | Not read from the Price List this session | About 1 MB stored | Negligible |
| **Frontend total** | | | **about $0.40** |

Backend, from the earlier estimate: about $0.25 quiet and $1.45 busy. Combined: about $0.65 quiet and $1.85 busy, under the $5 budget. Free-tier allowances are not included, so these figures are upper bounds.

These figures cover AWS only. Sarvam usage is billed separately.

## 6. Verification after deployment

- `GET /` and `GET /dashboard` through CloudFront return the app (the second goes through the 404 fallback).
- Sign in from the CloudFront origin. This is the test that proves CORS works.
- Sign-in response headers include the CloudFront origin in `Access-Control-Allow-Origin`.
- Hashed assets return `immutable`. `index.html` returns `no-cache`.
- The Playwright quality suite runs against the deployed URL.

## 7. Open items before deployment

- Hindi and Tamil copy for the new strings is English for now. A native speaker should review it.
- The landing page sample card uses English text in all languages.
- ESLint is not installed. `typescript-eslint` does not support TypeScript 7 yet, and TypeScript is not downgraded for it.
- Usage is not shown in the app, because the backend has no usage endpoint.
