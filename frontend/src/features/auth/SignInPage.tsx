import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { z } from "zod";
import { ApiError, errorMessage } from "../../lib/api/client";
import { resendVerification } from "../../lib/api/endpoints";
import { useAuth } from "../../lib/auth/AuthContext";

const schema = z.object({
  email: z.string().trim().min(1, "Email is required").email("Enter a valid email address"),
  password: z.string().min(8, "Password must be at least 8 characters"),
  confirmPassword: z.string().optional(),
  displayName: z.string().max(120, "Name is too long").optional(),
});
type FormValues = z.infer<typeof schema>;

function CheckEmail({ email, onBack }: { email: string; onBack: () => void }) {
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const resend = async () => {
    setBusy(true);
    try {
      await resendVerification(email);
      setNotice("If that account still needs verification, a new link is on its way.");
    } catch (err) {
      setNotice(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="mx-auto mt-16 max-w-sm px-4">
      <h1 className="text-2xl font-bold">Check your email</h1>
      <p className="mt-2 text-sm">
        We sent a verification link to <strong>{email}</strong>. Open it to finish creating your account.
      </p>
      {notice && <p role="status" className="mt-4 rounded bg-green-50 p-2 text-sm text-green-800">{notice}</p>}
      <div className="mt-6 flex justify-between text-sm">
        <button type="button" className="text-indigo-700 underline" onClick={onBack}>Back to sign in</button>
        <button type="button" className="text-indigo-700 underline disabled:text-gray-400" disabled={busy} onClick={() => void resend()}>
          Resend email
        </button>
      </div>
    </div>
  );
}

export function SignInPage() {
  const { session, signIn, signUp } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [mode, setMode] = useState<"signin" | "signup">(params.get("mode") === "signup" ? "signup" : "signin");
  const [showPassword, setShowPassword] = useState(false);
  const [authError, setAuthError] = useState<string | null>(null);
  const [sentTo, setSentTo] = useState<string | null>(null);
  const [unverified, setUnverified] = useState<string | null>(null);
  const {
    register, handleSubmit, setError, formState: { errors, isSubmitting },
  } = useForm<FormValues>({ resolver: zodResolver(schema) });

  if (session) return <Navigate to="/" replace />;
  if (sentTo) return <CheckEmail email={sentTo} onBack={() => { setSentTo(null); setMode("signin"); }} />;

  const resendFor = async (email: string) => {
    try {
      await resendVerification(email);
    } catch (err) {
      setAuthError(errorMessage(err));
      return;
    }
    setSentTo(email);
  };

  const onSubmit = async (values: FormValues) => {
    setAuthError(null);
    setUnverified(null);
    try {
      if (mode === "signin") {
        await signIn(values.email, values.password);
        navigate("/");
      } else {
        if (values.password !== (values.confirmPassword ?? "")) {
          setError("confirmPassword", { message: "Passwords do not match" });
          return;
        }
        await signUp(values.email, values.password, values.displayName || undefined);
        setSentTo(values.email);
      }
    } catch (e) {
      setAuthError(e instanceof Error ? e.message : "Authentication failed");
      if (e instanceof ApiError && e.code === "email_not_verified") setUnverified(values.email);
    }
  };

  const toggle = (
    <button type="button" className="absolute inset-y-0 right-2 text-xs font-medium text-indigo-700"
      aria-pressed={showPassword} onClick={() => setShowPassword((s) => !s)}>
      {showPassword ? "Hide" : "Show"}
    </button>
  );

  return (
    <div className="mx-auto mt-16 max-w-sm px-4">
      <h1 className="text-2xl font-bold">{mode === "signin" ? "Sign in to ReserveHub" : "Create your account"}</h1>
      <form onSubmit={handleSubmit(onSubmit)} noValidate className="card mt-6 space-y-4">
        {authError && (
          <div role="alert" className="rounded bg-red-50 p-2 text-sm text-red-800">
            <p>{authError}</p>
            {unverified && (
              <button type="button" className="mt-1 underline" onClick={() => void resendFor(unverified)}>
                Resend verification email
              </button>
            )}
          </div>
        )}
        {mode === "signup" && (
          <div>
            <label className="label" htmlFor="displayName">Display name (optional)</label>
            <input id="displayName" className="input" autoComplete="name" {...register("displayName")} />
            {errors.displayName && <p className="field-error">{errors.displayName.message}</p>}
          </div>
        )}
        <div>
          <label className="label" htmlFor="email">Email</label>
          <input id="email" type="email" className="input" autoComplete="email"
            aria-invalid={!!errors.email} {...register("email")} />
          {errors.email && <p className="field-error">{errors.email.message}</p>}
        </div>
        <div>
          <label className="label" htmlFor="password">Password</label>
          <div className="relative">
            <input id="password" type={showPassword ? "text" : "password"} className="input pr-14"
              autoComplete={mode === "signin" ? "current-password" : "new-password"}
              aria-invalid={!!errors.password} {...register("password")} />
            {toggle}
          </div>
          {errors.password && <p className="field-error">{errors.password.message}</p>}
          {mode === "signin" && (
            <p className="mt-2 text-sm"><Link to="/forgot-password" className="text-indigo-700 underline">Forgot password?</Link></p>
          )}
        </div>
        {mode === "signup" && (
          <div>
            <label className="label" htmlFor="confirmPassword">Confirm password</label>
            <input id="confirmPassword" type={showPassword ? "text" : "password"} className="input"
              autoComplete="new-password" aria-invalid={!!errors.confirmPassword}
              {...register("confirmPassword")} />
            {errors.confirmPassword && <p className="field-error">{errors.confirmPassword.message}</p>}
          </div>
        )}
        <button type="submit" className="btn btn-primary w-full" disabled={isSubmitting}>
          {isSubmitting ? "Please wait…" : mode === "signin" ? "Sign in" : "Sign up"}
        </button>
      </form>
      <p className="mt-4 text-center text-sm">
        {mode === "signin" ? "New here?" : "Already registered?"}{" "}
        <button type="button" className="font-medium text-indigo-700 underline"
          onClick={() => { setMode(mode === "signin" ? "signup" : "signin"); setAuthError(null); setUnverified(null); setShowPassword(false); }}>
          {mode === "signin" ? "Create an account" : "Sign in"}
        </button>
      </p>
    </div>
  );
}
