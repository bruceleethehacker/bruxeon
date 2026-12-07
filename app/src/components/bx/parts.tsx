import { useId, useState, type ReactNode, type ButtonHTMLAttributes } from "react";
import { Eye, EyeOff, Dices, Loader2, X } from "lucide-react";
import { cn } from "@/lib/utils";
import { strength } from "@/lib/words";

export function Segmented<T extends string>({ value, onChange, options, label }: { value: T; onChange: (v: T) => void; options: { value: T; label: string }[]; label: string }) {
  return (
    <div role="radiogroup" aria-label={label} className="grid grid-cols-2 rounded-full border border-line bg-panel/60 p-1">
      {options.map((o) => (
        <button key={o.value} type="button" role="radio" aria-checked={value === o.value} onClick={() => onChange(o.value)}
          className={cn("h-11 rounded-full text-[13px] font-medium transition-all", value === o.value ? "bg-violet text-primary-foreground glow-violet" : "text-mist hover:text-foreground")}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function Card({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cn("rounded-[20px] border border-line bg-panel/70 p-4 backdrop-blur-sm", className)}>{children}</div>;
}

export function Hud({ children, className }: { children: ReactNode; className?: string }) {
  return <span className={cn("font-mono text-[10px] uppercase tracking-[0.25em] text-mist", className)}>{children}</span>;
}

export function PassField({ label = "PASSPHRASE", value, onChange, placeholder = "orbit-velvet-cedar-nine", meter = true, onGenerate, autoFocus, onEnter }: {
  label?: string; value: string; onChange: (v: string) => void; placeholder?: string; meter?: boolean; onGenerate?: () => void; autoFocus?: boolean; onEnter?: () => void;
}) {
  const [show, setShow] = useState(false);
  const id = useId();
  const s = strength(value);
  const barColor = s.score >= 3 ? "bg-lime" : s.score === 2 ? "bg-cyan" : "bg-pink";
  const textColor = s.score >= 3 ? "text-lime" : s.score === 2 ? "text-cyan" : "text-pink";
  return (
    <Card>
      <label htmlFor={id}><Hud>{label}</Hud></label>
      <div className="mt-2 flex items-center gap-2">
        <input id={id} type={show ? "text" : "password"} value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder}
          autoComplete="off" autoCapitalize="off" autoCorrect="off" spellCheck={false} autoFocus={autoFocus}
          onKeyDown={(e) => { if (e.key === "Enter") onEnter?.(); }}
          className="min-w-0 flex-1 bg-transparent font-mono text-[15px] tracking-wide text-foreground outline-none placeholder:text-mist/40" />
        {onGenerate && <button type="button" onClick={() => { onGenerate(); setShow(true); }} aria-label="Generate a passphrase" className="p-1 text-mist hover:text-cyan"><Dices size={18} /></button>}
        <button type="button" onClick={() => setShow((x) => !x)} aria-label={show ? "Hide passphrase" : "Show passphrase"} className="p-1 text-mist hover:text-cyan">
          {show ? <EyeOff size={18} /> : <Eye size={18} />}
        </button>
      </div>
      {meter && (
        <>
          <div className="mt-3.5 grid grid-cols-4 gap-1" aria-hidden>
            {[1, 2, 3, 4].map((i) => <span key={i} className={cn("h-1 rounded-full transition-colors", i <= s.score ? barColor : "bg-line")} />)}
          </div>
          <p className={cn("mt-2.5 h-4 font-mono text-[11px]", textColor)} aria-live="polite">{s.label ? `${s.label} · ${s.detail}` : <span className="text-mist/60">Use 4+ random words</span>}</p>
        </>
      )}
    </Card>
  );
}

export function Chip({ active, children, onClick, className, ...rest }: { active?: boolean } & ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button type="button" onClick={onClick} aria-pressed={active}
      className={cn("inline-flex h-11 items-center gap-1.5 rounded-full border px-4 font-mono text-[12px] transition-all", active ? "border-violet bg-violet/20 text-foreground shadow-[0_0_18px_-6px_var(--violet)]" : "border-line bg-ink/40 text-mist hover:text-foreground", className)} {...rest}>
      {children}
    </button>
  );
}

export function HoloButton({ children, busy, className, ...rest }: { busy?: boolean } & ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button type="button" className={cn("relative flex h-[52px] w-full items-center justify-center gap-2.5 overflow-hidden rounded-full font-bold tracking-[0.3em] text-on-holo transition-transform active:scale-[0.98] disabled:opacity-45 disabled:saturate-50",
      busy ? "holo-animated" : "holo", "shadow-[0_10px_40px_-10px_var(--violet)]", className)} {...rest}>
      <span className="pointer-events-none absolute inset-0 bg-[linear-gradient(180deg,color-mix(in_oklab,var(--foreground)_22%,transparent),transparent_55%)]" />
      {busy && <Loader2 className="animate-spin" size={18} />}
      <span className="relative flex items-center gap-2.5 text-[15px]">{children}</span>
    </button>
  );
}

export function GhostButton({ children, className, ...rest }: ButtonHTMLAttributes<HTMLButtonElement>) {
  return <button type="button" className={cn("inline-flex h-11 items-center justify-center gap-2 rounded-full border border-line bg-panel/60 px-4 text-[13px] text-foreground transition-colors hover:border-cyan/50 disabled:opacity-40", className)} {...rest}>{children}</button>;
}

export function Sheet({ open, onClose, children, title }: { open: boolean; onClose: () => void; children: ReactNode; title: string }) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-deep/70 backdrop-blur-sm sm:items-center" role="dialog" aria-modal aria-label={title} onClick={onClose}>
      <div className="rise relative w-full max-w-[440px] rounded-t-[28px] border border-line bg-panel p-5 pb-[max(1.5rem,env(safe-area-inset-bottom))] sm:rounded-[28px]" onClick={(e) => e.stopPropagation()}>
        <div className="absolute inset-x-10 top-0 h-px holo opacity-70" />
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-[17px] font-bold">{title}</h2>
          <button onClick={onClose} aria-label="Close" className="rounded-full p-1.5 text-mist hover:text-foreground"><X size={18} /></button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function ErrorLine({ children }: { children?: ReactNode }) {
  if (!children) return null;
  return <p role="alert" className="rise mt-3 rounded-2xl border border-pink/40 bg-pink/10 px-4 py-3 text-[13px] text-pink">{children}</p>;
}
