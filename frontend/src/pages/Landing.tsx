import { Link } from "react-router-dom";
import { FadeIn } from "../components/FadeIn";
import { useI18n, type MessageKey } from "../i18n";

const FEATURES: { title: MessageKey; body: MessageKey }[] = [
  { title: "landing.feature1.title", body: "landing.feature1.body" },
  { title: "landing.feature2.title", body: "landing.feature2.body" },
  { title: "landing.feature3.title", body: "landing.feature3.body" },
];

/** A static sample of the dashboard's next-task panel, so visitors see the idea before signing up. */
function SampleNextTask() {
  const { t } = useI18n();
  return (
    <div
      aria-hidden="true"
      className="rounded-xl border border-brand-600 bg-brand-50 p-5 shadow-sm dark:border-brand-400 dark:bg-brand-950"
    >
      <p className="text-sm font-semibold text-brand-800 dark:text-brand-200">{t("dashboard.nextThing")}</p>
      <p className="mt-2 text-xl font-semibold leading-snug">Prepare for my AWS exam</p>
      <p className="mt-2 text-sm text-slate-700 dark:text-slate-300">{t("dashboard.nextMinutes", { minutes: 120 })}</p>
    </div>
  );
}

export function LandingPage() {
  const { t } = useI18n();
  return (
    <div className="flex min-h-screen flex-col">
      <header className="mx-auto flex w-full max-w-5xl items-center justify-between px-4 py-4">
        <p className="text-lg font-bold text-brand-700 dark:text-brand-200">{t("app.name")}</p>
        <Link to="/login" className="rounded-lg px-3 py-2 text-sm font-medium hover:bg-slate-200 dark:hover:bg-slate-800">
          {t("landing.signIn")}
        </Link>
      </header>

      <main id="main" className="mx-auto w-full max-w-5xl flex-1 px-4 pb-16 pt-6 md:pt-14">
        <FadeIn>
          <div className="grid gap-10 md:grid-cols-[1.2fr_1fr] md:items-center">
            <section className="space-y-5">
              <p className="text-base font-medium text-brand-700 dark:text-brand-200">{t("app.tagline")}</p>
              <h1 className="text-3xl font-bold leading-tight md:text-5xl">{t("landing.headline")}</h1>
              <p className="max-w-xl text-base text-slate-700 md:text-lg dark:text-slate-300">{t("landing.body")}</p>
              <div className="flex flex-wrap gap-3">
                <Link
                  to="/register"
                  className="rounded-xl bg-brand-700 px-5 py-3 font-semibold text-white hover:bg-brand-800"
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
            <SampleNextTask />
          </div>

          <section className="mt-14 divide-y divide-slate-200 border-y border-slate-200 dark:divide-slate-800 dark:border-slate-800" aria-label={t("app.tagline")}>
            {FEATURES.map((feature) => (
              <article key={feature.title} className="grid gap-2 py-5 md:grid-cols-[1fr_2fr] md:gap-8">
                <h2 className="text-lg font-semibold">{t(feature.title)}</h2>
                <p className="text-sm text-slate-600 md:text-base dark:text-slate-300">{t(feature.body)}</p>
              </article>
            ))}
          </section>
        </FadeIn>
      </main>

      <footer className="mx-auto w-full max-w-5xl px-4 pb-8 text-sm text-slate-600 dark:text-slate-400">
        {t("landing.madeBy")}
      </footer>
    </div>
  );
}
