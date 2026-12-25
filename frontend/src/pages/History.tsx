import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { getHistory } from "../api/endpoints";
import { useSession } from "../auth";
import { ErrorBanner } from "../components/ErrorBanner";
import { FadeIn } from "../components/FadeIn";
import { StatusBadge } from "../components/StatusBadge";
import { labelFor, useI18n } from "../i18n";

const STATUS_FILTERS = ["", "Pending", "Planned", "Awaiting Approval", "Running", "Completed", "Failed"] as const;

const INPUT = "mt-1 rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm dark:border-slate-600 dark:bg-slate-900";

export function HistoryPage() {
  const { t } = useI18n();
  const { token } = useSession();
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [status, setStatus] = useState<(typeof STATUS_FILTERS)[number]>("");

  const query = useQuery({
    queryKey: ["history", from, to, status],
    queryFn: () => getHistory(token, { from: from || undefined, to: to || undefined, status: status || undefined }),
  });

  return (
    <FadeIn>
      <header>
        <h1 className="text-2xl font-bold">{t("history.title")}</h1>
      </header>

      <form className="flex flex-wrap items-end gap-4 rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900" onSubmit={(event) => event.preventDefault()}>
        <label className="text-sm font-medium">
          {t("history.from")}
          <input type="date" value={from} onChange={(event) => setFrom(event.target.value)} className={INPUT} />
        </label>
        <label className="text-sm font-medium">
          {t("history.to")}
          <input type="date" value={to} onChange={(event) => setTo(event.target.value)} className={INPUT} />
        </label>
        <label className="text-sm font-medium">
          {t("history.status")}
          <select value={status} onChange={(event) => setStatus(event.target.value as (typeof STATUS_FILTERS)[number])} className={INPUT}>
            {STATUS_FILTERS.map((option) => (
              <option key={option || "any"} value={option}>
                {option === "" ? t("history.any") : labelFor("status.", option, t)}
              </option>
            ))}
          </select>
        </label>
      </form>

      {query.isError && <ErrorBanner error={query.error} onRetry={() => void query.refetch()} />}
      {query.isPending && <p role="status">{t("common.loading")}</p>}

      {query.data && (
        <>
          <section className="space-y-3">
            <h2 className="font-semibold">{t("history.completed")}</h2>
            {query.data.completed_tasks.length === 0 ? (
              <p className="text-sm">{t("history.noCompleted")}</p>
            ) : (
              <ul className="divide-y divide-slate-200 rounded-2xl border border-slate-200 bg-white dark:divide-slate-800 dark:border-slate-800 dark:bg-slate-900">
                {query.data.completed_tasks.map((task) => (
                  <li key={task.task_id} className="flex flex-wrap items-center justify-between gap-2 p-3 text-sm">
                    <span className="min-w-0 break-words font-medium">{task.title}</span>
                    <span className="flex items-center gap-3 text-xs text-slate-600 dark:text-slate-400">
                      {new Date(task.completed_at).toLocaleString()}
                      <StatusBadge status={task.status} />
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="space-y-3">
            <h2 className="font-semibold">{t("history.log")}</h2>
            {query.data.log_entries.length === 0 ? (
              <p className="text-sm">{t("history.noLog")}</p>
            ) : (
              <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
                <table className="w-full text-left text-sm">
                  <thead className="text-xs uppercase text-slate-600 dark:text-slate-400">
                    <tr>
                      <th scope="col" className="px-3 py-2">{t("history.when")}</th>
                      <th scope="col" className="px-3 py-2">{t("history.change")}</th>
                      <th scope="col" className="px-3 py-2">{t("history.actor")}</th>
                      <th scope="col" className="px-3 py-2">{t("history.reason")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {query.data.log_entries.map((entry, index) => (
                      <tr key={`${entry.ts}-${index}`} className="border-t border-slate-200 dark:border-slate-800">
                        <td className="px-3 py-2 whitespace-nowrap">{new Date(entry.ts).toLocaleString()}</td>
                        <td className="px-3 py-2">
                          {entry.from_status ? `${labelFor("status.", entry.from_status, t)} → ` : ""}
                          {entry.to_status ? labelFor("status.", entry.to_status, t) : ""}
                        </td>
                        <td className="px-3 py-2">{entry.actor}</td>
                        <td className="px-3 py-2">{entry.reason ?? ""}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}
    </FadeIn>
  );
}
