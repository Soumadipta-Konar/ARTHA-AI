import { useEffect, useState, type FormEvent } from "react";
import { Navigate, useLocation, useSearchParams } from "react-router-dom";
import { GoogleSignInButton } from "../components/GoogleSignInButton";
import { useViewerRole } from "../context/RoleContext";

export function LoginPage() {
  const { account, restoring, authenticate, authenticateGoogle } = useViewerRole();
  const location = useLocation();
  const [searchParams, setSearchParams] = useSearchParams();
  const [register, setRegister] = useState(
    () => searchParams.get("mode") === "register"
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [cancelled, setCancelled] = useState(false);

  useEffect(() => {
    setRegister(searchParams.get("mode") === "register");
    setError("");
    setCancelled(false);
  }, [searchParams]);

  const requestedFrom =
    typeof location.state?.from === "string" ? location.state.from : null;

  if (restoring) {
    return (
      <section className="mx-auto max-w-md px-4 py-14">
        <div className="h-72 shimmer rounded-card border border-subtle" />
      </section>
    );
  }

  if (account) {
    const defaultDestination = account.role === "developer" ? "/developer" : "/";
    return <Navigate replace to={requestedFrom || defaultDestination} />;
  }

  function switchMode(nextRegister: boolean) {
    setRegister(nextRegister);
    setError("");
    setCancelled(false);
    setSearchParams(nextRegister ? { mode: "register" } : {}, { replace: true });
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    setCancelled(false);
    try {
      await authenticate(
        register ? "register" : "login",
        String(form.get("username")),
        String(form.get("password"))
      );
    } catch (err: any) {
      const detail = err?.response?.data?.detail;
      setError(
        typeof detail === "string" && detail
          ? detail
          : register
          ? "Unable to register. Try a different username or reconnect."
          : "Sign-in failed. Check your details and connection."
      );
    } finally {
      setBusy(false);
    }
  }

  async function handleGoogleCredential(credential: string) {
    setBusy(true);
    setError("");
    setCancelled(false);
    try {
      await authenticateGoogle(credential);
    } catch (err: any) {
      const status = err?.response?.status;
      const detail = err?.response?.data?.detail;
      if (status === 409) {
        setError("An account with this email already exists. Automatic account linking is disabled.");
      } else if (status === 503) {
        setError(
          "Google sign-in is not configured on the backend server (GOOGLE_CLIENT_ID missing). You can still use username and password below."
        );
      } else if (status === 401 && typeof detail === "string" && detail) {
        setError(detail);
      } else if (status === 429) {
        setError("Too many sign-in attempts. Please wait a minute and try again.");
      } else {
        setError("Google sign-in failed. Please try again.");
      }
    } finally {
      setBusy(false);
    }
  }

  const title = register ? "Create buyer account" : "Sign in";
  const field = "mt-1 block w-full rounded-md border border-subtle bg-surface p-2.5 text-ink";

  return (
    <section className="mx-auto max-w-md px-4 py-10 sm:px-5 sm:py-14">
      <div className="space-y-5 rounded-card border border-subtle bg-surface p-6 sm:p-7 text-sm text-ink shadow-sm">
        <div
          role="tablist"
          aria-label="Authentication mode"
          className="grid grid-cols-2 rounded-lg border border-subtle bg-elevated p-1 text-xs font-medium"
        >
          <button
            type="button"
            role="tab"
            aria-selected={!register}
            disabled={busy}
            onClick={() => switchMode(false)}
            className={`rounded-md py-2 transition-colors ${
              !register ? "bg-surface text-ink shadow-sm" : "text-muted hover:text-ink"
            }`}
          >
            Sign in
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={register}
            disabled={busy}
            onClick={() => switchMode(true)}
            className={`rounded-md py-2 transition-colors ${
              register ? "bg-surface text-ink shadow-sm" : "text-muted hover:text-ink"
            }`}
          >
            Create account
          </button>
        </div>

        <div className="space-y-1">
          <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
          <p className="text-muted">
            Access your negotiations and history. Sessions remain active for up to 8 hours until you sign out.
          </p>
        </div>

        <div className="space-y-2">
          <GoogleSignInButton
            disabled={busy}
            onCredential={(cred) => void handleGoogleCredential(cred)}
            onError={(msg) => setError(msg)}
            onCancel={() => setCancelled(true)}
          />
          <p className="text-center text-[11px] text-muted">
            Sign in or register instantly with your verified Google account.
          </p>
          {cancelled && (
            <p className="text-center text-xs text-muted">Google sign-in cancelled.</p>
          )}
        </div>

        <div className="relative flex items-center py-1">
          <div className="flex-grow border-t border-subtle" />
          <span className="mx-3 shrink text-xs text-muted">or continue with password</span>
          <div className="flex-grow border-t border-subtle" />
        </div>

        <form onSubmit={submit} className="space-y-4">
          <label className="block font-medium">
            Username
            <input
              className={field}
              autoComplete="username"
              required
              name="username"
              pattern="[a-zA-Z0-9_.\-]{3,48}"
            />
          </label>
          {register && (
            <p className="text-xs text-muted">
              Use 3–48 letters, digits, periods, underscores or hyphens.
            </p>
          )}
          <label className="block font-medium">
            Password
            <input
              className={field}
              type="password"
              required
              name="password"
              minLength={15}
              maxLength={128}
              autoComplete={register ? "new-password" : "current-password"}
            />
          </label>
          {register && <p className="text-xs text-muted">Use 15–128 characters.</p>}
          {error && (
            <p role="alert" className="rounded-md border border-status-danger/30 bg-red-50 px-3 py-2 text-xs text-status-danger">
              {error}
            </p>
          )}
          <button
            disabled={busy}
            className="w-full rounded-md bg-accent py-2.5 font-medium text-white disabled:opacity-60"
          >
            {busy ? "Please wait…" : title}
          </button>
          <button
            disabled={busy}
            className="w-full text-accent"
            type="button"
            onClick={() => switchMode(!register)}
          >
            {register ? "Already have an account? Log in" : "Create buyer account"}
          </button>
        </form>
      </div>
    </section>
  );
}
