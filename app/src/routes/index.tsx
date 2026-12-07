import { createFileRoute } from "@tanstack/react-router";
import { useRef, useState } from "react";
import { Lock, Upload, FileIcon, FolderClosed, X, KeyRound } from "lucide-react";
import { toast } from "sonner";
import { Screen } from "@/components/bx/Shell";
import { Lattice } from "@/components/bx/Lattice";
import { DropTarget } from "@/components/bx/FilePicker";
import { Segmented, PassField, Chip, HoloButton, ErrorLine } from "@/components/bx/parts";
import { RecipientPicker } from "@/components/bx/KeyPickers";
import { ResultSheet } from "@/components/bx/ResultSheet";
import { useJob } from "@/lib/useJob";
import { useKeys } from "@/lib/keystore";
import { formatBytes, readBytes, type Picked } from "@/lib/files";
import { generatePassphrase, strength } from "@/lib/words";
import { CIPHER_AES, CIPHER_CHACHA, importPublic } from "@/lib/bxn/core";

export const Route = createFileRoute("/")({
  head: () => ({
    meta: [
      { title: "BRUXEON — Encrypt anything. Trust nothing." },
      { name: "description", content: "Post-quantum file encryption on your device. X25519 + ML-KEM-768, Argon2id, AES-256-GCM. Nothing leaves your phone." },
      { property: "og:title", content: "BRUXEON — Encrypt anything. Trust nothing." },
      { property: "og:description", content: "Post-quantum file encryption that runs entirely on your device." },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary_large_image" },
    ],
  }),
  component: EncryptPage,
});

function EncryptPage() {
  const keys = useKeys();
  const job = useJob();
  const [picked, setPicked] = useState<Picked | null>(null);
  const [mode, setMode] = useState<"password" | "pubkey">("password");
  const [pass, setPass] = useState("");
  const [keyfile, setKeyfile] = useState<File | null>(null);
  const [recipient, setRecipient] = useState<string | null>(null);
  const [cipher, setCipher] = useState(CIPHER_AES);
  const [result, setResult] = useState<{ blob: Blob; name: string } | null>(null);
  const kfRef = useRef<HTMLInputElement>(null);

  const go = async () => {
    job.reset();
    if (!picked) return job.setError("Choose a file or folder first — tap the sphere.");
    let creds: { password?: string; keyfile?: Uint8Array; recipient?: ReturnType<typeof importPublic> };
    if (mode === "password") {
      if (!pass && !keyfile) return job.setError("Enter a passphrase (or add a keyfile).");
      if (pass && strength(pass).score <= 1) toast.warning("That passphrase is weak. Anyone who guesses it can open the file.");
      creds = { ...(pass ? { password: pass } : {}), ...(keyfile ? { keyfile: await readBytes(keyfile) } : {}) };
    } else {
      if (!recipient) return job.setError("Choose who this is for, or import their public key.");
      const armor = recipient.startsWith("me:") ? keys.identities.find((i) => "me:" + i.id === recipient)?.pubArmor : keys.contacts.find((c) => c.id === recipient)?.pubArmor;
      if (!armor) return job.setError("That key is no longer saved.");
      creds = { recipient: importPublic(armor) };
    }
    const r = await job.start<{ blob: Blob; name: string }>({ op: "encrypt", items: picked.items, kind: picked.kind, name: picked.name, creds, cipher });
    if (r) setResult(r);
  };

  const sphere = (
    <DropTarget onPick={(p) => { setPicked(p); job.reset(); }} disabled={job.busy} label={picked ? `Selected ${picked.name}. Tap to change.` : "Tap to choose a file or folder"}>
      <Lattice busy={job.busy} progress={job.busy || job.progress === 1 ? job.progress : null} state={job.error ? "error" : result ? "done" : picked ? "ready" : "idle"}>
        {job.busy ? (
          <>
            <span className="font-mono text-[28px] font-medium holo-text">{Math.round((job.progress ?? 0) * 100)}%</span>
            <span className="mt-1 font-mono text-[10px] text-mist">{job.hud}</span>
          </>
        ) : picked ? (
          <>
            {picked.kind === "dir" ? <FolderClosed className="text-cyan" size={26} /> : <FileIcon className="text-cyan" size={26} />}
            <span className="mt-2 line-clamp-2 max-w-full break-all text-[14px] leading-tight">{picked.name}</span>
            <span className="mt-1 font-mono text-[10px] text-mist">{picked.kind === "dir" ? `${picked.items.length} files · ` : ""}{formatBytes(picked.size)}</span>
            <span className="mt-1 text-[10px] text-cyan/80">Tap to change</span>
          </>
        ) : (
          <>
            <Upload className="text-cyan" size={26} strokeWidth={1.8} />
            <span className="mt-2.5 text-[15px] leading-snug">Tap to choose a<br />file or folder</span>
          </>
        )}
      </Lattice>
    </DropTarget>
  );

  return (
    <Screen visual={sphere} hud={job.hud} tone={job.busy ? "busy" : "ready"}>
      <div className="mt-7 space-y-5 lg:mt-0">
        <Segmented label="Encrypt with" value={mode} onChange={(v) => { setMode(v); job.reset(); }} options={[{ value: "password", label: "Password" }, { value: "pubkey", label: "Public key" }]} />
        {mode === "password" ? (
          <PassField value={pass} onChange={setPass} onGenerate={() => setPass(generatePassphrase())} onEnter={go} />
        ) : (
          <RecipientPicker value={recipient} onChange={setRecipient} />
        )}
        <div className="flex flex-wrap items-center gap-2">
          <Chip active={cipher === CIPHER_AES} onClick={() => setCipher(CIPHER_AES)}>AES-256-GCM</Chip>
          <Chip active={cipher === CIPHER_CHACHA} onClick={() => setCipher(CIPHER_CHACHA)}>ChaCha20</Chip>
          {mode === "password" && (keyfile ? (
            <Chip active onClick={() => setKeyfile(null)} aria-label={`Remove keyfile ${keyfile.name}`} className="max-w-[9rem]"><KeyRound size={13} /><span className="truncate">{keyfile.name}</span><X size={12} /></Chip>
          ) : (
            <button type="button" onClick={() => kfRef.current?.click()} className="ml-auto font-mono text-[11px] text-mist hover:text-cyan">+ keyfile</button>
          ))}
          <input ref={kfRef} type="file" hidden onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) setKeyfile(f); }} />
        </div>
        <ErrorLine>{job.error}</ErrorLine>
        <div className="relative">
          <HoloButton onClick={job.busy ? job.cancel : go} busy={job.busy} aria-label={job.busy ? "Cancel encryption" : "Encrypt"}>
            {job.busy ? "CANCEL" : <><Lock size={18} strokeWidth={2.2} />ENCRYPT</>}
          </HoloButton>
        </div>
      </div>
      <ResultSheet result={result} title="Encrypted" again="Encrypt another"
        note={mode === "password" ? "Keep your passphrase safe — nobody, including us, can recover it." : "Only the holder of the matching private key can open this file."}
        onClose={() => { setResult(null); setPicked(null); job.reset(); }} />
    </Screen>
  );
}
