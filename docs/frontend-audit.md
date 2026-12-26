# Frontend audit: TaskPilot AI

Audited 2026-12-26 before any change. Baseline results are listed at the end.

## Stack and versions

| Area | Current |
|---|---|
| Framework | React 19.3, React DOM 19.3, TypeScript 7.1 |
| Build | Vite 8.4, `@vitejs/plugin-react` 6.4 |
| Styling | Tailwind CSS 4.3 through `@tailwindcss/vite`. No component library. |
| Routing | React Router 7.18 (`BrowserRouter`) |
| Server state | TanStack Query 5.108 |
| Motion and charts | Framer Motion 15, Recharts 3.11 |
| Tests | Vitest 5.1 with jsdom and Testing Library (2 files, 13 tests) |
| E2E | Playwright 1.66 (one demo test, API stubbed in the browser) |
| Lint | None configured |

## Structure

- `src/App.tsx` defines the routes. Public: `/`, `/login`, `/register`. Protected by `RequireAuth`: dashboard, command center, tasks, activity, planner, history, settings. Unknown paths redirect to `/`.
- Pages: 11 files in `src/pages`. Shared components: `AppShell` (side navigation on desktop, top bar on phones), `ApprovalGate`, `VoiceRecorder`, `VoiceSummaryButton`, `StatusBadge`, `ErrorBanner`, `FadeIn`.
- i18n: English, Hindi and Tamil message files with a typed key lookup.
- Theme: light, dark or follow-system, applied from the saved user setting.

## Authentication

- Access token held in React state only. No `localStorage`, no cookie. A reload asks the user to sign in again. This is deliberate, and it limits exposure to XSS.
- A 401 from a signed-in request clears the session and sends the user to sign-in with a message.
- Sign-out clears the TanStack Query cache, so one user's data is not shown to the next.

## API client and configuration

- `src/api/client.ts` reads `import.meta.env.VITE_API_URL`, with a fallback of `http://localhost:8000`.
- **Mismatch:** the target variable is `VITE_API_BASE_URL`. Nothing sets `VITE_API_URL`, so a production build would call localhost. Must change.
- The Playwright demo test stubs requests to `http://localhost:8000/`. Its build must keep that origin after the rename.
- Endpoint functions in `src/api/endpoints.ts` map to backend routes in `backend/app/api/*.py`. Every frontend call I checked has a matching route. Backend routes not used by the frontend: `POST /goals/{id}/breakdown`.
- No Sarvam key, JWT secret or AWS credential appears in `src`. Checked with a text search.

## Usage information

- The backend has no usage endpoint. Sarvam usage is written to DynamoDB and read with a script (`backend/scripts/sarvam_usage_report.py`).
- The spec asks for usage "where supported by the backend". It is not supported in the API, so the UI will not show usage. Adding an endpoint would need a backend change and an admin check, which is outside this task.

## Design audit

- Accent colour is Tailwind indigo (18 uses). Neutrals are default slate. This is the stock look of a generic SaaS template.
- Cards use `rounded-2xl` with `shadow-sm` on every panel (16 uses for the radius). The same radius and shadow applies to every level of the hierarchy.
- The landing page is a headline, two buttons and three equal feature cards. Nothing on it says what TaskPilot does that a to-do list does not.
- The dashboard shows five stat cards, a weekly bar chart, flags and recent executions. There is no answer to "what do I do next?"
- Font: the Tailwind default sans stack. Fine for readability, nothing that identifies the product.
- Dark mode exists and follows the system setting. Light and dark use the same accent.
- Motion: `FadeIn` on each page. Reduced-motion handling not confirmed; to check.

## Bundle

- `vite build` produces one JavaScript chunk of about 940 kB (minified). Recharts and all pages load up front.
- The build warns about chunk size. No route-level code splitting.

## Accessibility (to verify, not yet measured)

- Skip link and `aria-current` on navigation exist (`NavLink` and `#main`).
- Charts have `role="img"` with a label. Their data is not available as text.
- Focus styles: not audited.
- Colour contrast: not measured. Muted text (`text-slate-600` on white) needs a check.

## Deployment readiness

- `vite build` outputs to `dist/` with hashed asset names, which suits long-lived caching.
- No SPA fallback exists yet. CloudFront needs an error response that returns `/index.html` for paths such as `/dashboard`.
- Deployed API origin is not allowed by CORS yet. Both the HTTP API and the Lambda allow only `http://localhost:5173`. The CloudFront origin must be added, which needs a backend stack change.

## Baseline results (before changes)

| Check | Result |
|---|---|
| `tsc --noEmit` | Pass |
| `vitest run` | 2 files, 13 tests passed |
| `vite build` | Pass, with the chunk-size warning above |
| ESLint | Not configured |
| Playwright e2e | Not run in this audit |

## Skills used

| Source | Decision |
|---|---|
| anthropics/skills, `frontend-design` | Applied as design guidance. Avoids the generic defaults listed in the skill. No package. |
| vercel-labs/agent-skills, `react-best-practices` | Applied the rules that fit this app: route-level lazy loading (`bundle-dynamic-imports`), no components defined inside components, ternaries for conditional render. |
| vercel-labs/agent-skills, `web-design-guidelines` | Applied as a review checklist. The rule file it points to is pinned to a commit. |
| anthropics/skills, `webapp-testing` | Not used as written. It assumes Python Playwright. This project uses `@playwright/test`. |
| shadcn/ui | Not adopted. It would add Radix primitives and generated component code to a project that already has its own components. Based on its directory summary; its SKILL.md was not read. |
| Pre-deploy review | Not found in the directory listing I could read. Not used. |

## Results after changes (2026-12-26)

| Check | Result |
|---|---|
| `tsc --noEmit` | Pass |
| `vitest run` | 3 files, 20 tests passed (7 new for next-task logic) |
| `vite build` (production) | Pass. Main chunk 500 kB (157 kB gzipped). Dashboard chunk 418 kB (118 kB gzipped), loaded only on that page. |
| Bundle scan | API URL present, no `localhost` fallback, no source maps, no secret-shaped strings |
| Playwright (`npx playwright test`) | 5 passed: demo flow, public pages at 360, 768 and 1280 px (axe, WCAG 2.x A/AA, no sideways scroll), signed-in dashboard (axe, no sideways scroll, next-task panel) |
| ESLint | Not installed. `typescript-eslint` refuses TypeScript 7 (see deployment plan, section 7). |
