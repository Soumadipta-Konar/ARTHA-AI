import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";

export const prefersReducedMotion = () =>
  typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

export function useInView<T extends HTMLElement>(once = true) {
  const ref = useRef<T | null>(null);
  const [inView, setInView] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof IntersectionObserver === "undefined") { setInView(true); return; }
    const io = new IntersectionObserver(
      ([e]) => { if (e.isIntersecting) { setInView(true); if (once) io.disconnect(); } else if (!once) setInView(false); },
      { threshold: 0.12 }
    );
    io.observe(el);
    return () => io.disconnect();
  }, [once]);
  return { ref, inView };
}

/** Fades/slides children in when scrolled into view. */
export function Reveal({ children, delay = 0, className = "" }: { children: ReactNode; delay?: number; className?: string }) {
  const { ref, inView } = useInView<HTMLDivElement>();
  return (
    <div ref={ref} className={`reveal ${inView ? "is-in" : ""} ${className}`} style={{ "--d": `${delay}ms` } as CSSProperties}>
      {children}
    </div>
  );
}

/** Counts a number up with ease-out when visible. Non-numeric values render as-is. */
export function CountUp({ value, duration = 1200 }: { value: number | string; duration?: number }) {
  const { ref, inView } = useInView<HTMLSpanElement>();
  const target = typeof value === "number" ? value : NaN;
  const instant = typeof IntersectionObserver === "undefined" || prefersReducedMotion();
  const [shown, setShown] = useState(0);
  useEffect(() => {
    if (instant || !inView || Number.isNaN(target)) return;
    let raf = 0;
    const t0 = performance.now();
    const step = (t: number) => {
      const p = Math.min(1, (t - t0) / duration);
      setShown(target * (1 - Math.pow(1 - p, 4)));
      if (p < 1) raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [inView, target, duration, instant]);
  if (Number.isNaN(target)) return <span ref={ref}>{value}</span>;
  const v = instant ? target : shown;
  return <span ref={ref}>{Number.isInteger(target) ? Math.round(v) : v.toFixed(1)}</span>;
}

export function LiveBar({ label, value, unit = "%", tone = "#2563eb" }: { label: string; value: number; unit?: string; tone?: string }) {
  return (
    <div className="space-y-1">
      <div className="flex items-center justify-between text-[11px]">
        <span className="text-muted">{label}</span>
        <span className="font-numeric font-medium text-ink">{value.toFixed(1)}{unit}</span>
      </div>
      <div className="live-bar"><span style={{ width: `${Math.min(100, value)}%`, backgroundColor: tone }} /></div>
    </div>
  );
}

export function TypingDots() {
  return (
    <span className="inline-flex items-center gap-1 rounded-md border border-subtle bg-surface px-3 py-2" aria-label="Agent is typing">
      <i className="typing-dot" /><i className="typing-dot" /><i className="typing-dot" />
    </span>
  );
}
