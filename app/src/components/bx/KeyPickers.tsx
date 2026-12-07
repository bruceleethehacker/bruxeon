import { useEffect, useRef, useState } from "react";
import { Plus, Check, Upload, KeyRound, Unlock } from "lucide-react";
import { Link } from "@tanstack/react-router";
import { useKeys } from "@/lib/keystore";
import { Card, Hud, GhostButton, PassField, ErrorLine } from "./parts";
import { cn } from "@/lib/utils";
import { run } from "@/lib/bxn/client";
import { isPrivateArmor, type PrivateKey } from "@/lib/bxn/core";
import { Loader2 } from "lucide-react";

/** Choose a saved contact or import/paste a .pub to encrypt to. */
export function RecipientPicker({ value, onChange }: { value: string | null; onChange: (id: string | null) => void }) {
  const keys = useKeys();
  const fileRef = useRef<HTMLInputElement>(null);
  const [paste, setPaste] = useState(false);
  const [text, setText] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const all = [...keys.identities.map((i) => ({ id: "me:" + i.id, name: `${i.name} (you)`, fp: i.fingerprint })), ...keys.contacts.map((c) => ({ id: c.id, name: c.name, fp: c.fingerprint }))];
  const add = (armor: string, name: string) => {
    try { const c = keys.addContact(name, armor); onChange(c.id); setErr(null); setPaste(false); setText(""); }
    catch (e) { setErr((e as Error).message); }
  };
  return (
    <Card>
      <Hud>RECIPIENT</Hud>
      {all.length === 0 && !paste && <p className="mt-2 text-[13px] text-mist">No public keys yet. Import the recipient's <span className="font-mono">.pub</span> file or paste it.</p>}
      <ul className="mt-2 max-h-40 space-y-1.5 overflow-auto">
        {all.map((r) => (
          <li key={r.id}>
            <button type="button" onClick={() => onChange(r.id)} aria-pressed={value === r.id}
              className={cn("flex w-full items-center justify-between rounded-xl border px-3 py-2 text-left transition-colors", value === r.id ? "border-violet bg-violet/15" : "border-line/60 hover:border-cyan/40")}>
              <span><span className="block text-[14px]">{r.name}</span><span className="font-mono text-[10px] text-mist">{r.fp}</span></span>
              {value === r.id && <Check size={16} className="text-cyan" />}
            </button>
          </li>
        ))}
      </ul>
      {paste ? (
        <div className="mt-3 space-y-2">
          <textarea value={text} onChange={(e) => setText(e.target.value)} rows={4} placeholder="-----BEGIN BRUXEON PUBLIC KEY-----" className="w-full rounded-xl border border-line bg-ink/60 p-2 font-mono text-[11px] outline-none focus:border-cyan" />
          <div className="flex gap-2"><GhostButton onClick={() => add(text, "Pasted key")} disabled={!text.trim()}>Add key</GhostButton><GhostButton onClick={() => setPaste(false)}>Cancel</GhostButton></div>
        </div>
      ) : (
        <div className="mt-3 flex gap-2">
          <GhostButton onClick={() => fileRef.current?.click()}><Upload size={14} />Import .pub</GhostButton>
          <GhostButton onClick={() => setPaste(true)}><Plus size={14} />Paste</GhostButton>
        </div>
      )}
      <input ref={fileRef} type="file" accept=".pub,text/plain" hidden onChange={async (e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) add(await f.text(), f.name.replace(/\.pub$/i, "")); }} />
      <ErrorLine>{err}</ErrorLine>
    </Card>
  );
}

/** Select and unlock a private key (saved identity or imported .key). Calls onReady with the unlocked key. */
export function IdentityUnlock({ onReady }: { onReady: (priv: PrivateKey | null) => void }) {
  const keys = useKeys();
  const fileRef = useRef<HTMLInputElement>(null);
  const [sel, setSel] = useState<string | null>(keys.identities[0]?.id ?? null);
  const [imported, setImported] = useState<{ armor: string; name: string } | null>(null);
  const [pass, setPass] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const ident = keys.identities.find((i) => i.id === sel);
  const unlockedKey = sel ? keys.unlocked[sel] : undefined;

  useEffect(() => { if (unlockedKey && !imported) onReady(unlockedKey); }, [unlockedKey, imported]); // eslint-disable-line react-hooks/exhaustive-deps

  const unlock = async () => {
    const armor = imported?.armor ?? ident?.privArmor; if (!armor || !pass) return;
    setBusy(true); setErr(null);
    try {
      const r = await run<{ priv: PrivateKey; pubArmor: string; fingerprint: string }>({ op: "loadKey", armored: armor, passphrase: pass }).promise;
      if (imported) { const n = keys.addIdentity({ name: imported.name, privArmor: armor, pubArmor: r.pubArmor, fingerprint: r.fingerprint }, r.priv); setSel(n.id); setImported(null); }
      else if (sel) keys.unlock(sel, r.priv);
      setPass(""); onReady(r.priv);
    } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };

  return (
    <div className="space-y-3">
      <Card>
        <Hud>PRIVATE KEY</Hud>
        {keys.identities.length === 0 && !imported && <p className="mt-2 text-[13px] text-mist">This file was sent to a public key. Import your <span className="font-mono">.key</span> file, or create one in <Link to="/keys" className="text-cyan underline-offset-2 hover:underline">Keys</Link>.</p>}
        <ul className="mt-2 space-y-1.5">
          {keys.identities.map((i) => (
            <li key={i.id}>
              <button type="button" onClick={() => { setSel(i.id); setImported(null); onReady(keys.unlocked[i.id] ?? null); }} aria-pressed={sel === i.id && !imported}
                className={cn("flex w-full items-center justify-between rounded-xl border px-3 py-2 text-left", sel === i.id && !imported ? "border-violet bg-violet/15" : "border-line/60")}>
                <span><span className="block text-[14px]">{i.name}</span><span className="font-mono text-[10px] text-mist">{i.fingerprint}</span></span>
                {keys.unlocked[i.id] ? <Unlock size={15} className="text-lime" /> : <KeyRound size={15} className="text-mist" />}
              </button>
            </li>
          ))}
          {imported && <li className="rounded-xl border border-violet bg-violet/15 px-3 py-2 text-[14px]">{imported.name} <span className="font-mono text-[10px] text-mist">(imported)</span></li>}
        </ul>
        <GhostButton className="mt-3" onClick={() => fileRef.current?.click()}><Upload size={14} />Import .key</GhostButton>
        <input ref={fileRef} type="file" accept=".key,text/plain" hidden onChange={async (e) => {
          const f = e.target.files?.[0]; e.target.value = ""; if (!f) return; const t = await f.text();
          if (!isPrivateArmor(t)) { setErr("That isn't a BRUXEON private key file."); return; }
          setImported({ armor: t, name: f.name.replace(/\.key$/i, "") }); setErr(null); onReady(null);
        }} />
        {unlockedKey && !imported && <p className="mt-3 font-mono text-[11px] text-lime">Unlocked for this session</p>}
      </Card>
      {(imported || (ident && !unlockedKey)) && (
        <div className="space-y-2">
          <PassField label="KEY PASSPHRASE" value={pass} onChange={setPass} placeholder="Passphrase for this key" meter={false} onEnter={unlock} />
          <GhostButton onClick={unlock} disabled={!pass || busy} className="w-full">{busy ? <Loader2 size={15} className="animate-spin" /> : <Unlock size={15} />}Unlock key</GhostButton>
        </div>
      )}
      <ErrorLine>{err}</ErrorLine>
    </div>
  );
}
