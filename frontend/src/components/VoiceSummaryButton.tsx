import { useEffect, useRef, useState } from "react";
import { voiceSummary } from "../api/endpoints";
import { useSession } from "../auth";
import { useI18n } from "../i18n";

/** Fetches today's plan summary as audio and plays it (R9.2). The language comes from the
 * user's settings on the server, so the browser does not choose it. */
export function VoiceSummaryButton() {
  const { t } = useI18n();
  const { token } = useSession();
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [failed, setFailed] = useState(false);
  const audioRef = useRef<HTMLAudioElement>(null);

  useEffect(() => {
    return () => {
      if (audioUrl) URL.revokeObjectURL(audioUrl);
    };
  }, [audioUrl]);

  useEffect(() => {
    if (audioUrl) {
      void audioRef.current?.play().catch(() => undefined);
    }
  }, [audioUrl]);

  async function load(): Promise<void> {
    setFailed(false);
    setLoading(true);
    try {
      const blob = await voiceSummary(token);
      setAudioUrl(URL.createObjectURL(blob));
    } catch {
      setFailed(true);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex flex-col gap-3">
      <button
        type="button"
        onClick={() => void load()}
        disabled={loading}
        className="w-fit rounded-xl bg-indigo-600 px-4 py-2 font-medium text-white hover:bg-indigo-700 disabled:opacity-60"
      >
        {loading ? t("dashboard.summaryLoading") : t("dashboard.summaryPlay")}
      </button>
      {failed && (
        <p role="alert" className="text-sm text-rose-700 dark:text-rose-300">
          {t("dashboard.summaryError")}
        </p>
      )}
      {audioUrl && (
        <audio ref={audioRef} controls src={audioUrl} className="w-full" aria-label={t("dashboard.summary")} />
      )}
    </div>
  );
}
