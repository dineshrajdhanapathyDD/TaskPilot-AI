import { ApiError, request } from "./client";
import type {
  BatchDecisionResponse,
  Dashboard,
  ExecutionStartResponse,
  Execution,
  HistoryResponse,
  IntakeDraftResponse,
  Plan,
  PlanItem,
  SavedGoal,
  Settings,
  Task,
  TaskDraft,
  TokenResponse,
  TranscribeResponse,
  Priority,
} from "./types";

// These functions use the persisted anonymous demo-session header automatically.
export function register(email: string, password: string): Promise<TokenResponse> {
  return request<TokenResponse>("/auth/register", { method: "POST", json: { email, password } });
}

export function login(email: string, password: string): Promise<TokenResponse> {
  return request<TokenResponse>("/auth/login", { method: "POST", json: { email, password } });
}

export function getDashboard(): Promise<Dashboard> {
  return request<Dashboard>("/dashboard");
}

export function listTasks(): Promise<{ tasks: Task[] }> {
  return request<{ tasks: Task[] }>("/tasks");
}

export function patchTask(
  taskId: string,
  change: { priority: Priority } | { postpone: true },
): Promise<Task> {
  return request<Task>(`/tasks/${encodeURIComponent(taskId)}`, {
    method: "PATCH",
    json: change,
  });
}

export function intakeText(text: string): Promise<{ tasks: TaskDraft[] }> {
  return request<IntakeDraftResponse>("/intake/text", { method: "POST", json: { text } });
}

export function intakeSave(
  goalTitle: string,
  rawInput: string,
  tasks: TaskDraft[],
): Promise<SavedGoal> {
  return request<SavedGoal>("/intake/save", {
    method: "POST",
    json: { goal_title: goalTitle, raw_input: rawInput, tasks },
  });
}

export function transcribe(audio: Blob, contentType: string): Promise<TranscribeResponse> {
  return request<TranscribeResponse>("/voice/transcribe", {
    method: "POST",
    body: audio,
    contentType,
  });
}

export function voiceSummary(): Promise<Blob> {
  return request<Blob>("/voice/summary", { method: "POST", accept: "blob" });
}

export function startExecutions(): Promise<ExecutionStartResponse> {
  return request<ExecutionStartResponse>("/executions", { method: "POST", json: {} });
}

export function listExecutions(): Promise<{ executions: Execution[] }> {
  return request<{ executions: Execution[] }>("/executions");
}

export function approveBatch(batchId: string): Promise<BatchDecisionResponse> {
  return request<BatchDecisionResponse>(`/executions/batches/${batchId}/approve`, {
    method: "POST",
  });
}

export function rejectBatch(batchId: string): Promise<BatchDecisionResponse> {
  return request<BatchDecisionResponse>(`/executions/batches/${batchId}/reject`, {
    method: "POST",
  });
}

/** The plan for one date, or null when none exists yet. */
export async function getPlan(date: string): Promise<Plan | null> {
  try {
    return await request<Plan>(`/planner/${date}`);
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) {
      return null;
    }
    throw error;
  }
}

export function generatePlan(date: string): Promise<Plan> {
  return request<Plan>(`/planner/${date}/generate`, { method: "POST", json: {} });
}

export function savePlan(date: string, items: PlanItem[]): Promise<Plan> {
  return request<Plan>(`/planner/${date}`, {
    method: "PUT",
    json: {
      items: items.map((item) => ({ task_id: item.task_id, minutes: item.minutes })),
    },
  });
}

export function approvePlan(date: string): Promise<Plan> {
  return request<Plan>(`/planner/${date}/approve`, { method: "POST" });
}

export function getHistory(
  filters: { from?: string; to?: string; status?: string },
): Promise<HistoryResponse> {
  const params = new URLSearchParams();
  if (filters.from) params.set("from", filters.from);
  if (filters.to) params.set("to", filters.to);
  if (filters.status) params.set("status", filters.status);
  const query = params.toString();
  return request<HistoryResponse>(`/history${query ? `?${query}` : ""}`);
}

export function getSettings(): Promise<Settings> {
  return request<Settings>("/settings");
}

export function putSettings(change: Partial<Settings>): Promise<Settings> {
  return request<Settings>("/settings", { method: "PUT", json: change });
}
