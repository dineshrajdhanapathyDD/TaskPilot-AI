import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page, type Route } from "@playwright/test";

// Quality checks: accessibility (axe, WCAG 2.x A and AA), responsive layout (no sideways
// scrolling), and the signed-in dashboard's next-task panel. The API is stubbed in the browser,
// so these tests need no backend and no Sarvam key.

const API_ORIGIN = /^http:\/\/localhost:8000\//;
const APP_ORIGIN = "http://localhost:4173";
const CORS_HEADERS = {
  "Access-Control-Allow-Origin": APP_ORIGIN,
  "Access-Control-Allow-Headers": "Authorization, Content-Type",
  "Access-Control-Allow-Methods": "GET, POST, PUT, PATCH",
  "Access-Control-Expose-Headers": "X-Request-ID",
};
const VIEWPORTS = [
  { name: "phone", width: 360, height: 740 },
  { name: "tablet", width: 768, height: 1024 },
  { name: "desktop", width: 1280, height: 800 },
];
const WCAG_TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"];

const TASKS = [
  {
    task_id: "task-1",
    goal_id: "goal-1",
    title: "Prepare for my AWS exam",
    description: "",
    status: "Pending",
    priority: "high",
    priority_override: false,
    deadline: null,
    estimated_minutes: 120,
    postpone_count: 0,
    created_at: "2026-12-25T08:00:00+00:00",
    updated_at: "2026-12-25T08:00:00+00:00",
  },
  {
    task_id: "task-2",
    goal_id: "goal-1",
    title: "Write my project documentation",
    description: "",
    status: "Pending",
    priority: "medium",
    priority_override: false,
    deadline: null,
    estimated_minutes: 90,
    postpone_count: 0,
    created_at: "2026-12-25T08:00:00+00:00",
    updated_at: "2026-12-25T08:00:00+00:00",
  },
];

const DASHBOARD = {
  totals: { total: 2, completed: 0, pending: 2, overdue: 0, active_executions: 0 },
  weekly_progress: [],
  flags: [],
  recent_executions: [],
};

async function stubApi(page: Page): Promise<void> {
  await page.route(API_ORIGIN, async (route: Route) => {
    const request = route.request();
    const { pathname } = new URL(request.url());
    if (request.method() === "OPTIONS") {
      await route.fulfill({ status: 204, headers: CORS_HEADERS });
      return;
    }
    const reply = (body: unknown, status = 200) =>
      route.fulfill({
        status,
        headers: { ...CORS_HEADERS, "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
    if (request.method() === "POST" && pathname === "/auth/login") {
      return reply({ access_token: "test-token", token_type: "bearer", expires_in: 900 });
    }
    if (request.method() === "GET" && pathname === "/settings") {
      return reply({ lang_ui: "en", lang_voice: "en", theme: "system", daily_minutes: 240 });
    }
    if (request.method() === "GET" && pathname === "/dashboard") {
      return reply(DASHBOARD);
    }
    if (request.method() === "GET" && pathname === "/tasks") {
      return reply({ tasks: TASKS });
    }
    return reply({ error: { code: "not_stubbed", message: `No stub for ${pathname}` } }, 404);
  });
}

async function expectNoSeriousAxeViolations(page: Page, label: string): Promise<void> {
  const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();
  const serious = results.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
  const summary = serious.map((v) => `${v.id} (${v.impact}): ${v.nodes.length} node(s)`);
  expect(summary, `${label} has serious or critical accessibility violations`).toEqual([]);
}

async function expectNoSidewaysScroll(page: Page, label: string): Promise<void> {
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow, `${label} scrolls sideways by ${overflow}px`).toBeLessThanOrEqual(0);
}

for (const viewport of VIEWPORTS) {
  test(`public pages are accessible and fit the ${viewport.name} width`, async ({ page }) => {
    await page.setViewportSize({ width: viewport.width, height: viewport.height });
    for (const path of ["/", "/login", "/register"]) {
      await page.goto(path);
      await page.waitForLoadState("networkidle");
      await expectNoSidewaysScroll(page, `${path} at ${viewport.name}`);
      await expectNoSeriousAxeViolations(page, `${path} at ${viewport.name}`);
      await page.screenshot({
        path: `test-results/screenshots/${viewport.name}${path === "/" ? "-landing" : path.replace("/", "-")}.png`,
        fullPage: true,
      });
    }
  });
}

test("signed-in dashboard shows the next task and passes checks on phone and desktop", async ({ page }) => {
  await stubApi(page);
  for (const viewport of [VIEWPORTS[0], VIEWPORTS[2]]) {
    await page.setViewportSize({ width: viewport.width, height: viewport.height });
    await page.goto("/login");
    await page.getByLabel(/email/i).fill("reviewer@example.com");
    await page.getByLabel(/password/i).fill("a-long-test-password");
    await page.getByRole("button", { name: /sign in/i }).click();
    await expect(page).toHaveURL(/\/dashboard$/);

    const panel = page.getByRole("region", { name: "Do this next" });
    await expect(panel).toBeVisible();
    await expect(panel.getByText("Prepare for my AWS exam")).toBeVisible();

    await expectNoSidewaysScroll(page, `dashboard at ${viewport.name}`);
    await expectNoSeriousAxeViolations(page, `dashboard at ${viewport.name}`);
    await page.screenshot({ path: `test-results/screenshots/${viewport.name}-dashboard.png`, fullPage: true });

  }
});
