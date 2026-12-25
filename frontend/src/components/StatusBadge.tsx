import { labelFor, useI18n } from "../i18n";

// One colour per status (R5.2). Text carries the meaning, so colour is not the only cue.
const TONES: Record<string, string> = {
  Pending: "bg-slate-200 text-slate-800 dark:bg-slate-700 dark:text-slate-100",
  Planned: "bg-sky-100 text-sky-900 dark:bg-sky-900/60 dark:text-sky-100",
  "Awaiting Approval": "bg-amber-100 text-amber-900 dark:bg-amber-900/60 dark:text-amber-100",
  Running: "bg-indigo-100 text-indigo-900 dark:bg-indigo-900/60 dark:text-indigo-100",
  Completed: "bg-emerald-100 text-emerald-900 dark:bg-emerald-900/60 dark:text-emerald-100",
  Failed: "bg-rose-100 text-rose-900 dark:bg-rose-900/60 dark:text-rose-100",
  Approved: "bg-emerald-100 text-emerald-900 dark:bg-emerald-900/60 dark:text-emerald-100",
  Rejected: "bg-rose-100 text-rose-900 dark:bg-rose-900/60 dark:text-rose-100",
  Draft: "bg-slate-200 text-slate-800 dark:bg-slate-700 dark:text-slate-100",
};

export function StatusBadge({ status }: { status: string }) {
  const { t } = useI18n();
  const tone = TONES[status] ?? TONES.Pending;
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium whitespace-nowrap ${tone}`}
    >
      {labelFor("status.", status, t)}
    </span>
  );
}
