import { useCallback, useRef, useState } from "react";
import { run, JobError, type JobInput, type Stage } from "./bxn/client";

export const STAGE_HUD: Record<Stage, string> = {
  kdf: "Argon2id · deriving key",
  kex: "X25519 + ML-KEM-768 · exchanging",
  seal: "Sealing chunks",
  open: "Verifying chunks",
};

export function useJob() {
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState<number | null>(null);
  const [stage, setStage] = useState<Stage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const cancelRef = useRef<(() => void) | null>(null);

  const start = useCallback(async <T,>(job: JobInput): Promise<T | null> => {
    setBusy(true); setError(null); setProgress(0); setStage(null);
    const r = run<T>(job, { onProgress: (d, t) => setProgress(t ? d / t : 1), onStage: setStage });
    cancelRef.current = r.cancel;
    try { const v = await r.promise; setProgress(1); return v; }
    catch (e) {
      const je = e as JobError;
      if (je.code !== "cancel") setError(je.message);
      setProgress(null); return null;
    } finally { setBusy(false); setStage(null); cancelRef.current = null; }
  }, []);
  const cancel = useCallback(() => cancelRef.current?.(), []);
  const reset = useCallback(() => { setError(null); setProgress(null); }, []);
  return { busy, progress, stage, error, setError, start, cancel, reset, hud: stage ? STAGE_HUD[stage] : undefined };
}
