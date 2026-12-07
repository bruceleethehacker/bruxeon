// BRUXEON .bxn format — byte-compatible with the Python reference (src/bruxeon/core).
import { blake2b } from "@noble/hashes/blake2.js";
import { hkdf } from "@noble/hashes/hkdf.js";
import { sha256 } from "@noble/hashes/sha2.js";
import { gcm } from "@noble/ciphers/aes.js";
import { chacha20poly1305 } from "@noble/ciphers/chacha.js";
import { x25519 } from "@noble/curves/ed25519.js";
import { ml_kem768 } from "@noble/post-quantum/ml-kem.js";
import { argon2id } from "hash-wasm";

export const MAGIC = [0x42, 0x52, 0x58]; // "BRX"
export const VERSION = 1;
export const MODE_PASSWORD = 1;
export const MODE_PUBKEY = 2;
export const CIPHER_AES = 1;
export const CIPHER_CHACHA = 2;
export const FLAG_PASSWORD = 1;
export const FLAG_KEYFILE = 2;
export const DEFAULT_CHUNK_LOG2 = 20;
export const TAG_LEN = 16;
export const MAX_META_CT = 64 * 1024;
export const MAX_TEXT_BYTES = 16 * 1024 * 1024;
const COMMON_LEN = 14;
const PW_LEN = 23;
const PK_LEN = 32 + 1088;

export class BxnError extends Error {
  constructor(message: string, public code: "format" | "auth" | "usage" | "cancel" = "format") {
    super(message);
  }
}

export interface Kdf { iterations: number; lanes: number; memoryKib: number }
export const DEFAULT_KDF: Kdf = { iterations: 3, lanes: 4, memoryKib: 256 * 1024 };

export function kdfProblem(k: Kdf): string | null {
  if (!(k.iterations >= 1 && k.iterations <= 20)) return "Argon2 iterations must be 1..20";
  if (!(k.lanes >= 1 && k.lanes <= 16)) return "Argon2 lanes must be 1..16";
  if (!(k.memoryKib >= 8 * k.lanes && k.memoryKib <= 2 * 1024 * 1024))
    return `Argon2 memory must be ${8 * k.lanes}..${2 * 1024 * 1024} KiB`;
  return null;
}

export interface Header {
  mode: number; cipher: number; chunkLog2: number; prefix: Uint8Array;
  flags: number; kdf?: Kdf; salt?: Uint8Array; ephPub?: Uint8Array; kemCt?: Uint8Array;
  raw: Uint8Array;
}

const te = new TextEncoder();
const td = new TextDecoder("utf-8", { fatal: true });

export function concat(...parts: Uint8Array[]): Uint8Array {
  const out = new Uint8Array(parts.reduce((n, p) => n + p.length, 0));
  let o = 0;
  for (const p of parts) { out.set(p, o); o += p.length; }
  return out;
}
export function u32(n: number) { const b = new Uint8Array(4); new DataView(b.buffer).setUint32(0, n >>> 0); return b; }
export function randomBytes(n: number) { return crypto.getRandomValues(new Uint8Array(n)); }

export function packHeader(h: Omit<Header, "raw">): Uint8Array {
  const common = concat(new Uint8Array([...MAGIC, VERSION, h.mode, h.cipher, h.chunkLog2]), h.prefix);
  if (h.mode === MODE_PASSWORD) {
    const k = h.kdf!;
    return concat(common, new Uint8Array([h.flags, k.iterations, k.lanes]), u32(k.memoryKib), h.salt!);
  }
  return concat(common, h.ephPub!, h.kemCt!);
}

/** Parse a header from the first bytes of a file. Returns header and its length. */
export function parseHeader(buf: Uint8Array): Header {
  if (buf.length < COMMON_LEN) throw new BxnError("File is truncated or is not a bruxeon file.");
  if (buf[0] !== MAGIC[0] || buf[1] !== MAGIC[1] || buf[2] !== MAGIC[2])
    throw new BxnError("Not a bruxeon file (bad magic bytes).");
  const version = buf[3]!, mode = buf[4]!, cipher = buf[5]!, chunkLog2 = buf[6]!;
  if (version !== VERSION) throw new BxnError(`Unsupported bruxeon format version ${version}; please upgrade.`);
  if (cipher !== CIPHER_AES && cipher !== CIPHER_CHACHA) throw new BxnError(`Unknown cipher id ${cipher}.`);
  if (chunkLog2 < 12 || chunkLog2 > 26) throw new BxnError("Corrupt header (bad chunk size).");
  const prefix = buf.slice(7, 14);
  if (mode === MODE_PASSWORD) {
    if (buf.length < COMMON_LEN + PW_LEN) throw new BxnError("File is truncated or is not a bruxeon file.");
    const flags = buf[14]!;
    if (!(flags & 3) || flags & ~3) throw new BxnError("Corrupt header (bad credential flags).");
    const kdf = { iterations: buf[15]!, lanes: buf[16]!, memoryKib: new DataView(buf.buffer, buf.byteOffset + 17, 4).getUint32(0) };
    const p = kdfProblem(kdf);
    if (p) throw new BxnError(`Refusing unsafe key-derivation settings in file: ${p}`);
    const salt = buf.slice(21, 37);
    return { mode, cipher, chunkLog2, prefix, flags, kdf, salt, raw: buf.slice(0, 37) };
  }
  if (mode === MODE_PUBKEY) {
    if (buf.length < COMMON_LEN + PK_LEN) throw new BxnError("File is truncated or is not a bruxeon file.");
    return { mode, cipher, chunkLog2, prefix, flags: 0, ephPub: buf.slice(14, 46), kemCt: buf.slice(46, 1134), raw: buf.slice(0, 1134) };
  }
  throw new BxnError(`Unknown encryption mode ${mode}.`);
}

export function passwordBytes(pw: string) { return te.encode(pw.normalize("NFKC")); }
export function keyfileDigestBytes(data: Uint8Array) { return blake2b(data, { dkLen: 32 }); }

export function buildSecret(password: string | null, kf: Uint8Array | null): Uint8Array {
  const pw = password ? passwordBytes(password) : new Uint8Array();
  const person = new Uint8Array(16); person.set(te.encode("bruxeon-secret"));
  const len = new Uint8Array(8); new DataView(len.buffer).setBigUint64(0, BigInt(pw.length));
  const k = kf ?? new Uint8Array();
  return blake2b(concat(len, pw, new Uint8Array([k.length]), k), { dkLen: 64, personalization: person });
}

export async function argon(secret: Uint8Array, salt: Uint8Array, k: Kdf): Promise<Uint8Array> {
  return argon2id({ password: secret, salt, iterations: k.iterations, parallelism: k.lanes, memorySize: k.memoryKib, hashLength: 32, outputType: "binary" });
}

export function payloadKey(master: Uint8Array, headerRaw: Uint8Array) {
  return hkdf(sha256, master, undefined, concat(te.encode("bruxeon/v1/payload"), headerRaw), 32);
}
export function hybridMaster(ssX: Uint8Array, ssK: Uint8Array, eph: Uint8Array, ct: Uint8Array, rx: Uint8Array, rk: Uint8Array) {
  return hkdf(sha256, concat(ssX, ssK), undefined, concat(te.encode("bruxeon/v1/hybrid"), eph, ct, rx, rk), 32);
}

export function nonce(prefix: Uint8Array, counter: number, last: boolean) {
  return concat(prefix, u32(counter), new Uint8Array([last ? 1 : 0]));
}
export type Aead = { seal(n: Uint8Array, pt: Uint8Array): Uint8Array; open(n: Uint8Array, ct: Uint8Array): Uint8Array };
export function makeAead(cipher: number, key: Uint8Array): Aead {
  const f = cipher === CIPHER_AES ? gcm : chacha20poly1305;
  return { seal: (n, pt) => f(key, n).encrypt(pt), open: (n, ct) => f(key, n).decrypt(ct) };
}

// ------------------------------------------------------------------ keys
export interface PublicKey { x25519: Uint8Array; mlkem: Uint8Array }
export interface PrivateKey { x25519: Uint8Array; mlkemSeed: Uint8Array }
const PUB_MAGIC = new Uint8Array([0x42, 0x52, 0x50, 1]);
const SEC_MAGIC = new Uint8Array([0x42, 0x52, 0x53, 1]);
export const PUB_LABEL = "BRUXEON PUBLIC KEY";
export const SEC_LABEL = "BRUXEON ENCRYPTED PRIVATE KEY";
export const MSG_LABEL = "BRUXEON MESSAGE";

export function b64(bytes: Uint8Array): string {
  let s = ""; for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(s);
}
export function unb64(s: string): Uint8Array {
  if (!/^[A-Za-z0-9+/]*={0,2}$/.test(s) || s.length % 4) throw new BxnError("Damaged base64.");
  const bin = atob(s); const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}
export function armor(label: string, data: Uint8Array) {
  const body = b64(data).match(/.{1,64}/g) ?? [];
  return `-----BEGIN ${label}-----\n${body.join("\n")}\n-----END ${label}-----\n`;
}
export function dearmorStrict(label: string, text: string): Uint8Array {
  const begin = `-----BEGIN ${label}-----`, end = `-----END ${label}-----`;
  const t = text.trim();
  if (!t.startsWith(begin) || !t.endsWith(end)) throw new BxnError(`Not a ${label.toLowerCase()} file.`);
  try { return unb64(t.slice(begin.length, t.length - end.length).replace(/\s+/g, "")); }
  catch { throw new BxnError(`Corrupt ${label.toLowerCase()} file.`); }
}

export function generateKeypair(): PrivateKey {
  return { x25519: x25519.utils.randomSecretKey(), mlkemSeed: randomBytes(64) };
}
export function publicOf(p: PrivateKey): PublicKey {
  return { x25519: x25519.getPublicKey(p.x25519), mlkem: ml_kem768.keygen(p.mlkemSeed).publicKey };
}
export function fingerprint(p: PublicKey): string {
  const hex = Array.from(sha256(concat(PUB_MAGIC, p.x25519, p.mlkem)), (b) => b.toString(16).padStart(2, "0")).join("").toUpperCase().slice(0, 20);
  return hex.match(/.{4}/g)!.join("-");
}
export function exportPublic(p: PublicKey) { return armor(PUB_LABEL, concat(PUB_MAGIC, p.x25519, p.mlkem)); }
export function importPublic(text: string): PublicKey {
  const blob = dearmorStrict(PUB_LABEL, text);
  if (blob.length !== 4 + 32 + 1184 || !PUB_MAGIC.every((b, i) => blob[i] === b)) throw new BxnError("Corrupt or unsupported public key file.");
  return { x25519: blob.slice(4, 36), mlkem: blob.slice(36) };
}
export async function exportPrivate(p: PrivateKey, passphrase: string, kdf: Kdf = DEFAULT_KDF) {
  if (!passphrase) throw new BxnError("A passphrase is required to protect the private key.", "usage");
  const salt = randomBytes(16), n = randomBytes(12);
  const head = concat(SEC_MAGIC, new Uint8Array([kdf.iterations, kdf.lanes]), u32(kdf.memoryKib), salt);
  const key = await argon(passwordBytes(passphrase), salt, kdf);
  const ct = chacha20poly1305(key, n, head).encrypt(concat(p.x25519, p.mlkemSeed));
  return armor(SEC_LABEL, concat(head, n, ct));
}
export function isPrivateArmor(text: string) { return text.includes(`-----BEGIN ${SEC_LABEL}-----`); }
export async function importPrivate(text: string, passphrase: string): Promise<PrivateKey> {
  const blob = dearmorStrict(SEC_LABEL, text);
  if (blob.length !== 26 + 12 + 96 + 16 || !SEC_MAGIC.every((b, i) => blob[i] === b)) throw new BxnError("Corrupt or unsupported private key file.");
  const kdf = { iterations: blob[4]!, lanes: blob[5]!, memoryKib: new DataView(blob.buffer, blob.byteOffset + 6, 4).getUint32(0) };
  const p = kdfProblem(kdf); if (p) throw new BxnError(`Refusing unsafe key-derivation settings in file: ${p}`);
  const head = blob.slice(0, 26);
  const key = await argon(passwordBytes(passphrase), blob.slice(10, 26), kdf);
  let secret: Uint8Array;
  try { secret = chacha20poly1305(key, blob.slice(26, 38), head).decrypt(blob.slice(38)); }
  catch { throw new BxnError("Wrong passphrase, or the key file is damaged.", "auth"); }
  return { x25519: secret.slice(0, 32), mlkemSeed: secret.slice(32) };
}

// ------------------------------------------------------------------ header + key
export interface Creds { password?: string; keyfile?: Uint8Array; recipient?: PublicKey; identity?: PrivateKey }

export async function newHeaderAndKey(cipher: number, chunkLog2: number, c: Creds, kdf: Kdf = DEFAULT_KDF) {
  const prefix = randomBytes(7);
  if (c.recipient) {
    if (c.password || c.keyfile) throw new BxnError("Choose either a recipient public key or a password/keyfile, not both.", "usage");
    const eph = x25519.utils.randomSecretKey();
    const ephPub = x25519.getPublicKey(eph);
    let ssX: Uint8Array, enc: { cipherText: Uint8Array; sharedSecret: Uint8Array };
    try { ssX = x25519.getSharedSecret(eph, c.recipient.x25519); enc = ml_kem768.encapsulate(c.recipient.mlkem); }
    catch { throw new BxnError("The recipient public key is invalid."); }
    const master = hybridMaster(ssX, enc.sharedSecret, ephPub, enc.cipherText, c.recipient.x25519, c.recipient.mlkem);
    const h = { mode: MODE_PUBKEY, cipher, chunkLog2, prefix, flags: 0, ephPub, kemCt: enc.cipherText };
    const raw = packHeader(h);
    return { header: { ...h, raw }, key: payloadKey(master, raw) };
  }
  if (!c.password && !c.keyfile) throw new BxnError("Provide a password, a keyfile, or a recipient public key.", "usage");
  const p = kdfProblem(kdf); if (p) throw new BxnError(p, "usage");
  const salt = randomBytes(16);
  const flags = (c.password ? FLAG_PASSWORD : 0) | (c.keyfile ? FLAG_KEYFILE : 0);
  const kf = c.keyfile ? keyfileDigestBytes(c.keyfile) : null;
  const master = await argon(buildSecret(c.password || null, kf), salt, kdf);
  const h = { mode: MODE_PASSWORD, cipher, chunkLog2, prefix, flags, kdf, salt };
  const raw = packHeader(h);
  return { header: { ...h, raw }, key: payloadKey(master, raw) };
}

export async function deriveKey(h: Header, c: Creds): Promise<Uint8Array> {
  if (h.mode === MODE_PASSWORD) {
    const needPw = !!(h.flags & FLAG_PASSWORD), needKf = !!(h.flags & FLAG_KEYFILE);
    if (needPw && !c.password) throw new BxnError("This file is protected by a password.", "usage");
    if (needKf && !c.keyfile) throw new BxnError("This file also needs the keyfile it was encrypted with.", "usage");
    const kf = needKf && c.keyfile ? keyfileDigestBytes(c.keyfile) : null;
    const master = await argon(buildSecret(needPw ? c.password! : null, kf), h.salt!, h.kdf!);
    return payloadKey(master, h.raw);
  }
  if (!c.identity) throw new BxnError("This file is encrypted to a public key; provide your private key file.", "usage");
  let ssX: Uint8Array, ssK: Uint8Array;
  try {
    ssX = x25519.getSharedSecret(c.identity.x25519, h.ephPub!);
    ssK = ml_kem768.decapsulate(h.kemCt!, ml_kem768.keygen(c.identity.mlkemSeed).secretKey);
  } catch { throw new BxnError("Corrupt file (invalid key exchange data)."); }
  const pub = publicOf(c.identity);
  return payloadKey(hybridMaster(ssX, ssK, h.ephPub!, h.kemCt!, pub.x25519, pub.mlkem), h.raw);
}

// ------------------------------------------------------------------ stream
export interface Meta { v?: number; name?: string; kind: "file" | "dir" | "text"; size: number }
export type Source = { size: number; read(offset: number, len: number): Promise<Uint8Array> };
export type Progress = (done: number, total: number) => void;
export type CancelCheck = () => boolean;

export function bytesSource(b: Uint8Array): Source {
  return { size: b.length, read: async (o, l) => b.subarray(o, Math.min(o + l, b.length)) };
}

/** Encrypt a plaintext source; emits ciphertext pieces through `sink`. */
export async function encryptStream(src: Source, meta: Meta, header: Header, key: Uint8Array, sink: (b: Uint8Array) => void | Promise<void>, onProgress?: Progress, cancelled?: CancelCheck) {
  const aead = makeAead(header.cipher, key);
  const chunk = 1 << header.chunkLog2;
  await sink(header.raw);
  const ordered: Record<string, unknown> = { v: meta.v ?? 1 };
  if (meta.name !== undefined) ordered["name"] = meta.name;
  ordered["kind"] = meta.kind; ordered["size"] = meta.size;
  const mct = aead.seal(nonce(header.prefix, 0, false), te.encode(JSON.stringify(ordered)));
  await sink(concat(u32(mct.length), mct));
  const n = Math.max(1, Math.ceil(src.size / chunk));
  if (n > 2 ** 32 - 2) throw new BxnError("Input is too large for this chunk size.", "usage");
  for (let i = 0; i < n; i++) {
    if (cancelled?.()) throw new BxnError("Cancelled.", "cancel");
    const pt = await src.read(i * chunk, chunk);
    await sink(aead.seal(nonce(header.prefix, i + 1, i === n - 1), pt));
    onProgress?.(Math.min((i + 1) * chunk, src.size), src.size);
  }
}

/** Decrypt a .bxn source fully; plaintext is only handed over after the final chunk authenticates. */
export async function decryptStream(src: Source, c: Creds, sink: (b: Uint8Array) => void | Promise<void>, onProgress?: Progress, cancelled?: CancelCheck, onMeta?: (m: Meta) => void) {
  const head = await src.read(0, 1134);
  const header = parseHeader(head);
  const key = await deriveKey(header, c);
  const aead = makeAead(header.cipher, key);
  let off = header.raw.length;
  const lenB = await src.read(off, 4);
  if (lenB.length !== 4) throw new BxnError("File is truncated.");
  const mlen = new DataView(lenB.buffer, lenB.byteOffset, 4).getUint32(0);
  if (mlen < TAG_LEN || mlen > MAX_META_CT) throw new BxnError("Corrupt file (bad metadata block).");
  off += 4;
  const mct = await src.read(off, mlen);
  if (mct.length !== mlen) throw new BxnError("File is truncated.");
  off += mlen;
  let metaBytes: Uint8Array;
  try { metaBytes = aead.open(nonce(header.prefix, 0, false), mct); }
  catch { throw new BxnError("Wrong password/key, or the file has been modified or corrupted.", "auth"); }
  let meta: Meta;
  try { meta = JSON.parse(td.decode(metaBytes)); if (!meta || typeof meta !== "object") throw 0; }
  catch { throw new BxnError("Corrupt file (unreadable metadata)."); }
  onMeta?.(meta);
  const ctSize = (1 << header.chunkLog2) + TAG_LEN;
  let counter = 1;
  for (;;) {
    if (cancelled?.()) throw new BxnError("Cancelled.", "cancel");
    const remaining = src.size - off;
    const last = remaining <= ctSize;
    const ct = await src.read(off, last ? remaining : ctSize);
    if (ct.length < TAG_LEN) throw new BxnError("File is truncated.");
    if (counter > 2 ** 32 - 2) throw new BxnError("Corrupt file (too many chunks).");
    let pt: Uint8Array;
    try { pt = aead.open(nonce(header.prefix, counter, last), ct); }
    catch { throw new BxnError("Authentication failed: the file has been modified, truncated or corrupted.", "auth"); }
    await sink(pt);
    off += ct.length; counter++;
    onProgress?.(off, src.size);
    if (last) break;
  }
  return { header, meta };
}

// ------------------------------------------------------------------ text
const BLOCK = /-----BEGIN BRUXEON MESSAGE-----([\s\S]*?)-----END BRUXEON MESSAGE-----/;
export function isMessage(t: string) { return t.includes("-----BEGIN BRUXEON MESSAGE-----") && t.includes("-----END BRUXEON MESSAGE-----"); }
export function dearmorMessage(t: string): Uint8Array {
  const m = BLOCK.exec(t);
  if (!m) throw new BxnError("Not a BRUXEON message (BEGIN/END lines not found).");
  const body = m[1]!.replace(/^[ \t]*>+[ \t]?/gm, "").replace(/\s+/g, "");
  try { return unb64(body); } catch { throw new BxnError("Corrupt message (damaged base64)."); }
}
export async function encryptText(text: string, c: Creds, cipher = CIPHER_AES, kdf: Kdf = DEFAULT_KDF) {
  const data = te.encode(text);
  if (data.length > MAX_TEXT_BYTES) throw new BxnError("Text is too large for a message; encrypt it as a file instead.", "usage");
  const { header, key } = await newHeaderAndKey(cipher, 16, c, kdf);
  const parts: Uint8Array[] = [];
  await encryptStream(bytesSource(data), { v: 1, kind: "text", size: data.length }, header, key, (b) => { parts.push(b); });
  return armor(MSG_LABEL, concat(...parts));
}
export async function decryptText(armored: string, c: Creds) {
  const blob = dearmorMessage(armored);
  const parts: Uint8Array[] = [];
  const { meta } = await decryptStream(bytesSource(blob), c, (b) => { parts.push(b); });
  if (meta.kind !== "text") throw new BxnError("This is an encrypted file, not a message. Use Decrypt.", "usage");
  try { return td.decode(concat(...parts)); } catch { throw new BxnError("Corrupt message (invalid text encoding)."); }
}
export function peekMessageHeader(armored: string): Header { return parseHeader(dearmorMessage(armored)); }
