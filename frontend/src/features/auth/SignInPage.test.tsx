import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderAt } from "../../test/utils";
import { SignInPage } from "./SignInPage";
import { ApiError } from "../../lib/api/client";

const state = { session: null as unknown };
const signIn = vi.fn();
const signUp = vi.fn();

vi.mock("../../lib/auth/AuthContext", () => ({
  useAuth: () => ({
    session: state.session, loading: false, signIn, signUp, signOut: vi.fn(),
  }),
}));

type User = ReturnType<typeof userEvent.setup>;

beforeEach(() => {
  state.session = null;
  [signIn, signUp].forEach((m) => m.mockReset());
});

async function fillSignUp(user: User, over: { confirm?: string; name?: string } = {}) {
  await user.click(screen.getByRole("button", { name: "Create an account" }));
  if (over.name) await user.type(screen.getByLabelText("Display name (optional)"), over.name);
  await user.type(screen.getByLabelText("Email"), "new@example.com");
  await user.type(screen.getByLabelText("Password"), "password123");
  await user.type(screen.getByLabelText("Confirm password"), over.confirm ?? "password123");
  await user.click(screen.getByRole("button", { name: "Sign up" }));
}


describe("SignInPage: sign in", () => {
  it("shows field validation errors and does not call the provider", async () => {
    renderAt(<SignInPage />);
    await userEvent.type(screen.getByLabelText("Email"), "not-an-email");
    await userEvent.type(screen.getByLabelText("Password"), "short");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("Enter a valid email address")).toBeInTheDocument();
    expect(screen.getByText("Password must be at least 8 characters")).toBeInTheDocument();
    expect(signIn).not.toHaveBeenCalled();
  });

  it("signs in with valid credentials", async () => {
    signIn.mockResolvedValue(undefined);
    renderAt(<SignInPage />);
    await userEvent.type(screen.getByLabelText("Email"), "a@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "password123");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    await waitFor(() => expect(signIn).toHaveBeenCalledWith("a@example.com", "password123"));
  });

  it("surfaces authentication errors", async () => {
    signIn.mockRejectedValue(new Error("Invalid login credentials"));
    renderAt(<SignInPage />);
    await userEvent.type(screen.getByLabelText("Email"), "a@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "password123");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Invalid login credentials");
  });

  it("toggles password visibility", async () => {
    renderAt(<SignInPage />);
    const password = screen.getByLabelText("Password");
    expect(password).toHaveAttribute("type", "password");
    await userEvent.click(screen.getByRole("button", { name: "Show" }));
    expect(password).toHaveAttribute("type", "text");
    await userEvent.click(screen.getByRole("button", { name: "Hide" }));
    expect(password).toHaveAttribute("type", "password");
  });

  it("redirects signed-in users away from the page", () => {
    state.session = { user: { id: "u1" } };
    render(
      <MemoryRouter initialEntries={["/signin"]}>
        <Routes>
          <Route path="/signin" element={<SignInPage />} />
          <Route path="/" element={<div>home page</div>} />
        </Routes>
      </MemoryRouter>,
    );
    expect(screen.getByText("home page")).toBeInTheDocument();
  });

  it("opens the sign-up form when the link has ?mode=signup", () => {
    render(
      <MemoryRouter initialEntries={["/signin?mode=signup"]}>
        <Routes>
          <Route path="/signin" element={<SignInPage />} />
        </Routes>
      </MemoryRouter>,
    );
    expect(screen.getByRole("heading", { name: "Create your account" })).toBeInTheDocument();
  });

  it("offers to resend the link when the email is not verified", async () => {
    signIn.mockRejectedValue(new ApiError(403, "email_not_verified", "Please verify your email address before signing in."));
    renderAt(<SignInPage />);
    await userEvent.type(screen.getByLabelText("Email"), "a@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "password123");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("verify your email");
    expect(screen.getByRole("button", { name: "Resend verification email" })).toBeInTheDocument();
  });
});

describe("SignInPage: sign up", () => {
  it("rejects mismatched passwords without calling the provider", async () => {
    renderAt(<SignInPage />);
    await fillSignUp(userEvent.setup(), { confirm: "different123" });
    expect(await screen.findByText("Passwords do not match")).toBeInTheDocument();
    expect(signUp).not.toHaveBeenCalled();
  });

  it("toggles visibility for both password fields", async () => {
    renderAt(<SignInPage />);
    await userEvent.click(screen.getByRole("button", { name: "Create an account" }));
    await userEvent.click(screen.getByRole("button", { name: "Show" }));
    expect(screen.getByLabelText("Password")).toHaveAttribute("type", "text");
    expect(screen.getByLabelText("Confirm password")).toHaveAttribute("type", "text");
  });

  it("shows sign-up errors", async () => {
    signUp.mockRejectedValue(new Error("Password is too weak"));
    renderAt(<SignInPage />);
    await fillSignUp(userEvent.setup());
    expect(await screen.findByRole("alert")).toHaveTextContent("Password is too weak");
  });

  it("sends the display name, never a role, then asks the user to check their email", async () => {
    signUp.mockResolvedValue(undefined);
    renderAt(<SignInPage />);
    await fillSignUp(userEvent.setup(), { name: "Priya" });
    await waitFor(() => expect(signUp).toHaveBeenCalledWith("new@example.com", "password123", "Priya"));
    expect(JSON.stringify(signUp.mock.calls[0])).not.toContain("role");
    expect(await screen.findByRole("heading", { name: "Check your email" })).toBeInTheDocument();
    expect(screen.getByText("new@example.com")).toBeInTheDocument();
  });
});
