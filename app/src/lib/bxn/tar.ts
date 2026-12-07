// Minimal PAX tar writer/reader, compatible with Python's tarfile (arcname ".").
const te = new TextEncoder();
const td = new TextDecoder();

export interface TarInput { path: string; file: Blob } // path relative to the chosen folder root

function octal(n: number, len: number) { return n.toString(8).padStart(len - 1, "0") + "\0"; }

function headerBlock(name: string, size: number, type: string, mtime: number): Uint8Array {
  const h = new Uint8Array(512);
  const put = (s: string, off: number, len: number) => h.set(te.encode(s).subarray(0, len), off);
  put(name, 0, 100);
  put(octal(type === "5" ? 0o755 : 0o644, 8), 100, 8);
  put(octal(0, 8), 108, 8); put(octal(0, 8), 116, 8);
  put(octal(size, 12), 124, 12); put(octal(Math.floor(mtime), 12), 136, 12);
  put("        ", 148, 8); put(type, 156, 1);
  put("ustar\0", 257, 6); put("00", 263, 2);
  let sum = 0; for (const b of h) sum += b;
  put(octal(sum, 7) + " ", 148, 8);
  return h;
}
function pad(n: number) { return new Uint8Array((512 - (n % 512)) % 512); }

function paxRecord(key: string, value: string) {
  const body = ` ${key}=${value}\n`;
  let len = te.encode(body).length; let total = len + String(len).length;
  if (String(total).length !== String(len).length) total = len + String(total).length;
  return `${total}${body}`;
}

function entryHeader(name: string, size: number, type: string, mtime: number): Uint8Array[] {
  const ascii = /^[\x20-\x7e]*$/.test(name);
  const out: Uint8Array[] = [];
  if (!ascii || te.encode(name).length > 100) {
    const pax = te.encode(paxRecord("path", name));
    out.push(headerBlock("././@PaxHeader", pax.length, "x", mtime), pax, pad(pax.length));
  }
  out.push(headerBlock(ascii ? name : "././@LongName", size, type, mtime));
  return out;
}

/** Plan a tar stream: returns total size and a list of parts (bytes or file blobs). */
export function planTar(files: TarInput[]): { size: number; parts: (Uint8Array | Blob)[] } {
  const parts: (Uint8Array | Blob)[] = [];
  const dirs = new Set<string>();
  const now = Date.now() / 1000;
  parts.push(...entryHeader(".", 0, "5", now));
  for (const f of files) {
    const segs = f.path.split("/").filter(Boolean);
    for (let i = 1; i < segs.length; i++) {
      const d = segs.slice(0, i).join("/");
      if (!dirs.has(d)) { dirs.add(d); parts.push(...entryHeader(`./${d}/`, 0, "5", now)); }
    }
    const mt = (f.file as File).lastModified ? (f.file as File).lastModified / 1000 : now;
    parts.push(...entryHeader(`./${segs.join("/")}`, f.file.size, "0", mt), f.file, pad(f.file.size));
  }
  parts.push(new Uint8Array(1024));
  const size = parts.reduce((n, p) => n + (p instanceof Blob ? p.size : p.length), 0);
  return { size, parts };
}

/** Parse a tar archive into files (safe: rejects absolute and parent paths). */
export function parseTar(buf: Uint8Array): { path: string; data: Uint8Array }[] {
  const out: { path: string; data: Uint8Array }[] = [];
  let off = 0; let paxPath: string | null = null; let longName: string | null = null;
  while (off + 512 <= buf.length) {
    const h = buf.subarray(off, off + 512);
    if (h.every((b) => b === 0)) break;
    const str = (o: number, l: number) => td.decode(h.subarray(o, o + l)).replace(/\0.*$/s, "");
    const size = parseInt(str(124, 12).trim() || "0", 8);
    const type = str(156, 1) || "0";
    const prefix = str(345, 155);
    let name = str(0, 100); if (prefix) name = `${prefix}/${name}`;
    const data = buf.subarray(off + 512, off + 512 + size);
    off += 512 + Math.ceil(size / 512) * 512;
    if (type === "x") { for (const m of td.decode(data).matchAll(/\d+ path=([^\n]*)\n/g)) paxPath = m[1]!; continue; }
    if (type === "L") { longName = td.decode(data).replace(/\0.*$/s, ""); continue; }
    if (type === "g") continue;
    const full = paxPath ?? longName ?? name; paxPath = longName = null;
    if (type !== "0" && type !== "\0" && type !== "7") continue;
    const clean = full.replace(/^\.\//, "").split("/").filter((s) => s && s !== ".");
    if (full.startsWith("/") || clean.includes("..")) throw new Error(`Refusing unsafe archive entry: ${full}`);
    out.push({ path: clean.join("/"), data });
  }
  return out;
}
