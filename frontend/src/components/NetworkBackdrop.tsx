import { useEffect, useRef } from "react";
import { prefersReducedMotion } from "../animations/motion";

type P = { x: number; y: number; vx: number; vy: number; r: number; hub: boolean; ph: number };
type Pulse = { a: number; b: number; t: number; sp: number };

/** Dense drifting network (the "glowing graph" from the reference) in brand blue. Mouse attracts nodes. */
export function NetworkBackdrop({ density = 0.00011, className = "" }: { density?: number; className?: string }) {
  const ref = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = ref.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const reduced = prefersReducedMotion();
    let w = 0, h = 0, raf = 0, visible = true, last = 0;
    let pts: P[] = [];
    const pulses: Pulse[] = [];
    const mouse = { x: -9999, y: -9999 };
    const LINK = 120;

    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const rect = canvas.getBoundingClientRect();
      w = rect.width; h = rect.height;
      canvas.width = w * dpr; canvas.height = h * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      const n = Math.max(24, Math.min(160, Math.floor(w * h * density)));
      pts = Array.from({ length: n }, (_, i) => ({
        x: Math.random() * w, y: Math.random() * h,
        vx: (Math.random() - 0.5) * 0.35, vy: (Math.random() - 0.5) * 0.35,
        r: i % 9 === 0 ? 3.2 : 1.4 + Math.random() * 1.2, hub: i % 9 === 0, ph: Math.random() * 6.28,
      }));
    };

    const draw = (t: number) => {
      raf = requestAnimationFrame(draw);
      if (!visible || t - last < 28) return; // ~35fps cap
      last = t;
      ctx.clearRect(0, 0, w, h);

      for (const p of pts) {
        const dx = mouse.x - p.x, dy = mouse.y - p.y, d2 = dx * dx + dy * dy;
        if (d2 < 22000) { p.vx += dx * 0.000025; p.vy += dy * 0.000025; }
        p.x += p.vx; p.y += p.vy;
        p.vx *= 0.995; p.vy *= 0.995;
        if (p.x < 0 || p.x > w) p.vx *= -1;
        if (p.y < 0 || p.y > h) p.vy *= -1;
      }

      ctx.lineWidth = 1;
      for (let i = 0; i < pts.length; i++) {
        for (let j = i + 1; j < pts.length; j++) {
          const a = pts[i], b = pts[j];
          const dx = a.x - b.x, dy = a.y - b.y, d = Math.hypot(dx, dy);
          const reach = a.hub || b.hub ? LINK * 1.5 : LINK;
          if (d < reach) {
            ctx.strokeStyle = `rgba(37,99,235,${(1 - d / reach) * (a.hub || b.hub ? 0.3 : 0.16)})`;
            ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke();
            if (pulses.length < 26 && Math.random() < 0.0012) pulses.push({ a: i, b: j, t: 0, sp: 0.012 + Math.random() * 0.02 });
          }
        }
      }

      // data packets travelling along links
      for (let k = pulses.length - 1; k >= 0; k--) {
        const s = pulses[k]; s.t += s.sp;
        const a = pts[s.a], b = pts[s.b];
        if (s.t >= 1 || !a || !b) { pulses.splice(k, 1); continue; }
        const x = a.x + (b.x - a.x) * s.t, y = a.y + (b.y - a.y) * s.t;
        const g = ctx.createRadialGradient(x, y, 0, x, y, 9);
        g.addColorStop(0, "rgba(37,99,235,0.95)"); g.addColorStop(1, "rgba(37,99,235,0)");
        ctx.fillStyle = g; ctx.beginPath(); ctx.arc(x, y, 9, 0, 6.28); ctx.fill();
      }

      // nodes with breathing halo
      for (const p of pts) {
        const pulse = 0.5 + 0.5 * Math.sin(t / 700 + p.ph);
        if (p.hub) {
          ctx.strokeStyle = `rgba(37,99,235,${0.35 * (1 - pulse)})`;
          ctx.beginPath(); ctx.arc(p.x, p.y, p.r + 4 + pulse * 10, 0, 6.28); ctx.stroke();
        }
        ctx.fillStyle = p.hub ? "#2563EB" : `rgba(15,23,42,${0.25 + pulse * 0.25})`;
        ctx.beginPath(); ctx.arc(p.x, p.y, p.r, 0, 6.28); ctx.fill();
      }
    };

    const onMove = (e: PointerEvent) => {
      const r = canvas.getBoundingClientRect();
      mouse.x = e.clientX - r.left; mouse.y = e.clientY - r.top;
    };
    const io = new IntersectionObserver(([e]) => { visible = e.isIntersecting; });
    io.observe(canvas);
    const ro = new ResizeObserver(resize);
    ro.observe(canvas);
    resize();
    window.addEventListener("pointermove", onMove, { passive: true });
    if (reduced) { visible = true; last = -1e9; draw(0); cancelAnimationFrame(raf); }
    else raf = requestAnimationFrame(draw);

    return () => { cancelAnimationFrame(raf); io.disconnect(); ro.disconnect(); window.removeEventListener("pointermove", onMove); };
  }, [density]);

  return <canvas ref={ref} aria-hidden className={`pointer-events-none absolute inset-0 h-full w-full ${className}`} />;
}
