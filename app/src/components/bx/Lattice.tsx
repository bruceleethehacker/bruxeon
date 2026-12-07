import { useEffect, useRef, type ReactNode } from "react";

/**
 * Animated encryption vault: a shield inside rotating cryptographic circuits.
 * The quiet, dark centre keeps the file name and drop instructions readable.
 */
export function Lattice({ busy, progress, state = "idle", children, labels = true }: {
  busy?: boolean; progress?: number | null; state?: "idle" | "ready" | "done" | "error"; children?: ReactNode; labels?: boolean;
}) {
  const ref = useRef<HTMLCanvasElement>(null);
  const live = useRef({ busy, progress, state });
  live.current = { busy, progress, state };

  useEffect(() => {
    const canvas = ref.current!;
    const ctx = canvas.getContext("2d")!;
    const css = getComputedStyle(document.documentElement);
    const col = (name: string) => css.getPropertyValue(name).trim() || "#00E5FF";
    const C = { cyan: col("--cyan"), violet: col("--violet"), pink: col("--pink"), lime: col("--lime"), mist: col("--mist"), deep: col("--deep"), panel: col("--panel") };
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)");
    let w = 0, h = 0, dpr = 1, raf = 0, rot = 0, speed = 0.12, last = performance.now(), flash = 0;
    let prevState = live.current.state;

    const resize = () => {
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      const rect = canvas.getBoundingClientRect();
      w = rect.width; h = rect.height;
      canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr);
    };
    const ro = new ResizeObserver(() => { resize(); if (reduce.matches) draw(); });
    ro.observe(canvas); resize();

    function dot(x: number, y: number, r: number, color: string, alpha = 1, glow = 0) {
      ctx!.save(); ctx!.globalAlpha = alpha; ctx!.fillStyle = color;
      if (glow) { ctx!.shadowColor = color; ctx!.shadowBlur = glow; }
      ctx!.beginPath(); ctx!.arc(x, y, r, 0, Math.PI * 2); ctx!.fill(); ctx!.restore();
    }

    function arc(cx: number, cy: number, r: number, from: number, to: number, color: string, alpha: number, width = 1) {
      ctx!.save(); ctx!.globalAlpha = alpha; ctx!.strokeStyle = color; ctx!.lineWidth = width; ctx!.lineCap = "round";
      ctx!.beginPath(); ctx!.arc(cx, cy, r, from, to); ctx!.stroke(); ctx!.restore();
    }

    function shieldPath(cx: number, cy: number, r: number) {
      ctx!.beginPath();
      ctx!.moveTo(cx, cy - r * 0.92);
      ctx!.lineTo(cx + r * 0.76, cy - r * 0.62);
      ctx!.lineTo(cx + r * 0.67, cy + r * 0.18);
      ctx!.quadraticCurveTo(cx + r * 0.48, cy + r * 0.7, cx, cy + r);
      ctx!.quadraticCurveTo(cx - r * 0.48, cy + r * 0.7, cx - r * 0.67, cy + r * 0.18);
      ctx!.lineTo(cx - r * 0.76, cy - r * 0.62);
      ctx!.closePath();
    }

    function draw() {
      const { busy: b, progress: p, state: s } = live.current;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, w, h);
      const cx = w / 2, cy = h / 2, R = Math.min(w, h) / 2 - 9;
      const active = s === "error" ? C.pink : s === "done" ? C.lime : C.cyan;
      if (s !== prevState) { if (s === "done") flash = 1; prevState = s; }

      const glow = ctx.createRadialGradient(cx, cy, R * 0.08, cx, cy, R * 1.08);
      glow.addColorStop(0, `color-mix(in oklab, ${C.violet} ${b ? 28 : 17}%, transparent)`);
      glow.addColorStop(0.58, `color-mix(in oklab, ${C.cyan} 7%, transparent)`);
      glow.addColorStop(1, "transparent");
      ctx.fillStyle = glow; ctx.fillRect(0, 0, w, h);

      // Broken circles and hexagonal nodes suggest key exchanges, not a globe.
      for (let k = 0; k < 6; k++) {
        const a = rot * 0.45 + k * Math.PI / 3;
        arc(cx, cy, R * 0.96, a, a + Math.PI * 0.36, k % 2 ? C.violet : C.cyan, 0.48, 1.1);
        dot(cx + Math.cos(a) * R * 0.96, cy + Math.sin(a) * R * 0.96, 2.2, k % 3 === 0 ? C.lime : C.cyan, 0.9, 7);
      }
      arc(cx, cy, R * 0.82, -rot * 0.7, -rot * 0.7 + Math.PI * 0.75, C.pink, 0.42, 1);
      arc(cx, cy, R * 0.82, -rot * 0.7 + Math.PI, -rot * 0.7 + Math.PI * 1.55, C.cyan, 0.55, 1);

      // Circuit traces live outside the text area.
      ctx.save(); ctx.strokeStyle = C.cyan; ctx.lineWidth = 0.9; ctx.globalAlpha = 0.36;
      for (let k = 0; k < 8; k++) {
        const a = k * Math.PI / 4 + rot * 0.08;
        const inner = R * 0.66, outer = R * (k % 2 ? 0.88 : 0.78);
        const x1 = cx + Math.cos(a) * inner, y1 = cy + Math.sin(a) * inner;
        const x2 = cx + Math.cos(a) * outer, y2 = cy + Math.sin(a) * outer;
        ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke();
        dot(x2, y2, 1.7, k % 3 === 0 ? C.pink : C.cyan, 0.8, 4);
      }
      ctx.restore();

      // A solid shield gives the instructions a calm, high-contrast backdrop.
      shieldPath(cx, cy, R * 0.59);
      const fill = ctx.createLinearGradient(cx, cy - R * 0.55, cx, cy + R * 0.6);
      fill.addColorStop(0, `color-mix(in oklab, ${C.panel} 94%, transparent)`);
      fill.addColorStop(1, `color-mix(in oklab, ${C.deep} 97%, transparent)`);
      ctx.fillStyle = fill; ctx.fill();
      ctx.save(); ctx.strokeStyle = active; ctx.globalAlpha = s === "idle" ? 0.62 : 0.9; ctx.lineWidth = 1.4;
      ctx.shadowColor = active; ctx.shadowBlur = b ? 18 : 10; ctx.stroke(); ctx.restore();

      // Small travelling packets reinforce encryption without covering the label.
      for (let k = 0; k < 3; k++) {
        const a = -rot * (0.8 + k * 0.1) + k * Math.PI * 0.66;
        dot(cx + Math.cos(a) * R * 0.82, cy + Math.sin(a) * R * 0.82, 2.5, [C.cyan, C.violet, C.lime][k]!, 1, 9);
      }

      if (p != null) {
        ctx.save(); ctx.lineWidth = 3; ctx.lineCap = "round";
        const grad = ctx.createConicGradient(-Math.PI / 2, cx, cy);
        grad.addColorStop(0, C.violet); grad.addColorStop(0.4, C.cyan); grad.addColorStop(0.75, C.pink); grad.addColorStop(1, C.lime);
        ctx.strokeStyle = grad; ctx.shadowColor = C.cyan; ctx.shadowBlur = 14;
        ctx.beginPath(); ctx.arc(cx, cy, R + 4, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * Math.max(0.01, p)); ctx.stroke(); ctx.restore();
      }
      if (flash > 0) arc(cx, cy, R * (1 + (1 - flash) * 0.18), 0, Math.PI * 2, C.lime, flash, 2);
      if (s === "error") arc(cx, cy, R + 4, 0, Math.PI * 2, C.pink, 0.9, 2);
    }

    const loop = (now: number) => {
      const dt = Math.min(0.05, (now - last) / 1000); last = now;
      const target = live.current.busy ? 1.5 : 0.22;
      speed += (target - speed) * Math.min(1, dt * 3);
      rot += dt * speed; flash = Math.max(0, flash - dt * 1.2);
      draw(); raf = requestAnimationFrame(loop);
    };
    const start = () => {
      cancelAnimationFrame(raf);
      if (reduce.matches || document.hidden) { draw(); return; }
      last = performance.now(); raf = requestAnimationFrame(loop);
    };
    start();
    document.addEventListener("visibilitychange", start); reduce.addEventListener("change", start);
    const iv = reduce.matches ? window.setInterval(draw, 250) : 0;
    return () => {
      cancelAnimationFrame(raf); ro.disconnect(); clearInterval(iv);
      document.removeEventListener("visibilitychange", start); reduce.removeEventListener("change", start);
    };
  }, []);

  return (
    <div className="relative mx-auto aspect-square w-full max-w-[260px] lg:max-w-[420px]">
      <canvas ref={ref} className="absolute inset-0 h-full w-full" aria-hidden />
      {labels && <>
        <span className="pointer-events-none absolute left-[-3%] top-[5%] font-mono text-[9px] tracking-wider text-mist">AES·256</span>
        <span className="pointer-events-none absolute bottom-[3%] right-[-3%] font-mono text-[9px] tracking-wider text-mist">Q-SAFE</span>
      </>}
      <div className="absolute inset-[25%] flex flex-col items-center justify-center text-center">{children}</div>
    </div>
  );
}
