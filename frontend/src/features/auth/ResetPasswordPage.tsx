import { useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { errorMessage } from "../../lib/api/client";
import { resetPassword } from "../../lib/api/endpoints";

export function ResetPasswordPage() {
  const [params] = useSearchParams();
  const token = params.get("token") ?? "";
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    if (password.length < 8) {
      setError("Password must be at least 8 characters");
      return;
    }
    if (password !== confirm) {
      setError("Passwords do not match");
      return;
    }
    setBusy(true);
    try {
      await resetPassword(token, password);
      setDone(true);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  if (done) {
    return (
      <div className="mx-auto mt-16 max-w-sm px-4">
        <h1 className="text-2xl font-bold">Password changed</h1>
        <p role="status" className="mt-3 text-sm">You were signed out everywhere. Sign in with your new password.</p>
        <Link className="btn btn-primary mt-6" to="/signin">Sign in</Link>
      </div>
    );
  }

  return (
    <div className="mx-auto mt-16 max-w-sm px-4">
      <h1 className="text-2xl font-bold">Choose a new password</h1>
      <form onSubmit={submit} className="card mt-6 space-y-4">
        {!token && <p role="alert" className="rounded bg-red-50 p-2 text-sm text-red-800">This reset link is incomplete.</p>}
        {error && <p role="alert" className="rounded bg-red-50 p-2 text-sm text-red-800">{error}</p>}
        <div>
          <label className="label" htmlFor="rp-password">New password</label>
          <input id="rp-password" type="password" className="input" autoComplete="new-password"
            value={password} onChange={(e) => setPassword(e.target.value)} />
        </div>
        <div>
          <label className="label" htmlFor="rp-confirm">Confirm new password</label>
          <input id="rp-confirm" type="password" className="input" autoComplete="new-password"
            value={confirm} onChange={(e) => setConfirm(e.target.value)} />
        </div>
        <button type="submit" className="btn btn-primary w-full" disabled={busy || !token}>
          {busy ? "Saving…" : "Change password"}
        </button>
      </form>
    </div>
  );
}
