import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { approveBatch, listExecutions, listTasks, rejectBatch, startExecutions } from "../api/endpoints";
import type { Execution } from "../api/types";
import { useSession } from "../auth";
import { ApprovalGate } from "../components/ApprovalGate";
import { ErrorBanner } from "../components/ErrorBanner";
import { FadeIn } from "../components/FadeIn";
import { StatusBadge } from "../components/StatusBadge";
import { labelFor, useI18n } from "../i18n";

const AWAITING = "Awaiting Approval";

/** Groups the executions that wait for approval by their batch, in the order they were listed. */
function batchesOf(executions: Execution[]): Map<string, Execution[]> {
  const batches = new Map<string, Execution[]>();
  for (const execution of executions) {
    if (execution.status !== AWAITING || !execution.batch_id) continue;
    const group = batches.get(execution.batch_id) ?? [];
    group.push(execution);
    batches.set(execution.batch_id, group);
  }
  return batches;
}

export function AgentActivityPage() {
  const { t } = useI18n();
  const { token } = useSession();
  const queryClient = useQueryClient();
  const [notice, setNotice] = useState<string | null>(null);

  // Polling keeps the status live while the engine runs. Reads are not rate limited by the
  // execution limit, which only counts the routes that start or decide work.
  const executions = useQuery({
    queryKey: ["executions"],
    queryFn: () => listExecutions(token).then((result) => result.executions),
    refetchInterval: 5_000,
  });
  const tasks = useQuery({
    queryKey: ["tasks"],
    queryFn: () => listTasks(token).then((result) => result.tasks),
  });

  function refreshAfterChange(): void {
    void queryClient.invalidateQueries({ queryKey: ["executions"] });
    void queryClient.invalidateQueries({ queryKey: ["tasks"] });
    void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
  }

  const start = useMutation({
    mutationFn: () => startExecutions(token),
    onSuccess: (result) => {
      setNotice(result.executions.length === 0 ? t("activity.nothing") : null);
      refreshAfterChange();
    },
  });

  const decide = useMutation({
    mutationFn: (input: { batchId: string; approve: boolean }) =>
      input.approve ? approveBatch(token, input.batchId) : rejectBatch(token, input.batchId),
    onSuccess: () => refreshAfterChange(),
  });

  const titles = new Map<string, string>(
    (tasks.data ?? []).map((task): [string, string] => [task.task_id, task.title]),
  );
  const list = executions.data ?? [];
  const batches = batchesOf(list);
  const others = list.filter((execution) => !(execution.status === AWAITING && execution.batch_id));
  const busyBatch = decide.isPending ? decide.variables?.batchId : undefined;

  return (
    <FadeIn>
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold">{t("activity.title")}</h1>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">{t("activity.intro")}</p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">{t("activity.live")}</p>
        </div>
        <button
          type="button"
          onClick={() => start.mutate()}
          disabled={start.isPending}
          className="rounded-xl bg-indigo-600 px-4 py-2.5 font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
        >
          {start.isPending ? t("activity.running") : t("activity.runNext")}
        </button>
      </header>

      {start.isError && <ErrorBanner error={start.error} onRetry={() => start.mutate()} />}
      {decide.isError && <ErrorBanner error={decide.error} />}
      {notice && <p role="status" className="text-sm">{notice}</p>}
      {executions.isError && <ErrorBanner error={executions.error} onRetry={() => void executions.refetch()} />}

      {Array.from(batches.entries()).map(([batchId, group]) => (
        <ApprovalGate
          key={batchId}
          batchId={batchId}
          executions={group}
          busy={busyBatch === batchId}
          onApprove={(id) => decide.mutate({ batchId: id, approve: true })}
          onReject={(id) => decide.mutate({ batchId: id, approve: false })}
        />
      ))}

      {executions.data && list.length === 0 && <p className="text-sm">{t("activity.empty")}</p>}

      {others.length > 0 && (
        <ul className="space-y-3">
          {others.map((execution) => {
            const file = typeof execution.output?.file_name === "string" ? execution.output.file_name : null;
            return (
              <li
                key={execution.execution_id}
                className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="font-medium">{labelFor("tool.", execution.tool, t)}</p>
                  <StatusBadge status={execution.status} />
                </div>
                <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
                  {t("activity.task")}: {titles.get(execution.task_id) ?? execution.task_id}
                </p>
                {file && <p className="mt-1 break-all text-sm">{t("activity.savedAs", { file })}</p>}
                {execution.error && (
                  <p className="mt-1 text-sm text-rose-700 dark:text-rose-300">
                    {t("activity.error")}: {execution.error}
                  </p>
                )}
                {execution.retries > 0 && (
                  <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                    {t("activity.retries", { count: execution.retries })}
                  </p>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </FadeIn>
  );
}
