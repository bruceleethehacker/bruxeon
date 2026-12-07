import { useEffect, useState } from "react";
import { FileUp, KeyRound, LockKeyhole, Unlock } from "lucide-react";
import { Lattice } from "./Lattice";
import { HoloButton } from "./parts";

const STEPS = [
  { icon: FileUp, h: "Choose what to protect.", p: "On Encrypt, tap the shield to pick a file or folder. On a computer, you can also drop files onto it." },
  { icon: LockKeyhole, h: "Lock it your way.", p: "Enter a strong passphrase or choose a recipient's public key. Tap ENCRYPT, then save or share your .bxn file." },
  { icon: Unlock, h: "Open it again.", p: "On Decrypt, choose a .bxn file and provide its passphrase, keyfile or private key. Use Text for secret messages." },
  { icon: KeyRound, h: "Keep your keys safe.", p: "Create and back up your identity in Keys. Share your public key only — never your private key or passphrase." },
];
const KEY = "bruxeon.tour.v1";
let dismissedThisSession = false;

export function Tour() {
  const [step, setStep] = useState<number | null>(null);
  useEffect(() => {
    if (dismissedThisSession) return;
    try { if (!localStorage.getItem(KEY)) setStep(0); } catch { if (!dismissedThisSession) setStep(0); }
  }, []);
  if (step == null) return null;
  const done = () => {
    dismissedThisSession = true;
    try { localStorage.setItem(KEY, "1"); } catch { /* keep it dismissed for this session */ }
    setStep(null);
  };
  const current = STEPS[step]!;
  const Icon = current.icon;
  return (
    <div className="fixed inset-0 z-[60] flex flex-col items-center justify-center overflow-y-auto bg-deep/95 px-8 py-10 backdrop-blur-md" role="dialog" aria-modal aria-label="How to use BRUXEON">
      <div className="w-44 shrink-0"><Lattice busy={step === 1} labels={false}><Icon className="text-cyan" size={30} strokeWidth={1.6} /></Lattice></div>
      <div key={step} className="rise mt-6 max-w-sm text-center">
        <p className="font-mono text-[10px] tracking-[0.3em] text-mist">{String(step + 1).padStart(2, "0")} / 04</p>
        <h2 className="mt-2 text-[26px] font-bold leading-tight holo-text">{current.h}</h2>
        <p className="mt-3 text-[14px] leading-relaxed text-mist">{current.p}</p>
      </div>
      <div className="mt-6 flex gap-2" aria-label={`Tour step ${step + 1} of ${STEPS.length}`}>
        {STEPS.map((_, i) => <span key={i} className={`h-1.5 rounded-full transition-all ${i === step ? "w-6 bg-cyan" : "w-1.5 bg-line"}`} />)}
      </div>
      <div className="mt-7 w-full max-w-sm space-y-3">
        <HoloButton onClick={() => (step < STEPS.length - 1 ? setStep(step + 1) : done())}>{step < STEPS.length - 1 ? "NEXT" : "START ENCRYPTING"}</HoloButton>
        {step < STEPS.length - 1 && <button onClick={done} className="w-full py-2 text-[13px] text-mist hover:text-foreground">Skip tour</button>}
      </div>
    </div>
  );
}
