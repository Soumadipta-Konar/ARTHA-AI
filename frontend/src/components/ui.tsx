import type { ReactNode } from "react";
import { CountUp } from "../animations/motion";

export function Panel({
  children,
  className = "",
  interactive = false,
}: {
  children: ReactNode;
  className?: string;
  interactive?: boolean;
}) {
  return (
    <div
      className={`panel-anim rounded-card border border-subtle bg-surface shadow-card ${interactive ? "panel-interactive" : ""} ${className}`}
    >
      {children}
    </div>
  );
}

export function StatusBadge({
  tone = "neutral",
  children,
}: {
  tone?: "neutral" | "blue" | "navy" | "success" | "warning" | "danger";
  children: ReactNode;
}) {
  const styles: Record<string, string> = {
    neutral: "border-subtle bg-elevated text-muted",
    blue: "border-accent/25 bg-accent-soft text-accent",
    navy: "border-navy/20 bg-navy text-white",
    success: "border-status-success/25 bg-emerald-50 text-status-success",
    warning: "border-status-warning/25 bg-amber-50 text-status-warning",
    danger: "border-status-danger/25 bg-red-50 text-status-danger",
  };
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-xs font-medium ${styles[tone]}`}
    >
      {children}
    </span>
  );
}

export function MetricTile({
  label,
  value,
  hint,
  mono = true,
}: {
  label: string;
  value: string | number;
  hint?: string;
  mono?: boolean;
}) {
  return (
    <Panel className="p-4" interactive>
      <p className="text-xs font-medium text-muted">{label}</p>
      <p className={`mt-1 text-xl font-semibold text-ink ${mono ? "font-numeric" : ""}`}>
        <CountUp value={value} />
      </p>
      {hint && <p className="mt-1 text-[11px] text-muted">{hint}</p>}
    </Panel>
  );
}

const rupees = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" });
const wholeRupees = new Intl.NumberFormat("en-IN", {
  style: "currency", currency: "INR", maximumFractionDigits: 0,
});

export function formatCurrency(value: number | null | undefined): string {
  return value == null || !Number.isFinite(value) ? "—" : rupees.format(value);
}

export function formatCompactCurrency(value: number | null | undefined): string {
  return value == null || !Number.isFinite(value) ? "—" : wholeRupees.format(value);
}
