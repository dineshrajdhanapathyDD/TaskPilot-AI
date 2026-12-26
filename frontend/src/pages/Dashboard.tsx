import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { getDashboard, listTasks } from "../api/endpoints";
import type { Task } from "../api/types";
import { useSession } from "../auth";
import { ErrorBanner } from "../components/ErrorBanner";
import { FadeIn } from "../components/FadeIn";
import { StatusBadge } from "../components/StatusBadge";
import { VoiceSummaryButton } from "../components/VoiceSummaryButton";
import { isMessageKey, labelFor, useI18n, type MessageKey } from "../i18n";
import { localDate, nextTask } from "../lib/nextTask";

const CARDS: { key: MessageKey; field: "total" | "completed" | "pending" | "overdue" | "active_executions" }[] = [
  { key: "dashboard.total", field: "total" },
  { key: "dashboard.completed", field: "completed" },
  { key: "dashboard.pending", field: "pending" },
  { key: "dashboard.overdue", field: "overdue" },
  { key: "dashboard.activeExecutions", field: "active_executions" },
];

const SHORT_DAY = new Intl.DateTimeFormat(undefined, { weekday: "short" });
/** The next task, with its estimate, deadline, and a link to the full task list. */
function NextTaskDetail({ task }: { task: Task }) {
  const { t } = useI18n();
  return (
    <div className="mt-2 space-y-3">
      <p className="text-xl font-semibold leading-snug">{task.title}</p>
      <div className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-slate-700 dark:text-slate-300">
        <span>{t("dashboard.nextMinutes", { minutes: task.estimated_minutes })}</span>
        {task.deadline && <span>{t("dashboard.nextDue", { date: task.deadline })}</span>}
      </div>
      <Link to="/tasks" className="inline-block text-sm font-semibold text-brand-700 underline underline-offset-4 dark:text-brand-200">
        {t("dashboard.nextTasks")}
      </Link>
    </div>
  );
}

export function DashboardPage() {
  const { t } = useI18n();
  const { token } = useSession();
  const tasksQuery = useQuery({
    queryKey: ["tasks"],
    queryFn: () => listTasks(token).then((response) => response.tasks),
    refetchInterval: 30_000,
  });
  const query = useQuery({
    queryKey: ["dashboard"],
    queryFn: () => getDashboard(token),
    refetchInterval: 30_000,
  });

  if (query.isError) {
    return <ErrorBanner error={query.error} onRetry={() => void query.refetch()} />;
  }
  if (!query.data) {
    return <p role="status">{t("common.loading")}</p>;
  }
  const data = query.data;
  const next = tasksQuery.data ? nextTask(tasksQuery.data, localDate()) : null;
  const weekly = data.weekly_progress.map((day) => ({
    label: SHORT_DAY.format(new Date(`${day.date}T00:00:00`)),
    completed: day.completed,
  }));

  return (
    <FadeIn>
      <h1 className="text-2xl font-bold">{t("dashboard.title")}</h1>
      <section
        aria-labelledby="next-task-heading"
        className="rounded-xl border border-brand-600 bg-brand-50 p-5 dark:border-brand-400 dark:bg-brand-950"
      >
        <h2 id="next-task-heading" className="text-sm font-semibold text-brand-800 dark:text-brand-200">
          {t("dashboard.nextThing")}
        </h2>
        {tasksQuery.isPending ? (
          <p role="status" className="mt-2 text-sm">{t("common.loading")}</p>
        ) : next ? (
          <NextTaskDetail task={next} />
        ) : (
          <div className="mt-2 space-y-3">
            <p className="text-sm">{t("dashboard.nextEmpty")}</p>
            <Link to="/command" className="inline-block rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700">
              {t("dashboard.nextCommand")}
            </Link>
          </div>
        )}
      </section>

      <section aria-label={t("dashboard.title")} className="grid grid-cols-2 gap-3 md:grid-cols-5">
        {CARDS.map((card) => (
          <div
            key={card.key}
            className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900"
          >
            <p className="text-xs text-slate-600 dark:text-slate-400">{t(card.key)}</p>
            <p className="mt-1 text-2xl font-bold">{data.totals[card.field]}</p>
          </div>
        ))}
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
        <h2 className="font-semibold">{t("dashboard.weekly")}</h2>
        <p className="text-sm text-slate-600 dark:text-slate-400">{t("dashboard.weeklyHint")}</p>
        {weekly.every((day) => day.completed === 0) ? (
          <p className="mt-3 text-sm text-slate-600 dark:text-slate-400">{t("dashboard.weeklyEmpty")}</p>
        ) : (
        <div className="mt-3 h-56 w-full" role="img" aria-label={t("dashboard.weekly")}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={weekly}>
              <CartesianGrid strokeDasharray="3 3" stroke="#94a3b8" strokeOpacity={0.3} />
              <XAxis dataKey="label" tick={{ fontSize: 12 }} />
              <YAxis allowDecimals={false} tick={{ fontSize: 12 }} width={28} />
              <Tooltip />
              <Bar dataKey="completed" fill="#18776e" radius={[6, 6, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
        )}
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
        <h2 className="font-semibold">{t("dashboard.flags")}</h2>
        {data.flags.length === 0 ? (
          <p className="mt-2 text-sm">{t("dashboard.noFlags")}</p>
        ) : (
          <ul className="mt-2 space-y-2">
            {data.flags.map((flag, index) => (
              <li key={`${flag.code}-${flag.task_id ?? "account"}-${index}`} className="text-sm">
                {flag.title && <span className="font-medium">{flag.title}: </span>}
                {isMessageKey(flag.suggestion_key) ? t(flag.suggestion_key) : flag.suggestion}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
        <h2 className="font-semibold">{t("dashboard.recent")}</h2>
        {data.recent_executions.length === 0 ? (
          <p className="mt-2 text-sm">{t("dashboard.noRecent")}</p>
        ) : (
          <ul className="mt-2 divide-y divide-slate-200 dark:divide-slate-800">
            {data.recent_executions.map((execution) => (
              <li key={execution.execution_id} className="flex flex-wrap items-center justify-between gap-2 py-2 text-sm">
                <span>{labelFor("tool.", execution.tool, t)}</span>
                <StatusBadge status={execution.status} />
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
        <h2 className="mb-3 font-semibold">{t("dashboard.summary")}</h2>
        <VoiceSummaryButton />
      </section>
    </FadeIn>
  );
}
