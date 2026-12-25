// Response shapes from the backend (design section 11). Field names match the API.

export type Priority = "urgent" | "high" | "medium" | "low";
export type Language = "en" | "hi" | "ta";
export type Theme = "light" | "dark" | "system";

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
}

export interface Task {
  task_id: string;
  goal_id?: string;
  title: string;
  description: string;
  status: string;
  priority: Priority;
  priority_override: boolean;
  deadline: string | null;
  estimated_minutes: number;
  postpone_count: number;
  display_position?: number;
  created_at: string;
  updated_at: string;
}

export interface TaskDraft {
  title: string;
  description: string;
  deadline: string | null;
  estimated_minutes: number;
}

export interface IntakeDraftResponse {
  tasks: TaskDraft[];
}

export interface SavedGoal {
  goal_id: string;
  tasks: Task[];
}

export interface Execution {
  execution_id: string;
  task_id: string;
  tool: string;
  status: string;
  args: Record<string, unknown> | null;
  output: Record<string, unknown> | null;
  error: string | null;
  retries: number;
  batch_id: string | null;
}

export interface ExecutionStartResponse {
  batch_id: string | null;
  executions: Execution[];
}

export interface BatchDecisionResponse {
  batch_id: string;
  status: string;
  executions: Execution[];
}

export interface PlanItem {
  task_id: string;
  title: string;
  minutes: number;
  reason: string;
}

export interface Plan {
  plan_date: string;
  daily_minutes: number;
  items: PlanItem[];
  moved: { task_id: string; title: string }[];
  status: "Planned" | "Approved";
  approved_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface DashboardFlag {
  code: string;
  task_id: string | null;
  title: string | null;
  suggestion_key: string;
  suggestion: string;
}

export interface Dashboard {
  totals: {
    total: number;
    completed: number;
    pending: number;
    overdue: number;
    active_executions: number;
  };
  weekly_progress: { date: string; completed: number }[];
  recent_executions: Execution[];
  flags: DashboardFlag[];
}

export interface HistoryResponse {
  completed_tasks: { task_id: string; title: string; status: string; completed_at: string }[];
  log_entries: {
    ts: string;
    from_status: string | null;
    to_status: string | null;
    actor: string;
    reason: string | null;
  }[];
}

export interface Settings {
  lang_ui: Language;
  lang_voice: Language;
  theme: Theme;
  daily_minutes: number;
}

export interface TranscribeResponse {
  text: string | null;
  language_code: string | null;
}
