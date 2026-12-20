import { Link } from "react-router-dom";
import { ShieldAlert } from "lucide-react";
import { Panel } from "../components/ui";
import { useViewerRole } from "../context/RoleContext";

interface AccessDeniedPageProps {
  requiredRole?: "developer" | "business";
}

export function AccessDeniedPage({ requiredRole = "developer" }: AccessDeniedPageProps) {
  const { role } = useViewerRole();
  const label = requiredRole === "developer" ? "verified developer" : "business client";

  return (
    <section className="mx-auto max-w-lg px-5 py-16">
      <Panel className="p-8 text-center space-y-4">
        <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-red-50 text-status-danger">
          <ShieldAlert className="h-6 w-6" />
        </div>
        <div className="space-y-1">
          <p className="font-numeric text-xs font-semibold uppercase tracking-wider text-status-danger">
            403 · Access Denied
          </p>
          <h1 className="text-xl font-semibold text-ink">Restricted Workspace</h1>
          <p className="text-sm text-muted">
            This page requires {label} authorization. Your current server-verified role is{" "}
            <span className="font-medium text-ink">{role}</span>.
          </p>
        </div>
        <div className="flex flex-wrap items-center justify-center gap-3 pt-2">
          <Link
            to="/"
            className="rounded-md bg-navy px-4 py-2 text-xs font-medium text-white hover:bg-ink/90"
          >
            Return to Home
          </Link>
          <Link
            to="/account"
            className="rounded-md border border-subtle bg-surface px-4 py-2 text-xs font-medium text-ink hover:bg-elevated"
          >
            Account Settings
          </Link>
        </div>
      </Panel>
    </section>
  );
}
