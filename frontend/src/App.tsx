import { Navigate, Route, Routes } from "react-router-dom";
import { RequireAuth } from "./components/RequireAuth";
import { AppShell } from "./components/AppShell";
import { LandingPage } from "./pages/Landing";
import { LoginPage } from "./pages/Login";
import { RegisterPage } from "./pages/Register";
import { DashboardPage } from "./pages/Dashboard";
import { CommandCenterPage } from "./pages/CommandCenter";
import { TasksPage } from "./pages/Tasks";
import { AgentActivityPage } from "./pages/AgentActivity";
import { PlannerPage } from "./pages/Planner";
import { HistoryPage } from "./pages/History";
import { SettingsPage } from "./pages/Settings";

export function App() {
  return (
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
  );
}
