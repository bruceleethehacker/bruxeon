import { createFileRoute } from "@tanstack/react-router";
import { useEffect, useMemo, useRef, useState } from "react";
import { Lock, Unlock, Copy, Share2, ClipboardPaste, Eraser, Check } from "lucide-react";
import { toast } from "sonner";
import { Screen } from "@/components/bx/Shell";
import { Segmented, PassField, Chip, HoloButton, ErrorLine, Card, Hud, GhostButton } from "@/components/bx/parts";
import { RecipientPicker, IdentityUnlock } from "@/components/bx/KeyPickers";
import { useJob } from "@/lib/useJob";
import { useKeys } from "@/lib/keystore";
import { shareText } from "@/lib/files";
import { generatePassphrase } from "@/lib/words";
import { CIPHER_AES, CIPHER_CHACHA, MODE_PASSWORD, importPublic, isMessage, peekMessageHeader, type PrivateKey } from "@/lib/bxn/core";

export const Route = createFileRoute("/text")({
  head: () => ({
    meta: [
      { title: "Encrypt a message — BRUXEON" },
      { name: "description", content: "Turn any text into a pasteable BRUXEON message block for chat or email, and read ones you receive." },
      { property: "og:title", content: "Encrypt a message — BRUXEON" },
      { property: "og:description", content: "Pasteable post-quantum encrypted messages." },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary_large_image" },
    ],
  }),
  component: TextPage,
});

function TextPage() {
  const keys = useKeys();
  const job = useJob();
  const [input, setInput] = useState("");
  const [output, setOutput] = useState<string | null>(null);
  const [mode, setMode] = useState<"password" | "pubkey">("password");
  const [pass, setPass] = useState("");
  const [recipient, setRecipient] = useState<string | null>(null);
  const [cipher, setCipher] = useState(CIPHER_AES);
  const [identity, setIdentity] = useState<PrivateKey | null>(null);
  const [copied, setCopied] = useState(false);
  const outRef = useRef<HTMLDivElement>(null);
  useEffect(() => { if (output != null) outRef.current?.scrollIntoView({ behavior: "smooth", block: "center" }); }, [output]);

  const incoming = isMessage(input);
  const header = useMemo(() => { if (!incoming) return null; try { return peekMessageHeader(input); } catch { return null; } }, [incoming, input]);
  const needKey = header && header.mode !== MODE_PASSWORD;

  const go = async () => {
    job.reset(); setOutput(null);
    if (!input.trim()) return job.setError("Type or paste some text first.");
    if (incoming) {
      if (!header) return job.setError("This message block is damaged — make sure you copied all of it.");
      if (needKey && !identity) return job.setError("Unlock the private key this message was sent to.");
      if (!needKey && !pass) return job.setError("Enter the passphrase for this message.");
      const r = await job.start<string>({ op: "decryptText", text: input, creds: needKey ? { identity: identity! } : { password: pass } });
      if (r != null) setOutput(r);
    } else {
      let creds;
      if (mode === "password") { if (!pass) return job.setError("Enter a passphrase."); creds = { password: pass }; }
      else {
        const armor = recipient?.startsWith("me:") ? keys.identities.find((i) => "me:" + i.id === recipient)?.pubArmor : keys.contacts.find((c) => c.id === recipient)?.pubArmor;
        if (!armor) return job.setError("Choose who this is for, or import their public key.");
        creds = { recipient: importPublic(armor) };
      }
      const r = await job.start<string>({ op: "encryptText", text: input, creds, cipher });
      if (r) setOutput(r);
    }
  };

  const copy = async () => {
    if (!output) return;
    try { await navigator.clipboard.writeText(output); setCopied(true); setTimeout(() => setCopied(false), 1600); }
    catch { toast.error("Couldn't copy — select the text and copy it manually."); }
  };

  return (
    <Screen hud={job.hud} tone={job.busy ? "busy" : "ready"}>
      <div className="mx-auto mt-4 max-w-xl space-y-5">
        <div>
          <h1 className="text-[22px] font-bold">{incoming ? <span className="holo-text">Message detected</span> : "Secret message"}</h1>
          <p className="mt-1 text-[13px] text-mist">{incoming ? "Paste came from BRUXEON — it will be decrypted." : "Write text to encrypt, or paste a BRUXEON message to read it."}</p>
        </div>
        <Card className="p-0">
          <div className="flex items-center justify-between px-4 pt-3">
            <Hud>{incoming ? "ENCRYPTED BLOCK" : "PLAINTEXT"}</Hud>
            <div className="flex gap-1">
              <button aria-label="Paste" className="rounded-full p-1.5 text-mist hover:text-cyan" onClick={async () => { try { setInput(await navigator.clipboard.readText()); setOutput(null); } catch { toast.error("Clipboard access was blocked — long-press to paste."); } }}><ClipboardPaste size={16} /></button>
              {input && <button aria-label="Clear" className="rounded-full p-1.5 text-mist hover:text-pink" onClick={() => { setInput(""); setOutput(null); job.reset(); }}><Eraser size={16} /></button>}
            </div>
          </div>
          <textarea value={input} onChange={(e) => { setInput(e.target.value); setOutput(null); }} rows={6} placeholder="Meet at the north gate at nine."
            aria-label="Message" className={`w-full resize-y bg-transparent px-4 pb-4 pt-2 text-[14px] outline-none placeholder:text-mist/40 ${incoming ? "font-mono text-[11px] text-cyan/90" : ""}`} />
        </Card>

        {incoming ? (
          header && (needKey ? <IdentityUnlock onReady={setIdentity} /> : <PassField value={pass} onChange={setPass} meter={false} placeholder="Passphrase" onEnter={go} />)
        ) : (
          <>
            <Segmented label="Encrypt with" value={mode} onChange={setMode} options={[{ value: "password", label: "Password" }, { value: "pubkey", label: "Public key" }]} />
            {mode === "password" ? <PassField value={pass} onChange={setPass} onGenerate={() => setPass(generatePassphrase())} /> : <RecipientPicker value={recipient} onChange={setRecipient} />}
            <div className="flex gap-2">
              <Chip active={cipher === CIPHER_AES} onClick={() => setCipher(CIPHER_AES)}>AES-256-GCM</Chip>
              <Chip active={cipher === CIPHER_CHACHA} onClick={() => setCipher(CIPHER_CHACHA)}>ChaCha20</Chip>
            </div>
          </>
        )}
        <ErrorLine>{job.error}</ErrorLine>
        <HoloButton onClick={go} busy={job.busy} disabled={job.busy}>
          {incoming ? <><Unlock size={18} strokeWidth={2.2} />DECRYPT</> : <><Lock size={18} strokeWidth={2.2} />ENCRYPT</>}
        </HoloButton>

        {output != null && (
          <div ref={outRef}><Card className="rise relative overflow-hidden">
            <div className="absolute inset-x-0 top-0 h-px holo" />
            <Hud className="text-lime">{incoming ? "DECRYPTED · VERIFIED" : "READY TO PASTE"}</Hud>
            <pre className={`mt-2 max-h-72 overflow-auto whitespace-pre-wrap break-all ${incoming ? "font-sans text-[14px]" : "font-mono text-[10.5px] text-cyan/90"}`}>{output}</pre>
            <div className="mt-3 flex gap-2">
              <GhostButton onClick={copy}>{copied ? <Check size={15} className="text-lime" /> : <Copy size={15} />}{copied ? "Copied" : "Copy"}</GhostButton>
              <GhostButton onClick={async () => { if (!(await shareText(output))) copy(); }}><Share2 size={15} />Share</GhostButton>
              {!incoming && <GhostButton onClick={() => { setInput(output); setOutput(null); job.reset(); }}><Unlock size={15} />Decrypt</GhostButton>}
            </div>
          </Card></div>
        )}
      </div>
    </Screen>
  );
}
