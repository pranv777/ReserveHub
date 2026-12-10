import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { setUnauthorizedHandler } from "../api/client";
import { getMe, login, logout, register, verifyEmail as verifyEmailRequest } from "../api/endpoints";
import type { Me } from "../api/types";
import {
  SESSION_KEY, clearStoredSession, currentRefreshToken, readStoredSession, storeSession, type Session,
} from "./session";

interface AuthState {
  session: Session | null;
  loading: boolean;
  signIn: (email: string, password: string) => Promise<void>;
  /** Creates the account and emails a verification link; does not sign in. */
  signUp: (email: string, password: string, displayName?: string) => Promise<void>;
  verifyEmail: (token: string) => Promise<void>;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(() => readStoredSession());
  const queryClient = useQueryClient();

  const endSession = useCallback(() => {
    clearStoredSession();
    setSession(null);
    queryClient.clear();
  }, [queryClient]);

  useEffect(() => {
    setUnauthorizedHandler(endSession); // refresh failed / token revoked -> back to sign in
    const onStorage = (e: StorageEvent) => {
      if (e.key === SESSION_KEY) setSession(readStoredSession()); // sign in/out in another tab
    };
    window.addEventListener("storage", onStorage);
    return () => {
      setUnauthorizedHandler(null);
      window.removeEventListener("storage", onStorage);
    };
  }, [endSession]);

  const signIn = useCallback(async (email: string, password: string) => {
    setSession(storeSession(await login(email, password)));
  }, []);

  const signUp = useCallback(async (email: string, password: string, displayName?: string) => {
    // Only identity data is sent. There is no role field: roles live in the API database.
    await register(email, password, displayName);
  }, []);

  const verifyEmail = useCallback(async (token: string) => {
    setSession(storeSession(await verifyEmailRequest(token)));
  }, []);

  const signOut = useCallback(async () => {
    const refreshToken = currentRefreshToken(); // latest value: it rotates on every refresh
    if (refreshToken) {
      try {
        await logout(refreshToken);
      } catch {
        /* sign out locally even if the server is unreachable */
      }
    }
    endSession();
  }, [endSession]);

  const value = useMemo(
    () => ({ session, loading: false, signIn, signUp, verifyEmail, signOut }),
    [session, signIn, signUp, verifyEmail, signOut],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}

/** Role comes from the API (/me). Used only to shape navigation; the API enforces permissions. */
export function useMe(): { me: Me | undefined; isLoading: boolean } {
  const { session } = useAuth();
  const q = useQuery({ queryKey: ["me", session?.user.id], queryFn: getMe, enabled: !!session, staleTime: 60_000 });
  return { me: q.data, isLoading: q.isLoading };
}
