import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { getSettings, putSettings } from "../api/endpoints";
import type { Language, Settings, Theme } from "../api/types";
import { useSession } from "../auth";
import { ErrorBanner } from "../components/ErrorBanner";
import { FadeIn } from "../components/FadeIn";
import { useI18n, type MessageKey } from "../i18n";
import { useTheme } from "../theme";

const LANGUAGES: Language[] = ["en", "hi", "ta"];
const THEMES: { value: Theme; label: MessageKey }[] = [
  { value: "light", label: "settings.themeLight" },
  { value: "dark", label: "settings.themeDark" },
  { value: "system", label: "settings.themeSystem" },
];
const MAX_MINUTES = 1440;

const SELECT = "mt-1 block w-full max-w-xs rounded-lg border border-slate-300 bg-white px-3 py-2 dark:border-slate-600 dark:bg-slate-900";

export function SettingsPage() {
  const { t, setLang } = useI18n();
  const { setTheme } = useTheme();
  const { token } = useSession();
  const queryClient = useQueryClient();
  // Unsaved changes. Null means the form shows the stored settings.
  const [draft, setDraft] = useState<Settings | null>(null);
  const [saved, setSaved] = useState(false);

  const query = useQuery({ queryKey: ["settings"], queryFn: () => getSettings(token) });

  const save = useMutation({
    mutationFn: (change: Settings) => putSettings(token, change),
    onSuccess: (next) => {
      queryClient.setQueryData(["settings"], next);
      // The language and theme apply straight away, without a reload.
      setLang(next.lang_ui);
      setTheme(next.theme);
      setDraft(null);
      setSaved(true);
    },
  });

  if (query.isError) {
    return <ErrorBanner error={query.error} onRetry={() => void query.refetch()} />;
  }
  if (!query.data) {
    return <p role="status">{t("common.loading")}</p>;
  }

  const form = draft ?? query.data;

  function update(change: Partial<Settings>): void {
    setSaved(false);
    setDraft({ ...form, ...change });
  }

  return (
    <FadeIn>
      <header>
        <h1 className="text-2xl font-bold">{t("settings.title")}</h1>
      </header>

      <form
        className="space-y-5 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900"
        onSubmit={(event) => {
          event.preventDefault();
          save.mutate(form);
        }}
      >
        <label className="block text-sm font-medium">
          {t("settings.uiLanguage")}
          <select value={form.lang_ui} onChange={(event) => update({ lang_ui: event.target.value as Language })} className={SELECT}>
            {LANGUAGES.map((code) => (
              <option key={code} value={code}>
                {t(`lang.${code}` as MessageKey)}
              </option>
            ))}
          </select>
        </label>

        <label className="block text-sm font-medium">
          {t("settings.voiceLanguage")}
          <select value={form.lang_voice} onChange={(event) => update({ lang_voice: event.target.value as Language })} className={SELECT}>
            {LANGUAGES.map((code) => (
              <option key={code} value={code}>
                {t(`lang.${code}` as MessageKey)}
              </option>
            ))}
          </select>
          <span className="mt-1 block text-xs text-slate-600 dark:text-slate-400">{t("settings.hint")}</span>
        </label>

        <fieldset>
          <legend className="text-sm font-medium">{t("settings.theme")}</legend>
          <div className="mt-2 flex flex-wrap gap-4">
            {THEMES.map((option) => (
              <label key={option.value} className="flex items-center gap-2 text-sm">
                <input
                  type="radio"
                  name="theme"
                  value={option.value}
                  checked={form.theme === option.value}
                  onChange={() => update({ theme: option.value })}
                />
                {t(option.label)}
              </label>
            ))}
          </div>
        </fieldset>

        <label className="block text-sm font-medium">
          {t("settings.dailyMinutes")}
          <input
            type="number"
            min={1}
            max={MAX_MINUTES}
            value={form.daily_minutes}
            onChange={(event) => update({ daily_minutes: Number(event.target.value) })}
            className={SELECT}
          />
        </label>

        {save.isError && <ErrorBanner error={save.error} />}
        {saved && draft === null && <p role="status" className="text-sm">{t("common.saved")}</p>}

        <button
          type="submit"
          disabled={draft === null || save.isPending || form.daily_minutes < 1 || form.daily_minutes > MAX_MINUTES}
          className="rounded-xl bg-indigo-600 px-4 py-2.5 font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
        >
          {t("common.save")}
        </button>
      </form>
    </FadeIn>
  );
}
