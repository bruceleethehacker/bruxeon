import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { importPublic, fingerprint, type PrivateKey, type PublicKey } from "./bxn/core";

export interface Identity { id: string; name: string; privArmor: string; pubArmor: string; fingerprint: string; created: number }
export interface Contact { id: string; name: string; pubArmor: string; fingerprint: string; added: number }

interface Store {
  ready: boolean;
  identities: Identity[];
  contacts: Contact[];
  unlocked: Record<string, PrivateKey>;
  addIdentity(i: Omit<Identity, "id" | "created">, priv?: PrivateKey): Identity;
  removeIdentity(id: string): void;
  unlock(id: string, priv: PrivateKey): void;
  lock(id: string): void;
  addContact(name: string, armor: string): Contact;
  removeContact(id: string): void;
  renameContact(id: string, name: string): void;
  publicOfContact(c: Contact): PublicKey;
}
const Ctx = createContext<Store | null>(null);
const KEY = "bruxeon.keys.v1";
const uid = () => Array.from(crypto.getRandomValues(new Uint8Array(8)), (b) => b.toString(16).padStart(2, "0")).join("");

export function KeyProvider({ children }: { children: ReactNode }) {
  const [ready, setReady] = useState(false);
  const [identities, setIdentities] = useState<Identity[]>([]);
  const [contacts, setContacts] = useState<Contact[]>([]);
  const [unlocked, setUnlocked] = useState<Record<string, PrivateKey>>({});

  useEffect(() => {
    try {
      const raw = localStorage.getItem(KEY);
      if (raw) { const d = JSON.parse(raw); setIdentities(d.identities ?? []); setContacts(d.contacts ?? []); }
    } catch { /* corrupted storage: start fresh */ }
    setReady(true);
  }, []);
  useEffect(() => {
    if (ready) localStorage.setItem(KEY, JSON.stringify({ identities, contacts }));
  }, [ready, identities, contacts]);

  const addIdentity = useCallback((i: Omit<Identity, "id" | "created">, priv?: PrivateKey) => {
    const full = { ...i, id: uid(), created: Date.now() };
    setIdentities((xs) => [...xs.filter((x) => x.fingerprint !== i.fingerprint), full]);
    if (priv) setUnlocked((u) => ({ ...u, [full.id]: priv }));
    return full;
  }, []);
  const addContact = useCallback((name: string, armor: string) => {
    const pub = importPublic(armor);
    const c = { id: uid(), name: name.trim() || "Contact", pubArmor: armor.trim() + "\n", fingerprint: fingerprint(pub), added: Date.now() };
    setContacts((xs) => [...xs.filter((x) => x.fingerprint !== c.fingerprint), c]);
    return c;
  }, []);

  const value = useMemo<Store>(() => ({
    ready, identities, contacts, unlocked, addIdentity, addContact,
    removeIdentity: (id) => { setIdentities((xs) => xs.filter((x) => x.id !== id)); setUnlocked(({ [id]: _, ...rest }) => rest); },
    unlock: (id, priv) => setUnlocked((u) => ({ ...u, [id]: priv })),
    lock: (id) => setUnlocked(({ [id]: _, ...rest }) => rest),
    removeContact: (id) => setContacts((xs) => xs.filter((x) => x.id !== id)),
    renameContact: (id, name) => setContacts((xs) => xs.map((x) => (x.id === id ? { ...x, name } : x))),
    publicOfContact: (c) => importPublic(c.pubArmor),
  }), [ready, identities, contacts, unlocked, addIdentity, addContact]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
export function useKeys() { const c = useContext(Ctx); if (!c) throw new Error("KeyProvider missing"); return c; }
