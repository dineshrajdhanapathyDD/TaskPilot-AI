import { ApiError, messageOf } from "../api/client";
import { useI18n } from "../i18n";

interface ErrorBannerProps {
  error: unknown;
  onRetry?: () => void;
}

/** Shows a request failure with its request ID, so support can find the server log line. */
export function ErrorBanner({ error, onRetry }: ErrorBannerProps) {
  const { t } = useI18n();
  const requestId = error instanceof ApiError ? error.requestId : null;
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center gap-3 rounded-xl border border-rose-300 bg-rose-50 p-3 text-sm text-rose-900 dark:border-rose-800 dark:bg-rose-950/50 dark:text-rose-100"
    >
      <div className="min-w-0 flex-1">
        <p>{messageOf(error)}</p>
        {requestId && (
          <p className="mt-1 text-xs opacity-80">
            {t("common.requestId")}: {requestId}
          </p>
        )}
      </div>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="rounded-lg border border-current px-3 py-1 font-medium"
        >
          {t("common.retry")}
        </button>
      )}
    </div>
  );
}
