import { describe, expect, it } from "vitest";
import type { Task } from "../api/types";
import { localDate, nextTask } from "./nextTask";

function task(overrides: Partial<Task> & { task_id: string }): Task {
  return {
    title: `Task ${overrides.task_id}`,
    description: "",
    status: "Pending",
    priority: "medium",
    priority_override: false,
    deadline: null,
    estimated_minutes: 30,
    postpone_count: 0,
    created_at: "2026-12-01T09:00:00Z",
    updated_at: "2026-12-01T09:00:00Z",
    ...overrides,
  };
}

const TODAY = "2026-12-26";

describe("nextTask", () => {
  it("returns null when there are no tasks", () => {
    expect(nextTask([], TODAY)).toBeNull();
  });

  it("ignores completed and failed tasks", () => {
    const tasks = [
      task({ task_id: "a", status: "Completed", priority: "urgent" }),
      task({ task_id: "b", status: "Failed", priority: "urgent" }),
    ];
    expect(nextTask(tasks, TODAY)).toBeNull();
  });

  it("puts overdue tasks before everything else", () => {
    const tasks = [
      task({ task_id: "urgent-later", priority: "urgent", deadline: "2027-01-10" }),
      task({ task_id: "overdue-low", priority: "low", deadline: "2026-12-20" }),
    ];
    expect(nextTask(tasks, TODAY)?.task_id).toBe("overdue-low");
  });

  it("orders by priority when nothing is overdue", () => {
    const tasks = [
      task({ task_id: "low", priority: "low" }),
      task({ task_id: "high", priority: "high" }),
      task({ task_id: "urgent", priority: "urgent" }),
    ];
    expect(nextTask(tasks, TODAY)?.task_id).toBe("urgent");
  });

  it("breaks priority ties by the nearest deadline, with no deadline last", () => {
    const tasks = [
      task({ task_id: "none", priority: "high", deadline: null }),
      task({ task_id: "later", priority: "high", deadline: "2027-02-01" }),
      task({ task_id: "sooner", priority: "high", deadline: "2027-01-05" }),
    ];
    expect(nextTask(tasks, TODAY)?.task_id).toBe("sooner");
  });

  it("does not mutate the input array", () => {
    const tasks = [task({ task_id: "b", priority: "low" }), task({ task_id: "a", priority: "urgent" })];
    nextTask(tasks, TODAY);
    expect(tasks.map((item) => item.task_id)).toEqual(["b", "a"]);
  });
});

describe("localDate", () => {
  it("formats the local calendar date as YYYY-MM-DD", () => {
    expect(localDate(new Date(2026, 0, 5, 23, 30))).toBe("2026-01-05");
  });
});
