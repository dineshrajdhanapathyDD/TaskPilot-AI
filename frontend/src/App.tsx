import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { RequireAuth } from "./components/RequireAuth";
import { AppShell } from "./components/AppShell";
import { LandingPage } from "./pages/Landing";
import { LoginPage } from "./pages/Login";
import { RegisterPage } from "./pages/Register";
import { useI18n } from "./i18n";

// Signed-in pages load on first visit. The landing and sign-in pages stay in the first bundle,
// because they are the first screen a visitor sees. Recharts loads only with the pages that use it.
const DashboardPage = lazy(() => import("./pages/Dashboard").then((m) => ({ default: m.DashboardPage })));
const CommandCenterPage = lazy(() => import("./pages/CommandCenter").then((m) => ({ default: m.CommandCenterPage })));
const TasksPage = lazy(() => import("./pages/Tasks").then((m) => ({ default: m.TasksPage })));
const AgentActivityPage = lazy(() => import("./pages/AgentActivity").then((m) => ({ default: m.AgentActivityPage })));
const PlannerPage = lazy(() => import("./pages/Planner").then((m) => ({ default: m.PlannerPage })));
const HistoryPage = lazy(() => import("./pages/History").then((m) => ({ default: m.HistoryPage })));
const SettingsPage = lazy(() => import("./pages/Settings").then((m) => ({ default: m.SettingsPage })));
export function App() {
  const { t } = useI18n();
  return (
    <Suspense fallback={<p role="status" className="p-6 text-sm">{t("common.loading")}</p>}>
      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
        <Route element={<RequireAuth />}>
          <Route element={<AppShell />}>
            <Route path="/dashboard" element={<DashboardPage />} />
            <Route path="/command" element={<CommandCenterPage />} />
            <Route path="/tasks" element={<TasksPage />} />
            <Route path="/activity" element={<AgentActivityPage />} />
            <Route path="/planner" element={<PlannerPage />} />
            <Route path="/history" element={<HistoryPage />} />
            <Route path="/settings" element={<SettingsPage />} />
          </Route>
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Suspense>
  );
}
