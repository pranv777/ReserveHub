import { ApiError, setRefresher, setTokenProvider } from "../api/client";
import { refreshTokens } from "../api/endpoints";
import type { AuthResponse } from "../api/types";

export const SESSION_KEY = "reservehub.session";

export interface Session {
  access_token: string;
  refresh_token: string;
  refresh_expires_at: number; // epoch ms; the session lives as long as the refresh token
  user: { id: string; email: string | null };
}

let current: Session | null = null;
setTokenProvider(async () => current?.access_token ?? null);

export const currentRefreshToken = (): string | null => current?.refresh_token ?? null;

function persist(): void {
  try {
    if (current) localStorage.setItem(SESSION_KEY, JSON.stringify(current));
    else localStorage.removeItem(SESSION_KEY);
  } catch {
    /* storage unavailable: session lasts until reload */
  }
}

export function readStoredSession(): Session | null {
  try {
    const raw = localStorage.getItem(SESSION_KEY);
    const parsed = raw ? (JSON.parse(raw) as Session) : null;
    current = parsed && parsed.refresh_expires_at > Date.now() ? parsed : null;
    if (!current && raw) localStorage.removeItem(SESSION_KEY);
  } catch {
    current = null;
  }
  return current;
}

export function storeSession(res: AuthResponse): Session {
  current = {
    access_token: res.access_token,
    refresh_token: res.refresh_token,
    refresh_expires_at: Date.now() + res.refresh_expires_in * 1000,
    user: { id: res.user.id, email: res.user.email },
  };
  persist();
  return current;
}

export function clearStoredSession(): void {
  current = null;
  persist();
}

async function doRefresh(): Promise<boolean> {
  const used = current?.refresh_token;
  if (!used) return false;
  try {
    storeSession(await refreshTokens(used));
    return true;
  } catch (e) {
    if (!(e instanceof ApiError) || e.status !== 401) throw e; // offline/5xx: keep the session
    // Another tab may have rotated the token first: adopt its session instead of signing out.
    const latest = readStoredSession();
    return !!latest && latest.refresh_token !== used;
  }
}

let inflight: Promise<boolean> | null = null;
/** Single-flight: concurrent 401s in this tab share one refresh call. */
export function refreshSession(): Promise<boolean> {
  inflight ??= doRefresh().finally(() => {
    inflight = null;
  });
  return inflight;
}
setRefresher(refreshSession);
