// Main-thread wrapper: runs every crypto job in a Web Worker so the UI never freezes.
import type { Job } from "./worker";

type Dist<T> = T extends unknown ? Omit<T, "id"> : never;
export type JobInput = Dist<Exclude<Job, { op: "cancel" }>>;
export type Stage = "kdf" | "kex" | "seal" | "open";
export interface Handlers { onProgress?: (done: number, total: number) => void; onStage?: (s: Stage) => void }
export class JobError extends Error { constructor(message: string, public code: string) { super(message); } }

let worker: Worker | null = null;
let seq = 0;
const pending = new Map<number, { resolve: (v: any) => void; reject: (e: Error) => void; h: Handlers }>();

function getWorker() {
  if (!worker) {
    worker = new Worker(new URL("./worker.ts", import.meta.url), { type: "module" });
    worker.onmessage = (e) => {
      const m = e.data; const p = pending.get(m.id); if (!p) return;
      if (m.type === "progress") p.h.onProgress?.(m.done, m.total);
      else if (m.type === "stage") p.h.onStage?.(m.stage);
      else if (m.type === "done") { pending.delete(m.id); p.resolve(m.result); }
      else if (m.type === "error") { pending.delete(m.id); p.reject(new JobError(m.message, m.code)); }
    };
    worker.onerror = (e) => { for (const [id, p] of pending) { p.reject(new JobError(e.message || "Crypto engine crashed.", "crash")); pending.delete(id); } worker = null; };
  }
  return worker;
}

export function run<T = any>(job: JobInput, h: Handlers = {}): { promise: Promise<T>; cancel: () => void } {
  const id = ++seq; const w = getWorker();
  const promise = new Promise<T>((resolve, reject) => { pending.set(id, { resolve, reject, h }); });
  w.postMessage({ ...job, id });
  return { promise, cancel: () => { w.postMessage({ op: "cancel", id }); } };
}
