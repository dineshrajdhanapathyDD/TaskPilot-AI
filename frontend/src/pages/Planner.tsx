import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { approvePlan, generatePlan, getPlan, listTasks, savePlan } from "../api/endpoints";
import type { Plan, PlanItem } from "../api/types";
import { useSession } from "../auth";
import { ErrorBanner } from "../components/ErrorBanner";
import { FadeIn } from "../components/FadeIn";
import { useI18n } from "../i18n";

const MAX_MINUTES = 1440;
const DEFAULT_MINUTES = 30;

/** Today's date in the user's local time, as YYYY-MM-DD. */
function todayIso(): string {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${now.getFullYear()}-${month}-${day}`;
}

export function PlannerPage() {
  const { t } = useI18n();
  const { token } = useSession();
  const queryClient = useQueryClient();
  const [day, setDay] = useState(todayIso);
  // Unsaved edits. Null means the list shows the stored plan.
  const [edits, setEdits] = useState<PlanItem[] | null>(null);
  const [saved, setSaved] = useState(false);

  const plan = useQuery({ queryKey: ["plan", day], queryFn: () => getPlan(token, day) });
  const tasks = useQuery({
    queryKey: ["tasks"],
    queryFn: () => listTasks(token).then((result) => result.tasks),
  });

  function store(next: Plan): void {
    queryClient.setQueryData(["plan", day], next);
    setEdits(null);
    void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
  }

  const generate = useMutation({
    mutationFn: () => generatePlan(token, day),
    onSuccess: (next) => {
      setSaved(false);
      store(next);
    },
  });

  const save = useMutation({
    mutationFn: (items: PlanItem[]) => savePlan(token, day, items),
    onSuccess: (next) => {
      setSaved(true);
      store(next);
    },
  });

  const approve = useMutation({
    mutationFn: () => approvePlan(token, day),
    onSuccess: (next) => store(next),
  });

  if (plan.isError) {
    return <ErrorBanner error={plan.error} onRetry={() => void plan.refetch()} />;
  }

  const stored = plan.data ?? null;
  const approved = stored?.status === "Approved";
  const items: PlanItem[] = edits ?? stored?.items ?? [];
  const total = items.reduce((sum, item) => sum + item.minutes, 0);
  const available = stored?.daily_minutes ?? 0;
  const overLimit = total > available && available > 0;
  const moved = (stored?.moved ?? []).filter((task) => !items.some((item) => item.task_id === task.task_id));
  const minutesById = new Map<string, number>(
    (tasks.data ?? []).map((task): [string, number] => [task.task_id, task.estimated_minutes]),
  );

  function setMinutes(index: number, minutes: number): void {
    setEdits(items.map((item, position) => (position === index ? { ...item, minutes } : item)));
  }

  function remove(index: number): void {
    setEdits(items.filter((_, position) => position !== index));
  }

  function addFromMoved(taskId: string, title: string): void {
    const minutes = minutesById.get(taskId) ?? DEFAULT_MINUTES;
    setEdits([...items, { task_id: taskId, title, minutes, reason: "" }]);
  }

  const busy = generate.isPending || save.isPending || approve.isPending;

  return (
    <FadeIn>
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold">{t("planner.title")}</h1>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">{t("planner.intro")}</p>
        </div>
        <label className="text-sm font-medium">
          {t("planner.date")}
          <input
            type="date"
            value={day}
            onChange={(event) => {
              setDay(event.target.value);
              setEdits(null);
              setSaved(false);
            }}
            className="mt-1 block rounded-lg border border-slate-300 bg-white px-2 py-1.5 dark:border-slate-600 dark:bg-slate-900"
          />
        </label>
      </header>

      {!stored && !plan.isPending && <p className="text-sm">{t("planner.none")}</p>}

      {!approved && (
        <button
          type="button"
          onClick={() => generate.mutate()}
          disabled={busy}
          className="rounded-xl bg-indigo-600 px-4 py-2.5 font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
        >
          {generate.isPending ? t("planner.generating") : t("planner.generate")}
        </button>
      )}
      {generate.isError && <ErrorBanner error={generate.error} />}

      {stored && (
        <section className="space-y-4 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
            <p className={overLimit ? "font-medium text-rose-700 dark:text-rose-300" : ""}>
              {t("planner.total", { minutes: total, available })}
            </p>
            {approved ? (
              <p className="font-medium text-emerald-800 dark:text-emerald-300">
                {t("planner.approvedAt", { time: stored.approved_at ? new Date(stored.approved_at).toLocaleString() : "" })}
              </p>
            ) : null}
          </div>
          {approved && <p className="text-sm">{t("planner.locked")}</p>}

          <h2 className="font-semibold">{t("planner.items")}</h2>
          {items.length === 0 ? (
            <p className="text-sm">{t("planner.noItems")}</p>
          ) : (
            <ul className="space-y-3">
              {items.map((item, index) => (
                <li key={item.task_id} className="rounded-xl border border-slate-200 p-3 dark:border-slate-700">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <p className="min-w-0 break-words font-medium">{item.title}</p>
                    <div className="flex items-center gap-2">
                      <label className="flex items-center gap-2 text-sm">
                        <span className="sr-only">{item.title}</span>
                        <input
                          type="number"
                          min={1}
                          max={MAX_MINUTES}
                          disabled={approved}
                          value={item.minutes}
                          onChange={(event) => setMinutes(index, Number(event.target.value))}
                          className="w-24 rounded-lg border border-slate-300 bg-white px-2 py-1 dark:border-slate-600 dark:bg-slate-900"
                        />
                        {t("common.minutes")}
                      </label>
                      {!approved && (
                        <button
                          type="button"
                          onClick={() => remove(index)}
                          className="text-sm font-medium text-rose-700 underline dark:text-rose-300"
                        >
                          {t("common.remove")}
                        </button>
                      )}
                    </div>
                  </div>
                  {item.reason && (
                    <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">
                      <span className="font-medium">{t("planner.reason")}: </span>
                      {item.reason}
                    </p>
                  )}
                </li>
              ))}
            </ul>
          )}

          <h2 className="font-semibold">{t("planner.moved")}</h2>
          {moved.length === 0 ? (
            <p className="text-sm">{t("planner.noMoved")}</p>
          ) : (
            <ul className="space-y-2">
              {moved.map((task) => (
                <li key={task.task_id} className="flex flex-wrap items-center justify-between gap-2 text-sm">
                  <span className="min-w-0 break-words">{task.title}</span>
                  {!approved && (
                    <button
                      type="button"
                      onClick={() => addFromMoved(task.task_id, task.title)}
                      className="rounded-lg border border-slate-300 px-3 py-1 font-medium hover:bg-slate-100 dark:border-slate-600 dark:hover:bg-slate-800"
                    >
                      {t("planner.add")}
                    </button>
                  )}
                </li>
              ))}
            </ul>
          )}

          {overLimit && <p className="text-sm text-rose-700 dark:text-rose-300">{t("planner.overLimit")}</p>}
          {save.isError && <ErrorBanner error={save.error} />}
          {approve.isError && <ErrorBanner error={approve.error} />}
          {saved && edits === null && <p role="status" className="text-sm">{t("planner.saved")}</p>}

          {!approved && (
            <div className="flex flex-wrap gap-3">
              <button
                type="button"
                onClick={() => save.mutate(items)}
                disabled={busy || edits === null || overLimit || items.length === 0}
                className="rounded-xl border border-indigo-500 px-4 py-2 font-medium text-indigo-700 hover:bg-indigo-50 disabled:opacity-50 dark:text-indigo-200 dark:hover:bg-indigo-950"
              >
                {t("planner.save")}
              </button>
              <button
                type="button"
                onClick={() => approve.mutate()}
                disabled={busy || edits !== null || items.length === 0}
                className="rounded-xl bg-emerald-600 px-4 py-2 font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
              >
                {t("planner.approve")}
              </button>
            </div>
          )}
        </section>
      )}
    </FadeIn>
  );
}
