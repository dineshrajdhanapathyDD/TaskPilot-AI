import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { listTasks, patchTask } from "../api/endpoints";
import type { Priority, Task } from "../api/types";
import { useSession } from "../auth";
import { ErrorBanner } from "../components/ErrorBanner";
import { FadeIn } from "../components/FadeIn";
import { StatusBadge } from "../components/StatusBadge";
import { labelFor, useI18n } from "../i18n";

const PRIORITIES: Priority[] = ["urgent", "high", "medium", "low"];
const FILTERS = ["all", "Pending", "Planned", "Completed"] as const;

export function TasksPage() {
  const { t } = useI18n();
  const { token } = useSession();
  const queryClient = useQueryClient();
  const [filter, setFilter] = useState<(typeof FILTERS)[number]>("all");

  const query = useQuery({
    queryKey: ["tasks"],
    queryFn: () => listTasks(token).then((result) => result.tasks),
  });

  const change = useMutation({
    mutationFn: (input: { taskId: string; body: { priority: Priority } | { postpone: true } }) =>
      patchTask(token, input.taskId, input.body),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  if (query.isError) {
    return <ErrorBanner error={query.error} onRetry={() => void query.refetch()} />;
  }
  if (!query.data) {
    return <p role="status">{t("common.loading")}</p>;
  }

  const tasks = query.data;
  const visible: Task[] = filter === "all" ? tasks : tasks.filter((task) => task.status === filter);

  return (
    <FadeIn>
      <header>
        <h1 className="text-2xl font-bold">{t("tasks.title")}</h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">{t("tasks.intro")}</p>
      </header>

      <div className="flex flex-wrap items-center gap-2" role="group" aria-label={t("tasks.filter")}>
        <span className="text-sm font-medium">{t("tasks.filter")}:</span>
        {FILTERS.map((option) => (
          <button
            key={option}
            type="button"
            aria-pressed={filter === option}
            onClick={() => setFilter(option)}
            className={`rounded-full px-3 py-1 text-sm font-medium ${
              filter === option
                ? "bg-indigo-600 text-white"
                : "border border-slate-300 hover:bg-slate-100 dark:border-slate-600 dark:hover:bg-slate-800"
            }`}
          >
            {option === "all" ? t("tasks.all") : labelFor("status.", option, t)}
          </button>
        ))}
      </div>

      {change.isError && <ErrorBanner error={change.error} />}

      {visible.length === 0 ? (
        <p className="text-sm">{t("tasks.empty")}</p>
      ) : (
        <ul className="space-y-3">
          {visible.map((task) => {
            const locked = task.status === "Completed";
            return (
              <li
                key={task.task_id}
                className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900"
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <h2 className="min-w-0 break-words font-semibold">{task.title}</h2>
                  <StatusBadge status={task.status} />
                </div>
                {task.description && (
                  <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">{task.description}</p>
                )}
                <p className="mt-2 text-xs text-slate-600 dark:text-slate-400">
                  {task.deadline ? `${t("tasks.deadline")}: ${task.deadline}` : t("tasks.noDeadline")}
                  {" · "}
                  {task.estimated_minutes} {t("common.minutes")}
                  {task.postpone_count === 1 && ` · ${t("tasks.postponedOnce")}`}
                  {task.postpone_count > 1 && ` · ${t("tasks.postponed", { count: task.postpone_count })}`}
                </p>

                <div className="mt-3 flex flex-wrap items-center gap-3">
                  <label className="flex items-center gap-2 text-sm font-medium">
                    {t("tasks.priority")}
                    <select
                      value={task.priority}
                      disabled={locked || change.isPending}
                      onChange={(event) =>
                        change.mutate({
                          taskId: task.task_id,
                          body: { priority: event.target.value as Priority },
                        })
                      }
                      className="rounded-lg border border-slate-300 bg-white px-2 py-1 dark:border-slate-600 dark:bg-slate-900"
                    >
                      {PRIORITIES.map((level) => (
                        <option key={level} value={level}>
                          {labelFor("priority.", level, t)}
                        </option>
                      ))}
                    </select>
                  </label>
                  {task.priority_override && (
                    <span className="rounded-full bg-violet-100 px-2 py-0.5 text-xs font-medium text-violet-900 dark:bg-violet-900/60 dark:text-violet-100">
                      {t("tasks.overridden")}
                    </span>
                  )}
                  <button
                    type="button"
                    disabled={locked || change.isPending}
                    onClick={() => change.mutate({ taskId: task.task_id, body: { postpone: true } })}
                    className="rounded-lg border border-slate-300 px-3 py-1 text-sm font-medium hover:bg-slate-100 disabled:opacity-50 dark:border-slate-600 dark:hover:bg-slate-800"
                  >
                    {t("tasks.postpone")}
                  </button>
                </div>
                {locked && <p className="mt-2 text-xs text-slate-600 dark:text-slate-400">{t("tasks.readOnly")}</p>}
              </li>
            );
          })}
        </ul>
      )}
    </FadeIn>
  );
}
