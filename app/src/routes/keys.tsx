import { createFileRoute, Link } from "@tanstack/react-router";
import { useRef, useState } from "react";
import { Plus, Download, Share2, Trash2, Lock, Upload, KeyRound, Users, Info, Copy } from "lucide-react";
import { toast } from "sonner";
import { Screen } from "@/components/bx/Shell";
import { Lattice } from "@/components/bx/Lattice";
import { Card, Hud, GhostButton, HoloButton, PassField, Sheet, ErrorLine } from "@/components/bx/parts";
import { useKeys, type Identity } from "@/lib/keystore";
import { run } from "@/lib/bxn/client";
import { downloadBlob, shareText } from "@/lib/files";
import { generatePassphrase, strength } from "@/lib/words";
import { isPrivateArmor, type PrivateKey } from "@/lib/bxn/core";

export const Route = createFileRoute("/keys")({
  head: () => ({
    meta: [
      { title: "Keys — BRUXEON" },
      { name: "description", content: "Create a hybrid X25519 + ML-KEM-768 key pair and manage the public keys of people you send files to." },
      { property: "og:title", content: "Keys — BRUXEON" },
      { property: "og:description", content: "Post-quantum key pairs, kept encrypted on your device." },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary_large_image" },
    ],
  }),
  component: KeysPage,
});

const fileSafe = (s: string) => s.replace(/[^\w.-]+/g, "_") || "bruxeon";

function KeysPage() {
  const keys = useKeys();
  const [creating, setCreating] = useState(false);
  const [importing, setImporting] = useState<{ armor: string; name: string } | null>(null);
  const [removing, setRemoving] = useState<{ kind: "id" | "contact"; id: string; name: string } | null>(null);
  const keyRef = useRef<HTMLInputElement>(null);
  const pubRef = useRef<HTMLInputElement>(null);
  const [paste, setPaste] = useState<string | null>(null);

  const addPub = (armor: string, name: string) => {
    try { const c = keys.addContact(name, armor); toast.success(`Added ${c.name} · ${c.fingerprint}`); setPaste(null); }
    catch (e) { toast.error((e as Error).message); }
  };

  return (
    <Screen>
      <div className="mx-auto mt-4 max-w-xl space-y-6">
        <section aria-labelledby="mine" className="space-y-3">
          <div className="flex items-end justify-between">
            <div><Hud>IDENTITY</Hud><h1 id="mine" className="mt-1 text-[22px] font-bold">My keys</h1></div>
            <GhostButton onClick={() => keyRef.current?.click()}><Upload size={14} />Import .key</GhostButton>
            <input ref={keyRef} type="file" hidden accept=".key,text/plain" onChange={async (e) => {
              const f = e.target.files?.[0]; e.target.value = ""; if (!f) return; const t = await f.text();
              if (!isPrivateArmor(t)) return void toast.error("That isn't a BRUXEON private key file.");
              setImporting({ armor: t, name: f.name.replace(/\.key$/i, "") });
            }} />
          </div>
          {keys.ready && keys.identities.length === 0 && (
            <Card className="flex flex-col items-center gap-2 py-6 text-center">
              <div className="w-36"><Lattice labels={false} /></div>
              <p className="text-[15px] font-medium">No key pair yet</p>
              <p className="max-w-xs text-[13px] text-mist">Create one so people can send you files only you can open — protected against future quantum computers.</p>
            </Card>
          )}
          {keys.identities.map((i) => <IdentityCard key={i.id} ident={i} unlocked={!!keys.unlocked[i.id]} onLock={() => keys.lock(i.id)} onRemove={() => setRemoving({ kind: "id", id: i.id, name: i.name })} />)}
          <HoloButton onClick={() => setCreating(true)}><Plus size={18} />NEW KEY PAIR</HoloButton>
        </section>

        <section aria-labelledby="contacts" className="space-y-3">
          <div className="flex items-end justify-between">
            <div><Hud>RECIPIENTS</Hud><h2 id="contacts" className="mt-1 text-[22px] font-bold">Public keys</h2></div>
            <div className="flex gap-2">
              <GhostButton onClick={() => setPaste("")} aria-label="Paste a public key"><Copy size={14} /></GhostButton>
              <GhostButton onClick={() => pubRef.current?.click()}><Upload size={14} />.pub</GhostButton>
            </div>
            <input ref={pubRef} type="file" hidden accept=".pub,text/plain" onChange={async (e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) addPub(await f.text(), f.name.replace(/\.pub$/i, "")); }} />
          </div>
          {paste != null && (
            <Card className="space-y-2">
              <textarea autoFocus value={paste} onChange={(e) => setPaste(e.target.value)} rows={4} placeholder="-----BEGIN BRUXEON PUBLIC KEY-----" className="w-full rounded-xl border border-line bg-ink/60 p-2 font-mono text-[11px] outline-none focus:border-cyan" />
              <div className="flex gap-2"><GhostButton disabled={!paste.trim()} onClick={() => addPub(paste, "Pasted key")}>Add key</GhostButton><GhostButton onClick={() => setPaste(null)}>Cancel</GhostButton></div>
            </Card>
          )}
          {keys.ready && keys.contacts.length === 0 && paste == null && (
            <Card className="flex items-center gap-3"><Users className="shrink-0 text-violet" size={20} /><p className="text-[13px] text-mist">Add someone's <span className="font-mono text-foreground">.pub</span> to encrypt files only they can open. Compare fingerprints with them in person or by call.</p></Card>
          )}
          <ul className="space-y-2">
            {keys.contacts.map((c) => (
              <li key={c.id}>
                <Card className="flex items-center justify-between gap-3 py-3">
                  <div className="min-w-0">
                    <input aria-label="Contact name" defaultValue={c.name} onBlur={(e) => e.target.value.trim() && keys.renameContact(c.id, e.target.value.trim())} className="w-full bg-transparent text-[15px] outline-none focus:text-cyan" />
                    <p className="font-mono text-[10px] text-mist">{c.fingerprint}</p>
                  </div>
                  <button onClick={() => setRemoving({ kind: "contact", id: c.id, name: c.name })} aria-label={`Remove ${c.name}`} className="p-1.5 text-mist hover:text-pink"><Trash2 size={16} /></button>
                </Card>
              </li>
            ))}
          </ul>
        </section>

        <Link to="/about" className="flex items-center gap-2 font-mono text-[11px] text-mist hover:text-cyan"><Info size={14} />About BRUXEON & security notes</Link>
      </div>

      <CreateSheet open={creating} onClose={() => setCreating(false)} />
      <ImportSheet item={importing} onClose={() => setImporting(null)} />
      <Sheet open={!!removing} onClose={() => setRemoving(null)} title={`Remove ${removing?.name ?? ""}?`}>
        <p className="text-[13px] text-mist">{removing?.kind === "id" ? "Files sent to this key can never be opened again unless you have a backup of its .key file." : "You can add their public key again later."}</p>
        <div className="mt-4 flex gap-2">
          <GhostButton className="flex-1 border-pink/50 text-pink" onClick={() => { if (removing) { if (removing.kind === "id") keys.removeIdentity(removing.id); else keys.removeContact(removing.id); } setRemoving(null); }}><Trash2 size={15} />Remove</GhostButton>
          <GhostButton className="flex-1" onClick={() => setRemoving(null)}>Keep</GhostButton>
        </div>
      </Sheet>
    </Screen>
  );
}

function IdentityCard({ ident, unlocked, onLock, onRemove }: { ident: Identity; unlocked: boolean; onLock: () => void; onRemove: () => void }) {
  return (
    <Card className="relative overflow-hidden">
      <div className="absolute inset-x-0 top-0 h-px holo opacity-80" />
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="truncate text-[16px] font-medium">{ident.name}</p>
          <p className="mt-1 font-mono text-[12px] tracking-wider holo-text">{ident.fingerprint}</p>
          <p className="mt-1 font-mono text-[10px] text-mist">X25519 + ML-KEM-768 · {unlocked ? <span className="text-lime">unlocked</span> : "locked"}</p>
        </div>
        <KeyRound className="shrink-0 text-violet" size={20} />
      </div>
      <div className="mt-4 flex flex-wrap gap-2">
        <GhostButton onClick={() => downloadBlob(new Blob([ident.pubArmor], { type: "text/plain" }), `${fileSafe(ident.name)}.pub`)}><Download size={14} />.pub</GhostButton>
        <GhostButton onClick={async () => { if (!(await shareText(ident.pubArmor))) { await navigator.clipboard.writeText(ident.pubArmor).catch(() => {}); toast.success("Public key copied"); } }}><Share2 size={14} />Share</GhostButton>
        <GhostButton onClick={() => downloadBlob(new Blob([ident.privArmor], { type: "text/plain" }), `${fileSafe(ident.name)}.key`)}><Download size={14} />Backup .key</GhostButton>
        {unlocked && <GhostButton onClick={onLock} aria-label="Lock key"><Lock size={14} /></GhostButton>}
        <GhostButton onClick={onRemove} aria-label="Remove key"><Trash2 size={14} /></GhostButton>
      </div>
    </Card>
  );
}

function CreateSheet({ open, onClose }: { open: boolean; onClose: () => void }) {
  const keys = useKeys();
  const [name, setName] = useState("");
  const [pass, setPass] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const create = async () => {
    if (!pass) return setErr("Choose a passphrase to protect the private key.");
    if (strength(pass).score < 2) return setErr("Use a stronger passphrase — tap the dice for a random one.");
    setBusy(true); setErr(null);
    try {
      const r = await run<{ priv: PrivateKey; privArmor: string; pubArmor: string; fingerprint: string }>({ op: "genKey", passphrase: pass }).promise;
      keys.addIdentity({ name: name.trim() || "My key", privArmor: r.privArmor, pubArmor: r.pubArmor, fingerprint: r.fingerprint }, r.priv);
      toast.success("Key pair created — download a backup of the .key file.");
      setName(""); setPass(""); onClose();
    } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };
  return (
    <Sheet open={open} onClose={onClose} title="New key pair">
      <div className="space-y-3">
        <Card><label><Hud>NAME</Hud><input value={name} onChange={(e) => setName(e.target.value)} placeholder="My key" className="mt-2 w-full bg-transparent text-[15px] outline-none placeholder:text-mist/40" /></label></Card>
        <PassField label="KEY PASSPHRASE" value={pass} onChange={setPass} onGenerate={() => setPass(generatePassphrase())} onEnter={create} />
        <p className="text-[12px] text-mist">The private key is stored encrypted on this device. Back up the .key file — if you lose it, files sent to you can't be opened.</p>
        <ErrorLine>{err}</ErrorLine>
        <HoloButton onClick={create} busy={busy} disabled={busy}>{busy ? "GENERATING" : "CREATE"}</HoloButton>
      </div>
    </Sheet>
  );
}

function ImportSheet({ item, onClose }: { item: { armor: string; name: string } | null; onClose: () => void }) {
  const keys = useKeys();
  const [pass, setPass] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const go = async () => {
    if (!item || !pass) return;
    setBusy(true); setErr(null);
    try {
      const r = await run<{ priv: PrivateKey; pubArmor: string; fingerprint: string }>({ op: "loadKey", armored: item.armor, passphrase: pass }).promise;
      keys.addIdentity({ name: item.name, privArmor: item.armor, pubArmor: r.pubArmor, fingerprint: r.fingerprint }, r.priv);
      toast.success(`Imported ${item.name} · ${r.fingerprint}`); setPass(""); onClose();
    } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };
  return (
    <Sheet open={!!item} onClose={onClose} title={`Import ${item?.name ?? ""}`}>
      <div className="space-y-3">
        <PassField label="KEY PASSPHRASE" value={pass} onChange={setPass} meter={false} placeholder="Passphrase for this key" onEnter={go} autoFocus />
        <ErrorLine>{err}</ErrorLine>
        <HoloButton onClick={go} busy={busy} disabled={busy || !pass}>IMPORT</HoloButton>
      </div>
    </Sheet>
  );
}
