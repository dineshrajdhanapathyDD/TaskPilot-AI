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

// Each function maps to one route in design section 11. The token is passed in by the caller.

export function register(email: string, password: string): Promise<TokenResponse> {
  return request<TokenResponse>("/auth/register", { method: "POST", json: { email, password } });
}

export function login(email: string, password: string): Promise<TokenResponse> {
  return request<TokenResponse>("/auth/login", { method: "POST", json: { email, password } });
}

export function getDashboard(token: string): Promise<Dashboard> {
  return request<Dashboard>("/dashboard", { token });
}

export function listTasks(token: string): Promise<{ tasks: Task[] }> {
  return request<{ tasks: Task[] }>("/tasks", { token });
}

export function patchTask(
  token: string,
  taskId: string,
  change: { priority: Priority } | { postpone: true },
): Promise<Task> {
  return request<Task>(`/tasks/${encodeURIComponent(taskId)}`, {
    method: "PATCH",
    token,
    json: change,
  });
}

export function intakeText(token: string, text: string): Promise<{ tasks: TaskDraft[] }> {
  return request<IntakeDraftResponse>("/intake/text", { method: "POST", token, json: { text } });
}

export function intakeSave(
  token: string,
  goalTitle: string,
  rawInput: string,
  tasks: TaskDraft[],
): Promise<SavedGoal> {
  return request<SavedGoal>("/intake/save", {
    method: "POST",
    token,
    json: { goal_title: goalTitle, raw_input: rawInput, tasks },
  });
}

export function transcribe(token: string, audio: Blob, contentType: string): Promise<TranscribeResponse> {
  return request<TranscribeResponse>("/voice/transcribe", {
    method: "POST",
    token,
    body: audio,
    contentType,
  });
}

export function voiceSummary(token: string): Promise<Blob> {
  return request<Blob>("/voice/summary", { method: "POST", token, accept: "blob" });
}

export function startExecutions(token: string): Promise<ExecutionStartResponse> {
  return request<ExecutionStartResponse>("/executions", { method: "POST", token, json: {} });
}

export function listExecutions(token: string): Promise<{ executions: Execution[] }> {
  return request<{ executions: Execution[] }>("/executions", { token });
}

export function approveBatch(token: string, batchId: string): Promise<BatchDecisionResponse> {
  return request<BatchDecisionResponse>(`/executions/batches/${batchId}/approve`, {
    method: "POST",
    token,
  });
}

export function rejectBatch(token: string, batchId: string): Promise<BatchDecisionResponse> {
  return request<BatchDecisionResponse>(`/executions/batches/${batchId}/reject`, {
    method: "POST",
    token,
  });
}

/** The plan for one date, or null when none exists yet. */
export async function getPlan(token: string, date: string): Promise<Plan | null> {
  try {
    return await request<Plan>(`/planner/${date}`, { token });
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) {
      return null;
    }
    throw error;
  }
}

export function generatePlan(token: string, date: string): Promise<Plan> {
  return request<Plan>(`/planner/${date}/generate`, { method: "POST", token, json: {} });
}

export function savePlan(token: string, date: string, items: PlanItem[]): Promise<Plan> {
  return request<Plan>(`/planner/${date}`, {
    method: "PUT",
    token,
    json: {
      items: items.map((item) => ({ task_id: item.task_id, minutes: item.minutes })),
    },
  });
}

export function approvePlan(token: string, date: string): Promise<Plan> {
  return request<Plan>(`/planner/${date}/approve`, { method: "POST", token });
}

export function getHistory(
  token: string,
  filters: { from?: string; to?: string; status?: string },
): Promise<HistoryResponse> {
  const params = new URLSearchParams();
  if (filters.from) params.set("from", filters.from);
  if (filters.to) params.set("to", filters.to);
  if (filters.status) params.set("status", filters.status);
  const query = params.toString();
  return request<HistoryResponse>(`/history${query ? `?${query}` : ""}`, { token });
}

export function getSettings(token: string): Promise<Settings> {
  return request<Settings>("/settings", { token });
}

export function putSettings(token: string, change: Partial<Settings>): Promise<Settings> {
  return request<Settings>("/settings", { method: "PUT", token, json: change });
}
