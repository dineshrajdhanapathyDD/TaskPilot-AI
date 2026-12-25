import { Link } from "react-router-dom";
import { FadeIn } from "../components/FadeIn";
import { useI18n, type MessageKey } from "../i18n";

const FEATURES: { title: MessageKey; body: MessageKey }[] = [
  { title: "landing.feature1.title", body: "landing.feature1.body" },
  { title: "landing.feature2.title", body: "landing.feature2.body" },
  { title: "landing.feature3.title", body: "landing.feature3.body" },
];

export function LandingPage() {
  const { t } = useI18n();
  return (
    <div className="min-h-screen">
      <header className="mx-auto flex max-w-5xl items-center justify-between px-4 py-4">
        <p className="text-lg font-bold text-indigo-700 dark:text-indigo-300">{t("app.name")}</p>
        <Link to="/login" className="rounded-lg px-3 py-2 text-sm font-medium hover:bg-slate-200 dark:hover:bg-slate-800">
          {t("landing.signIn")}
        </Link>
      </header>

      <main id="main" className="mx-auto max-w-5xl px-4 pb-16 pt-6 md:pt-14">
        <FadeIn>
          <section className="space-y-5">
            <h1 className="text-3xl font-bold leading-tight md:text-5xl">{t("landing.headline")}</h1>
            <p className="max-w-2xl text-base text-slate-700 md:text-lg dark:text-slate-300">{t("landing.body")}</p>
            <div className="flex flex-wrap gap-3">
              <Link
                to="/register"
                className="rounded-xl bg-indigo-600 px-5 py-3 font-semibold text-white shadow hover:bg-indigo-700"
              >
                {t("landing.start")}
              </Link>
              <Link
                to="/login"
                className="rounded-xl border border-slate-300 px-5 py-3 font-semibold hover:bg-slate-100 dark:border-slate-600 dark:hover:bg-slate-800"
              >
                {t("landing.signIn")}
              </Link>
            </div>
          </section>

          <section className="mt-12 grid gap-4 md:grid-cols-3" aria-label={t("app.tagline")}>
            {FEATURES.map((feature) => (
              <article
                key={feature.title}
                className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
              >
                <h2 className="text-lg font-semibold">{t(feature.title)}</h2>
                <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">{t(feature.body)}</p>
              </article>
            ))}
          </section>
        </FadeIn>
      </main>
    </div>
  );
}
