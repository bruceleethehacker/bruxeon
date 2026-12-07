// @vitest-environment node
// Cross-checks the app against files made by the Python BRUXEON CLI (src/test/fixtures).
import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import * as B from "@/lib/bxn/core";
import { planTar, parseTar } from "@/lib/bxn/tar";
import { strength } from "@/lib/words";

const F = (n: string) => new Uint8Array(readFileSync(join(__dirname, "fixtures", n)));
const T = (n: string) => readFileSync(join(__dirname, "fixtures", n), "utf8");
const hello = new TextEncoder().encode("hello from the python cli\n".repeat(300));
const fast = { iterations: 1, lanes: 1, memoryKib: 64 };

async function decrypt(bytes: Uint8Array, c: B.Creds) {
  const parts: Uint8Array[] = [];
  const r = await B.decryptStream(B.bytesSource(bytes), c, (b) => { parts.push(b); });
  return { data: B.concat(...parts), meta: r.meta };
}
async function encrypt(data: Uint8Array, c: B.Creds, cipher = B.CIPHER_AES, chunkLog2 = 12) {
  const { header, key } = await B.newHeaderAndKey(cipher, chunkLog2, c, fast);
  const parts: Uint8Array[] = [];
  await B.encryptStream(B.bytesSource(data), { v: 1, name: "x.bin", kind: "file", size: data.length }, header, key, (b) => { parts.push(b); });
  return B.concat(...parts);
}

describe("Python CLI interop", () => {
  it("opens a password + keyfile ChaCha20 file from the CLI", async () => {
    const r = await decrypt(F("py_pw_kf_chacha.bxn"), { password: "orbit-velvet-cedar-nine", keyfile: F("keyfile.bin") });
    expect(r.data).toEqual(hello);
    expect(r.meta).toEqual({ v: 1, name: "hello.txt", kind: "file", size: hello.length });
  });
  it("opens a public-key file with a CLI private key and matches its fingerprint", async () => {
    const priv = await B.importPrivate(T("py.key"), "key-pass");
    expect(B.fingerprint(B.publicOf(priv))).toBe(T("fingerprint.txt"));
    expect(B.fingerprint(B.importPublic(T("py.pub")))).toBe(T("fingerprint.txt"));
    expect((await decrypt(F("py_pk.bxn"), { identity: priv })).data).toEqual(hello);
  });
  it("reads a quoted CLI message pasted from chat", async () => {
    expect(await B.decryptText(T("py_msg.txt"), { password: "pw" })).toBe("héllo 🌍");
  });
  it("unpacks a folder encrypted by the CLI", async () => {
    const r = await decrypt(F("py_dir.bxn"), { password: "pw" });
    expect(r.meta.kind).toBe("dir");
    const files = Object.fromEntries(parseTar(r.data).map((e) => [e.path, e.data.length]));
    expect(files).toEqual({ "a.txt": 1, "sub/ünï.txt": 5000 });
  });
});

describe("rejection", () => {
  it("rejects a wrong password", async () => {
    await expect(decrypt(F("py_pw_kf_chacha.bxn"), { password: "nope", keyfile: F("keyfile.bin") })).rejects.toThrow(/Wrong password/);
  });
  it("rejects a missing keyfile", async () => {
    await expect(decrypt(F("py_pw_kf_chacha.bxn"), { password: "orbit-velvet-cedar-nine" })).rejects.toThrow(/keyfile/);
  });
  it("rejects a single flipped bit in the payload", async () => {
    const b = F("py_pw_kf_chacha.bxn"); b[b.length - 30]! ^= 1;
    await expect(decrypt(b, { password: "orbit-velvet-cedar-nine", keyfile: F("keyfile.bin") })).rejects.toThrow(/Authentication failed/);
  });
  it("rejects truncation at a chunk boundary", async () => {
    const b = F("py_pw_kf_chacha.bxn");
    const cut = 37 + 4 + 0; // header + len; find meta length then cut after first chunk
    const mlen = new DataView(b.buffer, b.byteOffset + 37, 4).getUint32(0);
    const trunc = b.slice(0, cut + mlen + 4096 + 16);
    await expect(decrypt(trunc, { password: "orbit-velvet-cedar-nine", keyfile: F("keyfile.bin") })).rejects.toThrow(/Authentication failed/);
  });
  it("refuses hostile Argon2 settings in a header", () => {
    const b = F("py_pw_kf_chacha.bxn"); b[15] = 21;
    expect(() => B.parseHeader(b)).toThrow(/unsafe key-derivation/);
  });
});

describe("app-made files", () => {
  it("round-trips every cipher with an empty final chunk", async () => {
    const data = new Uint8Array(8192).fill(7); // exact multiple of 4 KiB chunks
    for (const c of [B.CIPHER_AES, B.CIPHER_CHACHA]) {
      const enc = await encrypt(data, { password: "p" }, c);
      expect((await decrypt(enc, { password: "p" })).data).toEqual(data);
    }
  });
  it("writes the default Argon2id settings: t=3, p=4, 256 MiB", () => {
    expect(B.DEFAULT_KDF).toEqual({ iterations: 3, lanes: 4, memoryKib: 262144 });
  });
  it("tar written by the app parses back", async () => {
    const t = planTar([{ path: "a.txt", file: new Blob(["hi"]) }, { path: "deep/ünï.txt", file: new Blob(["x".repeat(600)]) }]);
    const bytes = new Uint8Array(await new Blob(t.parts as BlobPart[]).arrayBuffer());
    expect(bytes.length).toBe(t.size);
    expect(parseTar(bytes).map((e) => e.path)).toEqual(["a.txt", "deep/ünï.txt"]);
  });
});

describe("passphrase meter", () => {
  it("rates a 4-word passphrase as Strong", () => {
    expect(strength("orbit-velvet-cedar-nine")).toMatchObject({ label: "Strong", detail: "4 words", score: 3 });
  });
});
