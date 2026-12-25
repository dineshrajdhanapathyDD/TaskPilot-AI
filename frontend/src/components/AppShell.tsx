import { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { NavLink, Outlet } from "react-router-dom";
import { getSettings } from "../api/endpoints";
import { useAuth, useSession } from "../auth";
import { useI18n, type MessageKey } from "../i18n";
import { useTheme } from "../theme";

const NAV_ITEMS: { to: string; label: MessageKey }[] = [
  { to: "/dashboard", label: "nav.dashboard" },
  { to: "/command", label: "nav.command" },
  { to: "/tasks", label: "nav.tasks" },
  { to: "/activity", label: "nav.activity" },
  { to: "/planner", label: "nav.planner" },
  { to: "/history", label: "nav.history" },
  { to: "/settings", label: "nav.settings" },
];

const LINK_BASE = "rounded-lg px-3 py-2 text-sm font-medium whitespace-nowrap";
const LINK_IDLE = "text-slate-700 hover:bg-slate-200 dark:text-slate-200 dark:hover:bg-slate-800";
const LINK_ACTIVE = "bg-indigo-600 text-white";

/** Signed-in layout. Side navigation on wide screens, a scrolling bar on phones. Loads the user's
 * settings once and applies the UI language and theme from them. */
export function AppShell() {
  const { t, setLang } = useI18n();
  const { setTheme } = useTheme();
  const { token } = useSession();
  const { signOut } = useAuth();

  const settings = useQuery({ queryKey: ["settings"], queryFn: () => getSettings(token) });
  useEffect(() => {
    if (settings.data) {
      setLang(settings.data.lang_ui);
      setTheme(settings.data.theme);
    }
  }, [settings.data, setLang, setTheme]);

  return (
    <div className="min-h-screen md:flex">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-lg focus:bg-white focus:px-3 focus:py-2 dark:focus:bg-slate-800"
      >
        {t("common.skipToContent")}
      </a>

      <aside className="hidden border-r border-slate-200 bg-white md:sticky md:top-0 md:flex md:h-screen md:w-60 md:flex-col md:gap-6 md:p-4 dark:border-slate-800 dark:bg-slate-900">
        <p className="text-lg font-bold text-indigo-700 dark:text-indigo-300">{t("app.name")}</p>
        <nav aria-label={t("nav.main")} className="flex flex-col gap-1">
          {NAV_ITEMS.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              className={({ isActive }) => `${LINK_BASE} ${isActive ? LINK_ACTIVE : LINK_IDLE}`}
            >
              {t(item.label)}
            </NavLink>
          ))}
        </nav>
        <button
          type="button"
          onClick={signOut}
          className="mt-auto rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium hover:bg-slate-100 dark:border-slate-600 dark:hover:bg-slate-800"
        >
          {t("nav.signOut")}
        </button>
      </aside>

      <div className="min-w-0 flex-1">
        <header className="flex items-center justify-between gap-3 border-b border-slate-200 bg-white px-4 py-3 md:hidden dark:border-slate-800 dark:bg-slate-900">
          <p className="font-bold text-indigo-700 dark:text-indigo-300">{t("app.name")}</p>
          <button
            type="button"
            onClick={signOut}
            className="rounded-lg border border-slate-300 px-3 py-1 text-sm font-medium dark:border-slate-600"
          >
            {t("nav.signOut")}
          </button>
        </header>
        <nav
          aria-label={t("nav.main")}
          className="flex gap-2 overflow-x-auto border-b border-slate-200 bg-white px-3 py-2 md:hidden dark:border-slate-800 dark:bg-slate-900"
        >
          {NAV_ITEMS.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              className={({ isActive }) => `${LINK_BASE} ${isActive ? LINK_ACTIVE : LINK_IDLE}`}
            >
              {t(item.label)}
            </NavLink>
          ))}
        </nav>

        <main id="main" className="mx-auto max-w-5xl p-4 md:p-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
