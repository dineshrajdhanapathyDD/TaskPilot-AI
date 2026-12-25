import { motion, useReducedMotion } from "framer-motion";
import type { Execution } from "../api/types";
import { labelFor, useI18n, type MessageKey, type Translate } from "../i18n";

// Argument names the user sees in plain language. Unknown names are shown as they are.
const ARG_LABELS: Record<string, MessageKey> = {
  title: "arg.title",
  start: "arg.start",
  duration_minutes: "arg.duration_minutes",
  sections: "arg.sections",
  task_ids: "arg.task_ids",
  group_by: "arg.group_by",
  order: "arg.order",
  recipient_label: "arg.recipient_label",
  subject: "arg.subject",
  body: "arg.body",
};

export interface ArgLine {
  label: string;
  value: string;
}

function displayValue(name: string, value: unknown, t: Translate): string {
  if (Array.isArray(value)) {
    return t("approval.count", { count: value.length });
  }
  if (name === "start" && typeof value === "string") {
    const when = new Date(value);
    return Number.isNaN(when.getTime()) ? value : when.toLocaleString();
  }
  return String(value);
}

/** The arguments of one proposed action, as labelled lines for the approval card. */
export function describeArgs(args: Record<string, unknown> | null, t: Translate): ArgLine[] {
  if (!args) return [];
  return Object.entries(args).map(([name, value]) => {
    const labelKey = ARG_LABELS[name];
    return {
      label: labelKey ? t(labelKey) : name,
      value: displayValue(name, value, t),
    };
  });
}

interface ApprovalGateProps {
  batchId: string;
  executions: Execution[];
  busy?: boolean;
  onApprove: (batchId: string) => void;
  onReject: (batchId: string) => void;
}

/** Approval for one batch (R6.1). Shows each action, its details and its expected result.
 * Approve and reject apply to the whole batch, so one approval cannot start another batch. */
export function ApprovalGate({ batchId, executions, busy = false, onApprove, onReject }: ApprovalGateProps) {
  const { t } = useI18n();
  const reduceMotion = useReducedMotion();
  const headingId = `approval-${batchId}`;

  return (
    <motion.section
      aria-labelledby={headingId}
      initial={reduceMotion ? false : { opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
      className="rounded-2xl border border-amber-300 bg-amber-50 p-4 dark:border-amber-700 dark:bg-amber-950/40"
    >
      <h3 id={headingId} className="text-lg font-semibold">
        {t("approval.title")}
      </h3>
      <p className="mt-1 text-sm">{t("approval.intro")}</p>
      <p className="mt-1 text-xs text-slate-600 dark:text-slate-300">
        {t("approval.batch", { count: executions.length })}
      </p>

      <ul className="mt-3 space-y-3">
        {executions.map((execution) => (
          <li
            key={execution.execution_id}
            className="rounded-xl bg-white p-3 shadow-sm dark:bg-slate-900"
          >
            <p className="font-medium">{labelFor("tool.", execution.tool, t)}</p>
            <dl className="mt-2 space-y-1 text-sm">
              {describeArgs(execution.args, t).map((line) => (
                <div key={line.label} className="flex gap-2">
                  <dt className="w-32 shrink-0 text-slate-600 dark:text-slate-400">{line.label}</dt>
                  <dd className="min-w-0 break-words">{line.value}</dd>
                </div>
              ))}
            </dl>
            <p className="mt-2 text-sm">
              <span className="font-medium">{t("approval.expected")}: </span>
              {labelFor("expected.", execution.tool, t)}
            </p>
          </li>
        ))}
      </ul>

      <div className="mt-4 flex flex-wrap gap-3">
        <button
          type="button"
          onClick={() => onApprove(batchId)}
          disabled={busy}
          className="rounded-xl bg-emerald-600 px-4 py-2 font-medium text-white hover:bg-emerald-700 disabled:opacity-60"
        >
          {busy ? t("approval.working") : t("approval.approve")}
        </button>
        <button
          type="button"
          onClick={() => onReject(batchId)}
          disabled={busy}
          className="rounded-xl border border-rose-400 px-4 py-2 font-medium text-rose-700 hover:bg-rose-50 disabled:opacity-60 dark:text-rose-300 dark:hover:bg-rose-950"
        >
          {t("approval.reject")}
        </button>
      </div>
    </motion.section>
  );
}
