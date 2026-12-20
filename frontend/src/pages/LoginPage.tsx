import { useState, type FormEvent } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { useViewerRole } from "../context/RoleContext";

export function LoginPage() {
  const { account, authenticate } = useViewerRole();
  const location = useLocation();
  const [register, setRegister] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  if (account) return <Navigate replace to={location.state?.from || "/"} />;

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    try {
      await authenticate(register ? "register" : "login", String(form.get("username")), String(form.get("password")));
    } catch {
      setError(register ? "Unable to register. Try a different username or reconnect." : "Sign-in failed. Check your details and connection.");
    } finally {
      setBusy(false);
    }
  }

  const title = register ? "Create buyer account" : "Sign in";
  const field = "mt-1 block w-full rounded-md border border-subtle bg-surface p-2.5 text-ink";
  return (
    <section className="mx-auto max-w-md px-5 py-14">
      <form onSubmit={submit} className="space-y-5 rounded-card border border-subtle bg-surface p-7 text-sm text-ink shadow-sm">
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        <p className="text-muted">Access your negotiations and history. Refreshing this tab signs you out.</p>
        <label className="block font-medium">Username
          <input className={field} autoComplete="username" required name="username" pattern="[a-zA-Z0-9_.\-]{3,48}" />
        </label>
        {register && <p className="text-xs text-muted">Use 3–48 letters, digits, periods, underscores or hyphens.</p>}
        <label className="block font-medium">Password
          <input className={field} type="password" required name="password" minLength={15} maxLength={128}
            autoComplete={register ? "new-password" : "current-password"} />
        </label>
        {register && <p className="text-xs text-muted">Use 15–128 characters.</p>}
        {error && <p role="alert" className="text-status-danger">{error}</p>}
        <button disabled={busy} className="w-full rounded-md bg-accent py-2.5 font-medium text-white">{busy ? "Please wait…" : title}</button>
        <button disabled={busy} className="w-full text-accent" type="button" onClick={() => { setRegister(!register); setError(""); }}>
          {register ? "Already registered? Sign in" : "Create buyer account"}
        </button>
      </form>
    </section>
  );
}
