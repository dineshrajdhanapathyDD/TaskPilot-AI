import { expect, test, type Page, type Route } from "@playwright/test";

// Demo acceptance scenario (requirements section 6). The API is stubbed in the browser, so the
// test needs no backend and no Sarvam key. Each stub returns the response shape in design section 11.

const API_ORIGIN = /^http:\/\/localhost:8000\//;
const APP_ORIGIN = "http://localhost:4173";
const DEMO_INPUT =
  "I have three things to finish today: prepare for my AWS exam, write my project documentation and organize my study schedule.";
const PLAN_DATE = /\/planner\/\d{4}-\d{2}-\d{2}$/;

const CORS_HEADERS = {
  "Access-Control-Allow-Origin": APP_ORIGIN,
  "Access-Control-Allow-Headers": "Authorization, Content-Type",
  "Access-Control-Allow-Methods": "GET, POST, PUT, PATCH",
  "Access-Control-Expose-Headers": "X-Request-ID",
};

const DRAFTS = [
  {
    title: "Prepare for my AWS exam",
    description: "Review the exam guide and practice questions.",
    deadline: null,
    estimated_minutes: 120,
  },
  {
    title: "Write my project documentation",
    description: "Cover setup, design and testing.",
    deadline: null,
    estimated_minutes: 90,
  },
  {
    title: "Organize my study schedule",
    description: "Put the study blocks on the calendar.",
    deadline: null,
    estimated_minutes: 30,
  },
];

const SAVED_TASKS = DRAFTS.map((draft, index) => ({
  task_id: `task-${index + 1}`,
  goal_id: "goal-1",
  ...draft,
  status: "Pending",
  priority: "high",
  priority_override: false,
  postpone_count: 0,
  created_at: "2026-12-25T08:00:00+00:00",
  updated_at: "2026-12-25T08:00:00+00:00",
}));

const PLAN = {
  plan_date: "2026-12-25",
  daily_minutes: 240,
  items: [
    { task_id: "task-1", title: DRAFTS[0].title, minutes: 120, reason: "Largest and most urgent item." },
    { task_id: "task-2", title: DRAFTS[1].title, minutes: 90, reason: "Needs the exam notes first." },
  ],
  moved: [{ task_id: "task-3", title: DRAFTS[2].title }],
  status: "Planned",
  approved_at: null,
  created_at: "2026-12-25T08:05:00+00:00",
  updated_at: "2026-12-25T08:05:00+00:00",
};

const PROPOSED = [
  {
    execution_id: "exec-1",
    task_id: "task-1",
    tool: "create_calendar_event",
    status: "Awaiting Approval",
    args: { title: DRAFTS[0].title, start: "2026-12-25T09:00:00+00:00", duration_minutes: 120 },
    output: null,
    error: null,
    retries: 0,
    batch_id: "batch-1",
  },
  {
    execution_id: "exec-2",
    task_id: "task-2",
    tool: "generate_document",
    status: "Awaiting Approval",
    args: { title: "Project documentation outline", sections: ["Setup", "Design", "Testing"] },
    output: null,
    error: null,
    retries: 0,
    batch_id: "batch-1",
  },
  {
    execution_id: "exec-3",
    task_id: "task-3",
    tool: "organize_task_list",
    status: "Awaiting Approval",
    args: { task_ids: ["task-1", "task-2", "task-3"], order: "priority", group_by: "priority" },
    output: null,
    error: null,
    retries: 0,
    batch_id: "batch-1",
  },
];

// Each tool reports its own verified output. The UI shows these, not a generic message.
const COMPLETED = [
  {
    ...PROPOSED[0],
    status: "Completed",
    batch_id: null,
    output: { file_name: "prepare-for-my-aws-exam-1a2b3c4d.ics" },
  },
  {
    ...PROPOSED[1],
    status: "Completed",
    batch_id: null,
    output: { file_name: "project-documentation-outline-5e6f7a8b.md" },
  },
  { ...PROPOSED[2], status: "Completed", batch_id: null, output: { updated: 3 } },
];

/** A valid one-tenth-second silent WAV, enough for the audio element to load. */
function silentWav(): Buffer {
  const dataSize = 1600;
  const buffer = Buffer.alloc(44 + dataSize);
  buffer.write("RIFF", 0);
  buffer.writeUInt32LE(36 + dataSize, 4);
  buffer.write("WAVE", 8);
  buffer.write("fmt ", 12);
  buffer.writeUInt32LE(16, 16);
  buffer.writeUInt16LE(1, 20);
  buffer.writeUInt16LE(1, 22);
  buffer.writeUInt32LE(8000, 24);
  buffer.writeUInt32LE(16000, 28);
  buffer.writeUInt16LE(2, 32);
  buffer.writeUInt16LE(16, 34);
  buffer.write("data", 36);
  buffer.writeUInt32LE(dataSize, 40);
  return buffer;
}

function sendJson(route: Route, status: number, body: unknown): Promise<void> {
  return route.fulfill({
    status,
    contentType: "application/json",
    headers: CORS_HEADERS,
    body: JSON.stringify(body),
  });
}

/** Stubs every API route the demo touches. State changes follow the flow in the scenario. */
async function stubApi(page: Page): Promise<void> {
  let tasks: unknown[] = [];
  let plan: Record<string, unknown> | null = null;
  let executions: unknown[] = [];

  await page.route(API_ORIGIN, async (route) => {
    const request = route.request();
    const { pathname } = new URL(request.url());
    const method = request.method();

    if (method === "OPTIONS") {
      return route.fulfill({ status: 204, headers: CORS_HEADERS });
    }
    if (method === "POST" && pathname === "/auth/login") {
      return sendJson(route, 200, { access_token: "demo-token", token_type: "bearer", expires_in: 900 });
    }
    if (method === "GET" && pathname === "/settings") {
      return sendJson(route, 200, { lang_ui: "en", lang_voice: "en", theme: "light", daily_minutes: 240 });
    }
    if (method === "GET" && pathname === "/dashboard") {
      return sendJson(route, 200, {
        totals: { total: 0, completed: 0, pending: 0, overdue: 0, active_executions: 0 },
        weekly_progress: [],
        recent_executions: [],
        flags: [],
      });
    }
    if (method === "POST" && pathname === "/intake/text") {
      return sendJson(route, 200, { tasks: DRAFTS });
    }
    if (method === "POST" && pathname === "/intake/save") {
      tasks = SAVED_TASKS;
      return sendJson(route, 201, { goal_id: "goal-1", tasks: SAVED_TASKS });
    }
    if (method === "GET" && pathname === "/tasks") {
      return sendJson(route, 200, { tasks });
    }
    if (PLAN_DATE.test(pathname) && method === "GET") {
      if (plan === null) {
        return sendJson(route, 404, { error: { code: "not_found", message: "No plan.", request_id: null } });
      }
      return sendJson(route, 200, plan);
    }
    if (method === "POST" && pathname.startsWith("/planner/") && pathname.endsWith("/generate")) {
      plan = { ...PLAN };
      return sendJson(route, 201, plan);
    }
    if (method === "POST" && pathname.startsWith("/planner/") && pathname.endsWith("/approve")) {
      plan = { ...PLAN, status: "Approved", approved_at: "2026-12-25T08:10:00+00:00" };
      return sendJson(route, 200, plan);
    }
    if (method === "POST" && pathname === "/executions") {
      executions = PROPOSED;
      return sendJson(route, 201, { batch_id: "batch-1", executions: PROPOSED });
    }
    if (method === "GET" && pathname === "/executions") {
      return sendJson(route, 200, { executions });
    }
    if (method === "POST" && pathname === "/executions/batches/batch-1/approve") {
      executions = COMPLETED;
      return sendJson(route, 200, { batch_id: "batch-1", status: "Approved", executions: COMPLETED });
    }
    if (method === "POST" && pathname === "/voice/summary") {
      return route.fulfill({ status: 200, contentType: "audio/wav", headers: CORS_HEADERS, body: silentWav() });
    }
    return sendJson(route, 404, { error: { code: "not_found", message: "Not stubbed.", request_id: null } });
  });
}

test("demo scenario: intake, plan, approval, tool results and spoken summary", async ({ page }) => {
  await stubApi(page);

  // Sign in. The token is kept in memory, so the rest of the flow navigates inside the app.
  await page.goto("/login");
  await page.getByLabel("Email").fill("demo@example.com");
  await page.getByLabel("Password").fill("demo-password-1");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/dashboard$/);

  // Step 1 and 2: Sarvam extracts tasks from the demo sentence. The user reviews, then saves.
  await page.getByRole("link", { name: "Command Center" }).click();
  await page.getByLabel("AI Command Center").fill(DEMO_INPUT);
  await page.getByRole("button", { name: "Find tasks" }).click();
  await expect(page.getByRole("heading", { name: "Review before saving" })).toBeVisible();
  await expect(page.getByLabel("Task title")).toHaveCount(3);
  await page.getByRole("button", { name: "Save goal and tasks" }).click();
  await expect(page.getByRole("status")).toHaveText("Saved 3 tasks. Open My Tasks to see them.");

  // Step 3 and 4: the planner packs the tasks into the day's minutes. The user approves the plan.
  await page.getByRole("link", { name: "Planner" }).click();
  await page.getByRole("button", { name: "Build plan" }).click();
  await expect(page.getByRole("heading", { name: "Scheduled" })).toBeVisible();
  await expect(page.getByText("Total: 210 of 240 minutes")).toBeVisible();
  await page.getByRole("button", { name: "Approve plan" }).click();
  await expect(page.getByText("An approved plan cannot be changed.")).toBeVisible();

  // Step 4 and 5: the agent proposes one action per task. Nothing runs before approval.
  await page.getByRole("link", { name: "Agent Activity" }).click();
  await page.getByRole("button", { name: "Propose next tasks" }).click();
  await expect(page.getByRole("heading", { name: "Approval needed" })).toBeVisible();
  await expect(page.getByText("Batch of 3 actions")).toBeVisible();
  for (const label of ["Create calendar event", "Write a document", "Reorder tasks"]) {
    await expect(page.getByText(label, { exact: true })).toBeVisible();
  }
  await expect(page.getByText("Completed", { exact: true })).toHaveCount(0);

  // Step 5 and 6: after approval each tool runs and reports its output. Each task reads Completed
  // only with that verified result.
  await page.getByRole("button", { name: "Approve", exact: true }).click();
  await expect(page.getByText("Completed", { exact: true })).toHaveCount(3);
  await expect(page.getByText(/Output file: prepare-for-my-aws-exam-.*\.ics/)).toBeVisible();
  await expect(page.getByText(/Output file: project-documentation-outline-.*\.md/)).toBeVisible();

  // Step 7: the summary is requested from the server and plays as audio.
  await page.getByRole("link", { name: "Dashboard" }).click();
  const summaryRequest = page.waitForRequest(
    (request) => request.method() === "POST" && request.url().endsWith("/voice/summary"),
  );
  await page.getByRole("button", { name: "Play summary" }).click();
  await summaryRequest;
  await expect(page.getByLabel("Today's plan, spoken")).toBeVisible();
});
