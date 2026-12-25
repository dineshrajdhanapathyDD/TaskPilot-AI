import { Navigate, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "../auth";

/** Route guard. Signed-out visitors go to the sign-in page and come back to the page they asked for. */
export function RequireAuth() {
  const { session } = useAuth();
  const location = useLocation();
  if (!session) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }
  return <Outlet />;
}
