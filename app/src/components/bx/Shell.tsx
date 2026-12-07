import { Link, useRouterState } from "@tanstack/react-router";
import type { ReactNode } from "react";
import { cn } from "@/lib/utils";
import logo from "@/assets/bruxeon-logo.jpg";

const I = {
  encrypt: <path d="M8 11V8a4 4 0 018 0v3" />,
  decrypt: <path d="M8 11V8a4 4 0 017.5-2" />,
};
function Lock({ open }: { open?: boolean }) {
  return <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden><rect x="5" y="11" width="14" height="9" rx="2" />{open ? I.decrypt : I.encrypt}</svg>;
}
const tabs = [
  { to: "/", label: "Encrypt", icon: <Lock /> },
  { to: "/decrypt", label: "Decrypt", icon: <Lock open /> },
  { to: "/text", label: "Text", icon: <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden><path d="M5 6h14M5 12h14M5 18h9" /></svg> },
  { to: "/keys", label: "Keys", icon: <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden><circle cx="8" cy="15" r="4" /><path d="M11 12l9-9m-3 3l3 3" /></svg> },
] as const;

export function Header({ hud = "X25519 + ML-KEM-768 ready", tone = "ready" }: { hud?: string | undefined; tone?: "ready" | "busy" | undefined }) {
  return (
    <header className="flex items-center justify-between px-5 pb-2 pt-[max(1.25rem,env(safe-area-inset-top))]">
      <Link to="/about" className="flex min-w-0 items-center gap-2" aria-label="About BRUXEON">
        <img src={logo} alt="BRUXEON logo" className="h-8 w-8 shrink-0 rounded-lg border border-cyan/30 object-cover shadow-[0_0_18px_-4px_var(--cyan)]" />
        <span className="text-[14px] font-bold tracking-[0.22em]">BRUXEON</span>
      </Link>
      <span className={cn("flex items-center gap-1.5 rounded-full border px-2.5 py-1 font-mono text-[10px]", tone === "busy" ? "border-cyan/40 text-cyan" : "border-lime/30 text-lime")} role="status" aria-live="polite">
        <span className={cn("h-1.5 w-1.5 rounded-full", tone === "busy" ? "animate-pulse bg-cyan" : "bg-lime")} />
        {hud ?? "X25519 + ML-KEM-768 ready"}
      </span>
    </header>
  );
}

export function TabBar() {
  const path = useRouterState({ select: (s) => s.location.pathname });
  return (
    <nav aria-label="Main" className="pointer-events-none fixed inset-x-0 bottom-0 z-30 px-4 pb-[max(1.25rem,env(safe-area-inset-bottom))]">
      <div className="pointer-events-auto mx-auto grid max-w-[361px] grid-cols-4 rounded-full border border-line bg-panel/95 p-1.5 text-[11px] shadow-[0_-10px_40px_-10px_var(--deep)] backdrop-blur-xl">
        {tabs.map((t) => {
          const active = t.to === "/" ? path === "/" : path.startsWith(t.to);
          return (
            <Link key={t.to} to={t.to} aria-current={active ? "page" : undefined}
              className={cn("flex h-12 flex-col items-center justify-center gap-0.5 rounded-full transition-colors", active ? "bg-violet/25 text-cyan" : "text-mist hover:text-foreground")}>
              {t.icon}{t.label}
            </Link>
          );
        })}
      </div>
    </nav>
  );
}

/** Page frame: phone column on small screens, two columns (visual | controls) on large ones. */
export function Screen({ visual, children, hud, tone }: { visual?: ReactNode; children: ReactNode; hud?: string | undefined; tone?: "ready" | "busy" | undefined }) {
  return (
    <div className="relative min-h-dvh overflow-x-hidden">
      <Backdrop />
      <div className="relative mx-auto flex min-h-dvh max-w-[440px] flex-col lg:max-w-6xl">
        <Header hud={hud} tone={tone} />
        <main className={cn("flex-1 px-5 pb-36", visual && "lg:grid lg:grid-cols-[1.1fr_1fr] lg:items-center lg:gap-14 lg:px-10")}>
          {visual && <div className="pt-3 lg:pt-0">{visual}</div>}
          <div className="rise">{children}</div>
        </main>
      </div>
      <TabBar />
    </div>
  );
}

function Backdrop() {
  return (
    <div aria-hidden className="pointer-events-none fixed inset-0 overflow-hidden bg-[radial-gradient(120%_70%_at_50%_0%,var(--ink),var(--deep))]">
      <div className="absolute inset-0 opacity-[0.07] [background-image:linear-gradient(var(--cyan)_1px,transparent_1px),linear-gradient(90deg,var(--cyan)_1px,transparent_1px)] [background-size:44px_44px] [mask-image:radial-gradient(70%_50%_at_50%_30%,black,transparent)]" />
      <div className="absolute -left-32 top-1/3 h-72 w-72 rounded-full bg-violet/10 blur-3xl" />
      <div className="absolute -right-24 top-10 h-60 w-60 rounded-full bg-cyan/5 blur-3xl" />
    </div>
  );
}
