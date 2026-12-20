import { useState } from "react";
import { RefreshCw, ShieldCheck, LogOut } from "lucide-react";
import { Panel, StatusBadge } from "../components/ui";
import { useViewerRole } from "../context/RoleContext";

export function AccountSettingsPage() {
  const { account, role, refreshAccount, logout, workspaceView, setWorkspaceView } = useViewerRole();
  const [refreshing, setRefreshing] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  if (!account) return null;

  async function handleRefresh() {
    setRefreshing(true);
    setMessage(null);
    const updated = await refreshAccount();
    setRefreshing(false);
    setMessage(updated ? `Verified effective role: ${updated.role}.` : "Session expired.");
  }

  const expiresText = account.session_expires_at
    ? new Date(account.session_expires_at * 1000).toLocaleString()
    : "Current session";

  return (
    <div className="mx-auto max-w-3xl px-4 py-8 sm:px-6 space-y-5">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-ink">Account Settings</h1>
        <p className="text-sm text-muted">
          Identity, server-verified permissions, and active session details.
        </p>
      </div>

      <Panel className="p-6 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-subtle pb-4">
          <div className="space-y-0.5">
            <h2 className="text-base font-semibold text-ink">
              {account.display_name || account.username}
            </h2>
            <p className="font-numeric text-xs text-muted">{account.username}</p>
          </div>
          <StatusBadge tone={role === "developer" ? "blue" : role === "business" ? "warning" : "neutral"}>
            <ShieldCheck className="h-3.5 w-3.5" />
            Effective Role: {role}
          </StatusBadge>
        </div>

        <dl className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
          <div className="rounded-md border border-subtle bg-elevated p-3">
            <dt className="text-muted">Sign-in Provider</dt>
            <dd className="mt-1 font-medium capitalize text-ink">
              {account.auth_provider || "password"}
            </dd>
          </div>
          <div className="rounded-md border border-subtle bg-elevated p-3">
            <dt className="text-muted">Verified Email</dt>
            <dd className="mt-1 font-medium text-ink">
              {account.email
                ? `${account.email} (${account.email_verified ? "verified" : "unverified"})`
                : "Not linked"}
            </dd>
          </div>
          <div className="rounded-md border border-subtle bg-elevated p-3">
            <dt className="text-muted">Session Expires</dt>
            <dd className="mt-1 font-numeric text-ink">{expiresText}</dd>
          </div>
          <div className="rounded-md border border-subtle bg-elevated p-3">
            <dt className="text-muted">Displayed Workspace</dt>
            <dd className="mt-1 font-medium capitalize text-ink">{workspaceView}</dd>
          </div>
        </dl>

        {role === "developer" && (
          <div className="rounded-md border border-accent/25 bg-accent-soft p-3.5 flex flex-wrap items-center justify-between gap-3 text-xs">
            <div>
              <p className="font-semibold text-ink">Developer Preview Switch</p>
              <p className="text-muted">
                Preview the buyer interface without changing your backend authorization.
              </p>
            </div>
            <button
              type="button"
              onClick={() =>
                setWorkspaceView(workspaceView === "developer" ? "buyer" : "developer")
              }
              className="rounded-md bg-navy px-3 py-1.5 font-medium text-white"
            >
              Switch to {workspaceView === "developer" ? "Buyer Preview" : "Developer Workspace"}
            </button>
          </div>
        )}

        {message && (
          <p className="text-xs text-muted">{message}</p>
        )}

        <div className="flex flex-wrap items-center gap-3 pt-2 border-t border-subtle">
          <button
            type="button"
            onClick={() => void handleRefresh()}
            disabled={refreshing}
            className="inline-flex items-center gap-1.5 rounded-md border border-subtle bg-surface px-3.5 py-2 text-xs font-medium text-ink hover:bg-elevated disabled:opacity-60"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`} />
            Verify Role & Session
          </button>
          <button
            type="button"
            onClick={logout}
            className="inline-flex items-center gap-1.5 rounded-md border border-status-danger/30 bg-red-50 px-3.5 py-2 text-xs font-medium text-status-danger hover:bg-red-100"
          >
            <LogOut className="h-3.5 w-3.5" />
            Sign out
          </button>
        </div>
      </Panel>
    </div>
  );
}
