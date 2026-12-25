import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { getDashboard } from "../api/endpoints";
import { useSession } from "../auth";
import { ErrorBanner } from "../components/ErrorBanner";
import { FadeIn } from "../components/FadeIn";
import { StatusBadge } from "../components/StatusBadge";
import { VoiceSummaryButton } from "../components/VoiceSummaryButton";
import { isMessageKey, labelFor, useI18n, type MessageKey } from "../i18n";

const CARDS: { key: MessageKey; field: "total" | "completed" | "pending" | "overdue" | "active_executions" }[] = [
  { key: "dashboard.total", field: "total" },
  { key: "dashboard.completed", field: "completed" },
  { key: "dashboard.pending", field: "pending" },
  { key: "dashboard.overdue", field: "overdue" },
  { key: "dashboard.activeExecutions", field: "active_executions" },
];

const SHORT_DAY = new Intl.DateTimeFormat(undefined, { weekday: "short" });

export function DashboardPage() {
  const { t } = useI18n();
  const { token } = useSession();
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
  const weekly = data.weekly_progress.map((day) => ({
    label: SHORT_DAY.format(new Date(`${day.date}T00:00:00`)),
    completed: day.completed,
  }));

  return (
    <FadeIn>
      <h1 className="text-2xl font-bold">{t("dashboard.title")}</h1>

      <section aria-label={t("dashboard.title")} className="grid grid-cols-2 gap-3 md:grid-cols-5">
        {CARDS.map((card) => (
          <div
            key={card.key}
            className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900"
          >
            <p className="text-xs text-slate-600 dark:text-slate-400">{t(card.key)}</p>
            <p className="mt-1 text-2xl font-bold">{data.totals[card.field]}</p>
          </div>
        ))}
      </section>

      <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <h2 className="font-semibold">{t("dashboard.weekly")}</h2>
        <p className="text-sm text-slate-600 dark:text-slate-400">{t("dashboard.weeklyHint")}</p>
        <div className="mt-3 h-56 w-full" role="img" aria-label={t("dashboard.weekly")}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={weekly}>
              <CartesianGrid strokeDasharray="3 3" stroke="#94a3b8" strokeOpacity={0.3} />
              <XAxis dataKey="label" tick={{ fontSize: 12 }} />
              <YAxis allowDecimals={false} tick={{ fontSize: 12 }} width={28} />
              <Tooltip />
              <Bar dataKey="completed" fill="#4f46e5" radius={[6, 6, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </section>

      <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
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

      <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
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

      <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <h2 className="mb-3 font-semibold">{t("dashboard.summary")}</h2>
        <VoiceSummaryButton />
      </section>
    </FadeIn>
  );
}
