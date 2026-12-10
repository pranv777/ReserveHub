import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { errorMessage } from "../../lib/api/client";
import { useAuth } from "../../lib/auth/AuthContext";

export function VerifyEmailPage() {
  const [params] = useSearchParams();
  const { verifyEmail } = useAuth();
  const navigate = useNavigate();
  const token = params.get("token");
  const [error, setError] = useState<string | null>(token ? null : "This verification link is incomplete.");
  const started = useRef(false);

  useEffect(() => {
    if (!token || started.current) return;
    started.current = true; // StrictMode runs effects twice and the token is single-use
    verifyEmail(token)
      .then(() => navigate("/", { replace: true }))
      .catch((e: unknown) => setError(errorMessage(e)));
  }, [token, verifyEmail, navigate]);

  return (
    <div className="mx-auto mt-16 max-w-sm px-4 text-center">
      {error ? (
        <>
          <h1 className="text-2xl font-bold">Could not verify your email</h1>
          <p role="alert" className="mt-3 text-sm text-red-800">{error}</p>
          <p className="mt-4 text-sm">
            Links expire and work once. <Link className="text-indigo-700 underline" to="/signin">Sign in</Link> to
            request a new one.
          </p>
        </>
      ) : (
        <p role="status">Verifying your email…</p>
      )}
    </div>
  );
}
