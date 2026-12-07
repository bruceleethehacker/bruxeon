import { createFileRoute } from "@tanstack/react-router";
import { useRef, useState } from "react";
import { Unlock, FileLock2, KeyRound, X, ShieldQuestion } from "lucide-react";
import { Screen } from "@/components/bx/Shell";
import { Lattice } from "@/components/bx/Lattice";
import { DropTarget } from "@/components/bx/FilePicker";
import { PassField, Chip, HoloButton, ErrorLine, Card, Hud } from "@/components/bx/parts";
import { IdentityUnlock } from "@/components/bx/KeyPickers";
import { ResultSheet } from "@/components/bx/ResultSheet";
import { useJob } from "@/lib/useJob";
import { formatBytes, readBytes } from "@/lib/files";
import { parseHeader, MODE_PASSWORD, FLAG_PASSWORD, FLAG_KEYFILE, CIPHER_AES, type Header, type PrivateKey } from "@/lib/bxn/core";

export const Route = createFileRoute("/decrypt")({
  head: () => ({
    meta: [
      { title: "Decrypt a .bxn file — BRUXEON" },
      { name: "description", content: "Open files encrypted with BRUXEON on any device or with the BRUXEON command-line tool." },
      { property: "og:title", content: "Decrypt a .bxn file — BRUXEON" },
      { property: "og:description", content: "Open BRUXEON-encrypted files privately, on your device." },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary_large_image" },
    ],
  }),
  component: DecryptPage,
});

function DecryptPage() {
  const job = useJob();
  const [file, setFile] = useState<File | null>(null);
  const [header, setHeader] = useState<Header | null>(null);
  const [pass, setPass] = useState("");
  const [keyfile, setKeyfile] = useState<File | null>(null);
  const [identity, setIdentity] = useState<PrivateKey | null>(null);
  const [result, setResult] = useState<{ blob: Blob; name: string; kind?: string; count?: number } | null>(null);
  const kfRef = useRef<HTMLInputElement>(null);

  const pick = async (f: File) => {
    job.reset(); setFile(f); setHeader(null);
    try {
      const head = new Uint8Array(await f.slice(0, 1134).arrayBuffer());
      setHeader(parseHeader(head));
    } catch (e) {
      const t = await f.slice(0, 64).text().catch(() => "");
      job.setError(t.includes("BRUXEON") && t.includes("KEY") ? "That's a key file — import it on the Keys tab." : t.includes("BRUXEON MESSAGE") ? "That's an encrypted message — paste it on the Text tab." : (e as Error).message);
    }
  };

  const needPw = header?.mode === MODE_PASSWORD && !!(header.flags & FLAG_PASSWORD);
  const needKf = header?.mode === MODE_PASSWORD && !!(header.flags & FLAG_KEYFILE);
  const needKey = header && header.mode !== MODE_PASSWORD;

  const go = async () => {
    job.reset();
    if (!file || !header) return job.setError("Choose a .bxn file first — tap the sphere.");
    if (needPw && !pass) return job.setError("This file is protected by a password.");
    if (needKf && !keyfile) return job.setError("This file also needs the keyfile it was encrypted with.");
    if (needKey && !identity) return job.setError("Unlock the private key this file was sent to.");
    const creds = needKey ? { identity: identity! } : { ...(needPw ? { password: pass } : {}), ...(needKf && keyfile ? { keyfile: await readBytes(keyfile) } : {}) };
    const r = await job.start<{ blob: Blob; name: string; kind: string; count?: number }>({ op: "decrypt", file, creds });
    if (r) setResult(r);
  };

  const sphere = (
    <DropTarget onPick={(p) => pick(p.items[0]!.file)} allowFolder={false} accept=".bxn,application/octet-stream,*/*" disabled={job.busy} label={file ? `Selected ${file.name}. Tap to change.` : "Tap to choose a .bxn file"}>
      <Lattice busy={job.busy} progress={job.busy || job.progress === 1 ? job.progress : null} state={job.error ? "error" : result ? "done" : file ? "ready" : "idle"}>
        {job.busy ? (
          <><span className="font-mono text-[28px] font-medium holo-text">{Math.round((job.progress ?? 0) * 100)}%</span><span className="mt-1 font-mono text-[10px] text-mist">{job.hud}</span></>
        ) : file ? (
          <>
            <FileLock2 className={header ? "text-cyan" : "text-pink"} size={26} />
            <span className="mt-2 line-clamp-2 max-w-full break-all text-[14px] leading-tight">{file.name}</span>
            <span className="mt-1 font-mono text-[10px] text-mist">{formatBytes(file.size)}</span>
            <span className="mt-1 text-[10px] text-cyan/80">Tap to change</span>
          </>
        ) : (
          <><Unlock className="text-cyan" size={26} strokeWidth={1.8} /><span className="mt-2.5 text-[15px] leading-snug">Tap to choose a<br />.bxn file</span></>
        )}
      </Lattice>
    </DropTarget>
  );

  return (
    <Screen visual={sphere} hud={job.hud} tone={job.busy ? "busy" : "ready"}>
      <div className="mt-7 space-y-5 lg:mt-0">
        {!header ? (
          <Card className="flex items-start gap-3">
            <ShieldQuestion className="mt-0.5 shrink-0 text-violet" size={20} />
            <div>
              <Hud>WAITING FOR A FILE</Hud>
              <p className="mt-1.5 text-[13px] text-mist">Pick a file ending in <span className="font-mono text-foreground">.bxn</span>. BRUXEON reads its header and asks only for what that file needs. Files from the command-line tool work too.</p>
            </div>
          </Card>
        ) : (
          <>
            <div className="flex flex-wrap gap-2" aria-label="What this file needs">
              <Chip active>{header.mode === MODE_PASSWORD ? (needPw && needKf ? "Password + keyfile" : needPw ? "Password" : "Keyfile") : "Private key"}</Chip>
              <Chip>{header.cipher === CIPHER_AES ? "AES-256-GCM" : "ChaCha20"}</Chip>
              {header.kdf && <Chip>Argon2id {Math.round(header.kdf.memoryKib / 1024)} MiB</Chip>}
              {needKey && <Chip>ML-KEM-768</Chip>}
            </div>
            {needPw && <PassField value={pass} onChange={setPass} meter={false} placeholder="Passphrase" onEnter={go} autoFocus />}
            {needKf && (
              <Card className="flex items-center justify-between gap-3">
                <div className="min-w-0"><Hud>KEYFILE</Hud><p className="mt-1 truncate font-mono text-[13px]">{keyfile ? keyfile.name : <span className="text-mist">Required for this file</span>}</p></div>
                {keyfile ? <button onClick={() => setKeyfile(null)} aria-label="Remove keyfile" className="text-mist hover:text-pink"><X size={18} /></button>
                  : <button onClick={() => kfRef.current?.click()} className="flex items-center gap-1.5 rounded-full border border-line px-3 py-2 text-[12px] hover:border-cyan"><KeyRound size={14} />Choose</button>}
                <input ref={kfRef} type="file" hidden onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) setKeyfile(f); }} />
              </Card>
            )}
            {needKey && <IdentityUnlock onReady={setIdentity} />}
          </>
        )}
        <ErrorLine>{job.error}</ErrorLine>
        <HoloButton onClick={job.busy ? job.cancel : go} busy={job.busy} disabled={!job.busy && !header}>
          {job.busy ? "CANCEL" : <><Unlock size={18} strokeWidth={2.2} />DECRYPT</>}
        </HoloButton>
      </div>
      <ResultSheet result={result} title="Decrypted & verified" again="Decrypt another"
        note={result?.kind === "dir" ? `Folder restored as a .zip with ${result.count} files. Every byte was authenticated.` : "Every chunk was authenticated before release — the file is exactly what was encrypted."}
        onClose={() => { setResult(null); setFile(null); setHeader(null); setPass(""); job.reset(); }} />
    </Screen>
  );
}
