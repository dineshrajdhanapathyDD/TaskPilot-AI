import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { setUnauthorizedHandler } from "../api/client";

export interface Session {
  token: string;
  email: string;
}

interface AuthValue {
  session: Session | null;
  // True after the API rejects the token, so the sign-in page can say why the user is there.
  expired: boolean;
  signIn: (session: Session) => void;
  signOut: () => void;
}

const AuthContext = createContext<AuthValue | null>(null);

/**
 * Holds the access token in memory only. It is not written to localStorage or a cookie, so a
 * page reload asks the user to sign in again. The token is never sent to anything but the API.
 */
export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(null);
  const [expired, setExpired] = useState(false);
  const queryClient = useQueryClient();

  const signIn = useCallback((next: Session) => {
    setExpired(false);
    setSession(next);
  }, []);

  const signOut = useCallback(() => {
    setSession(null);
    setExpired(false);
    // Cached data belongs to the signed-in user, so it goes when they sign out.
    queryClient.clear();
  }, [queryClient]);

  const expire = useCallback(() => {
    setSession(null);
    setExpired(true);
    queryClient.clear();
  }, [queryClient]);

  useEffect(() => {
    setUnauthorizedHandler(expire);
    return () => setUnauthorizedHandler(null);
  }, [expire]);

  const value = useMemo(
    () => ({ session, expired, signIn, signOut }),
    [session, expired, signIn, signOut],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthValue {
  const value = useContext(AuthContext);
  if (!value) {
    throw new Error("useAuth must be used inside AuthProvider.");
  }
  return value;
}

/** The signed-in session. Only call this below RequireAuth, which guarantees one. */
export function useSession(): Session {
  const { session } = useAuth();
  if (!session) {
    throw new Error("useSession was called without a signed-in user.");
  }
  return session;
}
