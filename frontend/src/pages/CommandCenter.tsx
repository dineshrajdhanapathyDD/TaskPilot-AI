import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { intakeSave, intakeText } from "../api/endpoints";
import type { TaskDraft } from "../api/types";
import { useSession } from "../auth";
import { ErrorBanner } from "../components/ErrorBanner";
import { FadeIn } from "../components/FadeIn";
import { VoiceRecorder } from "../components/VoiceRecorder";
import { useI18n } from "../i18n";

const MAX_TEXT = 2000;
const MAX_MINUTES = 1440;
const MAX_TITLE = 200;
const GOAL_TITLE_CHARS = 60;

const INPUT =
  "mt-1 w-full rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm dark:border-slate-600 dark:bg-slate-900";

function isValidDraft(draft: TaskDraft): boolean {
  return (
    draft.title.trim().length > 0 &&
    draft.title.length <= MAX_TITLE &&
    Number.isInteger(draft.estimated_minutes) &&
    draft.estimated_minutes >= 1 &&
    draft.estimated_minutes <= MAX_MINUTES
  );
}

export function CommandCenterPage() {
  const { t } = useI18n();
  const { token } = useSession();
  const queryClient = useQueryClient();
  const [text, setText] = useState("");
  const [drafts, setDrafts] = useState<TaskDraft[] | null>(null);
  const [goalTitle, setGoalTitle] = useState("");
  const [savedCount, setSavedCount] = useState<number | null>(null);

  const extract = useMutation({
    mutationFn: (input: string) => intakeText(token, input),
    onSuccess: (result) => {
      setSavedCount(null);
      setDrafts(result.tasks);
      setGoalTitle((current) => current || text.trim().slice(0, GOAL_TITLE_CHARS));
    },
  });

  const save = useMutation({
    mutationFn: () => intakeSave(token, goalTitle.trim(), text.trim(), drafts ?? []),
    onSuccess: (result) => {
      setSavedCount(result.tasks.length);
      setDrafts(null);
      setText("");
      setGoalTitle("");
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  function updateDraft(index: number, change: Partial<TaskDraft>): void {
    setDrafts((current) =>
      current ? current.map((draft, position) => (position === index ? { ...draft, ...change } : draft)) : current,
    );
  }

  function removeDraft(index: number): void {
    setDrafts((current) => (current ? current.filter((_, position) => position !== index) : current));
  }

  function appendSpeech(spoken: string): void {
    setText((current) => {
      const joined = current.trim() ? `${current.trim()} ${spoken}` : spoken;
      return joined.slice(0, MAX_TEXT);
    });
  }

  const canSave =
    drafts !== null &&
    drafts.length > 0 &&
    drafts.every(isValidDraft) &&
    goalTitle.trim().length > 0 &&
    goalTitle.length <= MAX_TITLE;

  return (
    <FadeIn>
      <header>
        <h1 className="text-2xl font-bold">{t("command.title")}</h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">{t("command.intro")}</p>
      </header>

      <section className="space-y-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <label className="block text-sm font-medium">
          <span className="sr-only">{t("command.title")}</span>
          <textarea
            value={text}
            onChange={(event) => setText(event.target.value)}
            maxLength={MAX_TEXT}
            rows={5}
            placeholder={t("command.placeholder")}
            className="w-full rounded-xl border border-slate-300 bg-white p-3 text-base dark:border-slate-600 dark:bg-slate-900"
          />
        </label>
        <div className="flex flex-wrap items-start justify-between gap-4">
          <p className="text-xs text-slate-600 dark:text-slate-400">
            {t("command.charCount", { count: text.length })}
          </p>
          <VoiceRecorder onText={appendSpeech} disabled={extract.isPending} />
        </div>
        <button
          type="button"
          onClick={() => extract.mutate(text.trim())}
          disabled={text.trim().length === 0 || extract.isPending}
          className="rounded-xl bg-indigo-600 px-4 py-2.5 font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
        >
          {extract.isPending ? t("command.extracting") : t("command.extract")}
        </button>
        {extract.isError && <ErrorBanner error={extract.error} onRetry={() => extract.mutate(text.trim())} />}
      </section>

      {savedCount !== null && (
        <p role="status" className="rounded-xl bg-emerald-50 p-3 text-sm text-emerald-900 dark:bg-emerald-950 dark:text-emerald-100">
          {t("command.savedCount", { count: savedCount })}
        </p>
      )}

      {drafts !== null && (
        <section className="space-y-4 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div>
            <h2 className="font-semibold">{t("command.review")}</h2>
            <p className="text-sm text-slate-600 dark:text-slate-400">{t("command.reviewHint")}</p>
          </div>

          {drafts.length === 0 ? (
            <p className="text-sm">{t("command.noDrafts")}</p>
          ) : (
            <ul className="space-y-3">
              {drafts.map((draft, index) => (
                <li key={index} className="space-y-2 rounded-xl border border-slate-200 p-3 dark:border-slate-700">
                  <label className="block text-sm font-medium">
                    {t("command.taskTitle")}
                    <input
                      value={draft.title}
                      maxLength={MAX_TITLE}
                      onChange={(event) => updateDraft(index, { title: event.target.value })}
                      className={INPUT}
                    />
                  </label>
                  <label className="block text-sm font-medium">
                    {t("command.description")}
                    <textarea
                      value={draft.description}
                      onChange={(event) => updateDraft(index, { description: event.target.value })}
                      rows={2}
                      className={INPUT}
                    />
                  </label>
                  <div className="grid grid-cols-2 gap-3">
                    <label className="block text-sm font-medium">
                      {t("command.deadline")}
                      <input
                        type="date"
                        value={draft.deadline ?? ""}
                        onChange={(event) => updateDraft(index, { deadline: event.target.value || null })}
                        className={INPUT}
                      />
                    </label>
                    <label className="block text-sm font-medium">
                      {t("command.estimate")}
                      <input
                        type="number"
                        min={1}
                        max={MAX_MINUTES}
                        value={draft.estimated_minutes}
                        onChange={(event) =>
                          updateDraft(index, { estimated_minutes: Number(event.target.value) })
                        }
                        className={INPUT}
                      />
                    </label>
                  </div>
                  <button
                    type="button"
                    onClick={() => removeDraft(index)}
                    className="text-sm font-medium text-rose-700 underline dark:text-rose-300"
                  >
                    {t("common.remove")}
                  </button>
                </li>
              ))}
            </ul>
          )}

          <label className="block text-sm font-medium">
            {t("command.goalTitle")}
            <input
              value={goalTitle}
              maxLength={MAX_TITLE}
              onChange={(event) => setGoalTitle(event.target.value)}
              className={INPUT}
            />
          </label>

          {!canSave && drafts.length > 0 && (
            <p className="text-sm text-amber-800 dark:text-amber-200">{t("command.invalid")}</p>
          )}
          {save.isError && <ErrorBanner error={save.error} />}
          <button
            type="button"
            onClick={() => save.mutate()}
            disabled={!canSave || save.isPending}
            className="rounded-xl bg-emerald-600 px-4 py-2.5 font-semibold text-white hover:bg-emerald-700 disabled:opacity-60"
          >
            {save.isPending ? t("command.saving") : t("command.saveGoal")}
          </button>
        </section>
      )}
    </FadeIn>
  );
}
