import { useState, type FormEvent } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { register } from "../api/endpoints";
import { useAuth } from "../auth";
import { ErrorBanner } from "../components/ErrorBanner";
import { useI18n } from "../i18n";

const MIN_PASSWORD_LENGTH = 8;

export function RegisterPage() {
  const { t } = useI18n();
  const { session, signIn } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  if (session) {
    return <Navigate to="/dashboard" replace />;
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      // Registration returns a token, so the user is signed in without a second request.
      const response = await register(email.trim(), password);
      signIn({ token: response.access_token, email: email.trim() });
      navigate("/dashboard", { replace: true });
    } catch (failure) {
      setError(failure);
      setBusy(false);
    }
  }

  return (
    <main id="main" className="mx-auto flex min-h-screen max-w-md flex-col justify-center gap-6 p-4">
      <h1 className="text-2xl font-bold">{t("auth.registerTitle")}</h1>
      <form onSubmit={onSubmit} className="space-y-4" noValidate>
        <label className="block text-sm font-medium">
          {t("auth.email")}
          <input
            type="email"
            name="email"
            autoComplete="email"
            required
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 dark:border-slate-600 dark:bg-slate-900"
          />
        </label>
        <label className="block text-sm font-medium">
          {t("auth.password")}
          <input
            type="password"
            name="password"
            autoComplete="new-password"
            required
            minLength={MIN_PASSWORD_LENGTH}
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            aria-describedby="password-hint"
            className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 dark:border-slate-600 dark:bg-slate-900"
          />
          <span id="password-hint" className="mt-1 block text-xs text-slate-600 dark:text-slate-400">
            {t("auth.passwordHint")}
          </span>
        </label>
        {error !== null && <ErrorBanner error={error} />}
        <button
          type="submit"
          disabled={busy}
          className="w-full rounded-xl bg-indigo-600 px-4 py-3 font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
        >
          {busy ? t("auth.submitting") : t("auth.register")}
        </button>
      </form>
      <p className="text-sm">
        <Link to="/login" className="text-indigo-700 underline dark:text-indigo-300">
          {t("auth.haveAccount")}
        </Link>
      </p>
      <p className="text-xs text-slate-600 dark:text-slate-400">{t("auth.sessionNote")}</p>
    </main>
  );
}
