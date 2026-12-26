import type { Priority, Task } from "../api/types";

const PRIORITY_RANK: Record<Priority, number> = { urgent: 0, high: 1, medium: 2, low: 3 };
const CLOSED_STATUSES = new Set(["Completed", "Failed"]);

/**
 * The one task to work on next. Overdue tasks come first, then by priority, then by the
 * nearest deadline (tasks with no deadline last), then by the order they were created.
 * `today` is a local date as YYYY-MM-DD. Returns null when nothing is open.
 */
export function nextTask(tasks: Task[], today: string): Task | null {
  const open = tasks.filter((task) => !CLOSED_STATUSES.has(task.status));
  if (open.length === 0) {
    return null;
  }
  const rank = (task: Task) => {
    const overdue = task.deadline !== null && task.deadline < today;
    return [overdue ? 0 : 1, PRIORITY_RANK[task.priority]] as const;
  };
  const sorted = [...open].sort((a, b) => {
    const [aOverdue, aPriority] = rank(a);
    const [bOverdue, bPriority] = rank(b);
    if (aOverdue !== bOverdue) return aOverdue - bOverdue;
    if (aPriority !== bPriority) return aPriority - bPriority;
    if (a.deadline !== b.deadline) {
      if (a.deadline === null) return 1;
      if (b.deadline === null) return -1;
      return a.deadline < b.deadline ? -1 : 1;
    }
    return a.created_at < b.created_at ? -1 : a.created_at > b.created_at ? 1 : 0;
  });
  return sorted[0];
}

/** Local calendar date as YYYY-MM-DD, the format deadlines use. */
export function localDate(now: Date = new Date()): string {
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${now.getFullYear()}-${month}-${day}`;
}
