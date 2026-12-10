import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "../api/client";
import { AuthProvider, useAuth, useMe } from "./AuthContext";
import { SESSION_KEY, clearStoredSession } from "./session";

const login = vi.fn();
const register = vi.fn();
const getMe = vi.fn();
const logout = vi.fn();
const verifyEmail = vi.fn();
const refreshTokens = vi.fn();
vi.mock("../api/endpoints", () => ({
  login: (...a: unknown[]) => login(...a),
  register: (...a: unknown[]) => register(...a),
  logout: (...a: unknown[]) => logout(...a),
  verifyEmail: (...a: unknown[]) => verifyEmail(...a),
  refreshTokens: (...a: unknown[]) => refreshTokens(...a),
  getMe: (...a: unknown[]) => getMe(...a),
}));

const user = { id: "u1", email: "m@example.com", display_name: null, role: "admin" as const };
const authResponse = {
  access_token: "tok", token_type: "bearer", expires_in: 900,
  refresh_token: "rt", refresh_expires_in: 86400, user,
};

beforeEach(() => {
  const storedValues = new Map<string, string>();

  const storage: Storage = {
    get length() {
      return storedValues.size;
    },
    clear() {
      storedValues.clear();
    },
    getItem(key: string) {
      return storedValues.get(key) ?? null;
    },
    key(index: number) {
      return Array.from(storedValues.keys())[index] ?? null;
    },
    removeItem(key: string) {
      storedValues.delete(key);
    },
    setItem(key: string, value: string) {
      storedValues.set(key, String(value));
    },
  };

  vi.stubGlobal("localStorage", storage);

  for (const mock of [
    login,
    register,
    getMe,
    logout,
    verifyEmail,
    refreshTokens,
  ]) {
    mock.mockReset();
  }

  clearStoredSession();

  login.mockResolvedValue(authResponse);
  verifyEmail.mockResolvedValue(authResponse);
  refreshTokens.mockResolvedValue(authResponse);
  register.mockResolvedValue({
    message: "Account created. Check your email for a verification link.",
  });
  logout.mockResolvedValue(undefined);
  getMe.mockResolvedValue(user);
});

function setup() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>
      <AuthProvider>{children}</AuthProvider>
    </QueryClientProvider>
  );
  return { client, ...renderHook(() => ({ auth: useAuth(), me: useMe() }), { wrapper }) };
}

describe("AuthProvider", () => {
  it("starts signed out and does not load a profile", () => {
    const { result } = setup();
    expect(result.current.auth.session).toBeNull();
    expect(getMe).not.toHaveBeenCalled();
  });

  it("restores a stored session while the refresh token is valid", () => {
    localStorage.setItem(
      SESSION_KEY,
      JSON.stringify({ access_token: "t", refresh_token: "r", refresh_expires_at: Date.now() + 60_000, user: { id: "u1", email: "m@example.com" } }),
    );
    expect(setup().result.current.auth.session?.user.id).toBe("u1");
  });

  it("ignores and removes a stored session whose refresh token expired", () => {
    localStorage.setItem(
      SESSION_KEY,
      JSON.stringify({ access_token: "t", refresh_token: "r", refresh_expires_at: Date.now() - 1, user: { id: "u1", email: null } }),
    );
    expect(setup().result.current.auth.session).toBeNull();
    expect(localStorage.getItem(SESSION_KEY)).toBeNull();
  });

  it("signs in after verifying the email link", async () => {
    const { result } = setup();
    await act(() => result.current.auth.verifyEmail("link-token"));
    expect(verifyEmail).toHaveBeenCalledWith("link-token");
    expect(result.current.auth.session?.user.id).toBe("u1");
  });

  it("surfaces sign-in errors and stays signed out", async () => {
    login.mockRejectedValue(new ApiError(401, "invalid_credentials", "Invalid email or password."));
    const { result } = setup();
    await expect(result.current.auth.signIn("a@example.com", "bad")).rejects.toThrow("Invalid email or password.");
    expect(result.current.auth.session).toBeNull();
  });

  it("signs up with a display name, never sends a role, and does not sign in", async () => {
    const { result } = setup();
    await act(() => result.current.auth.signUp("n@example.com", "password123", "Priya"));
    expect(register).toHaveBeenCalledWith("n@example.com", "password123", "Priya");
    expect(JSON.stringify(register.mock.calls[0])).not.toContain("role");
    expect(result.current.auth.session).toBeNull();
  });

  it("surfaces sign-up errors", async () => {
    register.mockRejectedValue(new ApiError(409, "email_taken", "An account with this email already exists."));
    const { result } = setup();
    await expect(result.current.auth.signUp("n@example.com", "password123")).rejects.toThrow("already exists");
  });

  it("signs out: revokes the refresh token, clears storage and the query cache", async () => {
    const { result, client } = setup();
    await act(() => result.current.auth.signIn("a@example.com", "password123"));
    const clear = vi.spyOn(client, "clear");
    await act(() => result.current.auth.signOut());
    expect(logout).toHaveBeenCalledWith("rt");
    expect(result.current.auth.session).toBeNull();
    expect(localStorage.getItem(SESSION_KEY)).toBeNull();
    expect(clear).toHaveBeenCalled();
  });
});

describe("useMe", () => {
  it("loads the profile (and role) from the API when signed in", async () => {
    const { result } = setup();
    await act(() => result.current.auth.signIn("a@example.com", "password123"));
    await waitFor(() => expect(result.current.me.me?.role).toBe("admin"));
  });
});

describe("useAuth", () => {
  it("throws when used outside AuthProvider", () => {
    const spy = vi.spyOn(console, "error").mockImplementation(() => undefined);
    expect(() => renderHook(() => useAuth())).toThrow("useAuth must be used inside AuthProvider");
    spy.mockRestore();
  });
});
