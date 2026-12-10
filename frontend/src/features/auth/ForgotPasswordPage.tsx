import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { errorMessage } from "../../lib/api/client";
import { forgotPassword } from "../../lib/api/endpoints";

export function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await forgotPassword(email.trim());
      setDone(true);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto mt-16 max-w-sm px-4">
      <h1 className="text-2xl font-bold">Reset your password</h1>
      {done ? (
        <p role="status" className="card mt-6 text-sm">
          If an account exists for <strong>{email}</strong>, a reset link is on its way. It expires in an hour.
        </p>
      ) : (
        <form onSubmit={submit} className="card mt-6 space-y-4">
          {error && <p role="alert" className="rounded bg-red-50 p-2 text-sm text-red-800">{error}</p>}
          <div>
            <label className="label" htmlFor="fp-email">Email</label>
            <input id="fp-email" type="email" required className="input" autoComplete="email"
              value={email} onChange={(e) => setEmail(e.target.value)} />
          </div>
          <button type="submit" className="btn btn-primary w-full" disabled={busy}>
            {busy ? "Sending…" : "Send reset link"}
          </button>
        </form>
      )}
      <p className="mt-4 text-center text-sm"><Link className="text-indigo-700 underline" to="/signin">Back to sign in</Link></p>
    </div>
  );
}
