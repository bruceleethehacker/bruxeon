/// <reference lib="webworker" />
import * as B from "./core";
import { planTar, parseTar, type TarInput } from "./tar";
import { zipSync } from "fflate";

export type Job =
  | { op: "encrypt"; id: number; items: TarInput[]; kind: "file" | "dir"; name: string; creds: B.Creds; cipher: number; kdf?: B.Kdf }
  | { op: "decrypt"; id: number; file: Blob; creds: B.Creds }
  | { op: "encryptText"; id: number; text: string; creds: B.Creds; cipher: number }
  | { op: "decryptText"; id: number; text: string; creds: B.Creds }
  | { op: "genKey"; id: number; passphrase: string }
  | { op: "loadKey"; id: number; armored: string; passphrase: string }
  | { op: "cancel"; id: number };

const cancelled = new Set<number>();
const post = (m: unknown) => (self as unknown as Worker).postMessage(m);

function blobSource(parts: (Uint8Array | Blob)[], size: number): B.Source {
  const offs: number[] = []; let o = 0;
  for (const p of parts) { offs.push(o); o += p instanceof Blob ? p.size : p.length; }
  return {
    size,
    async read(offset, len) {
      const end = Math.min(offset + len, size);
      const out = new Uint8Array(Math.max(0, end - offset)); let w = 0;
      for (let i = 0; i < parts.length && w < out.length; i++) {
        const p = parts[i]!, s = offs[i]!, plen = p instanceof Blob ? p.size : p.length;
        if (s + plen <= offset + w || s >= end) continue;
        const from = offset + w - s, to = Math.min(plen, end - s);
        const piece = p instanceof Blob ? new Uint8Array(await p.slice(from, to).arrayBuffer()) : p.subarray(from, to);
        out.set(piece, w); w += piece.length;
      }
      return out;
    },
  };
}

self.onmessage = async (e: MessageEvent<Job>) => {
  const j = e.data;
  if (j.op === "cancel") { cancelled.add(j.id); return; }
  const isCancelled = () => cancelled.has(j.id);
  let last = 0;
  const progress = (done: number, total: number) => {
    const now = Date.now(); if (now - last < 60 && done < total) return; last = now;
    post({ id: j.id, type: "progress", done, total });
  };
  try {
    if (j.op === "encrypt") {
      post({ id: j.id, type: "stage", stage: j.creds.recipient ? "kex" : "kdf" });
      const { header, key } = await B.newHeaderAndKey(j.cipher, B.DEFAULT_CHUNK_LOG2, j.creds, j.kdf);
      let src: B.Source, size: number;
      if (j.kind === "dir") { const t = planTar(j.items); src = blobSource(t.parts, t.size); size = t.size; }
      else { const f = j.items[0]!.file; src = blobSource([f], f.size); size = f.size; }
      post({ id: j.id, type: "stage", stage: "seal" });
      const out: Uint8Array[] = [];
      await B.encryptStream(src, { v: 1, name: j.name, kind: j.kind, size }, header, key, (b) => { out.push(b); }, progress, isCancelled);
      post({ id: j.id, type: "done", result: { blob: new Blob(out as BlobPart[], { type: "application/octet-stream" }), name: `${j.name}.bxn` } });
    } else if (j.op === "decrypt") {
      post({ id: j.id, type: "stage", stage: j.creds.identity ? "kex" : "kdf" });
      const out: Uint8Array[] = []; let meta: B.Meta | undefined;
      await B.decryptStream(blobSource([j.file], j.file.size), j.creds, (b) => { out.push(b); }, progress, isCancelled, (m) => { meta = m; post({ id: j.id, type: "stage", stage: "open" }); });
      const m = meta!;
      const safe = (m.name ?? "decrypted").replace(/[\\/]/g, "_") || "decrypted";
      if (m.kind === "text") {
        post({ id: j.id, type: "done", result: { blob: new Blob(out as BlobPart[], { type: "text/plain" }), name: `${safe}.txt`, kind: "text", meta: m } });
      } else if (m.kind === "dir") {
        const entries = parseTar(B.concat(...out));
        const zip: Record<string, Uint8Array> = {};
        for (const en of entries) zip[`${safe}/${en.path}`] = en.data;
        const z = zipSync(zip, { level: 0 });
        post({ id: j.id, type: "done", result: { blob: new Blob([z as BlobPart], { type: "application/zip" }), name: `${safe}.zip`, kind: "dir", count: entries.length, meta: m } });
      } else if (m.kind === "file") {
        post({ id: j.id, type: "done", result: { blob: new Blob(out as BlobPart[]), name: safe, kind: "file", meta: m } });
      } else throw new B.BxnError("Corrupt file (unknown content kind).");
    } else if (j.op === "encryptText") {
      post({ id: j.id, type: "stage", stage: j.creds.recipient ? "kex" : "kdf" });
      post({ id: j.id, type: "done", result: await B.encryptText(j.text, j.creds, j.cipher) });
    } else if (j.op === "decryptText") {
      post({ id: j.id, type: "stage", stage: j.creds.identity ? "kex" : "kdf" });
      post({ id: j.id, type: "done", result: await B.decryptText(j.text, j.creds) });
    } else if (j.op === "genKey") {
      const priv = B.generateKeypair(); const pub = B.publicOf(priv);
      post({ id: j.id, type: "done", result: { priv, pub, privArmor: await B.exportPrivate(priv, j.passphrase), pubArmor: B.exportPublic(pub), fingerprint: B.fingerprint(pub) } });
    } else if (j.op === "loadKey") {
      const priv = await B.importPrivate(j.armored, j.passphrase); const pub = B.publicOf(priv);
      post({ id: j.id, type: "done", result: { priv, pub, privArmor: j.armored, pubArmor: B.exportPublic(pub), fingerprint: B.fingerprint(pub) } });
    }
  } catch (err) {
    const be = err instanceof B.BxnError ? err : null;
    const msg = (err as Error)?.message ?? String(err);
    post({ id: j.id, type: "error", code: be?.code ?? (/memory|allocation/i.test(msg) ? "memory" : "format"), message: /memory|allocation/i.test(msg) ? "This device ran out of memory for the key derivation. Close other apps and try again." : msg });
  } finally { cancelled.delete(j.id); }
};
