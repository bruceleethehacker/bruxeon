export function formatBytes(n: number) {
  if (n < 1024) return `${n} B`;
  const u = ["KB", "MB", "GB", "TB"]; let i = -1;
  do { n /= 1024; i++; } while (n >= 1024 && i < u.length - 1);
  return `${n.toFixed(n < 10 ? 1 : 0)} ${u[i]}`;
}

export function downloadBlob(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url; a.download = name; a.rel = "noopener";
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}

type NativeCapacitor = {
  isNativePlatform?: () => boolean;
  Plugins?: {
    Filesystem?: {
      writeFile: (options: { path: string; data: string; directory: "CACHE"; recursive: boolean }) => Promise<{ uri: string }>;
    };
    Share?: {
      share: (options: { title: string; url: string; dialogTitle: string }) => Promise<unknown>;
    };
  };
};

function blobToBase64(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result !== "string") return reject(new Error("Could not read the encrypted file."));
      resolve(reader.result.slice(reader.result.indexOf(",") + 1));
    };
    reader.onerror = () => reject(reader.error || new Error("Could not read the encrypted file."));
    reader.readAsDataURL(blob);
  });
}

/** Save through Android's native share sheet; ordinary browsers keep using downloads. */
export async function saveBlob(blob: Blob, name: string): Promise<"download" | "native"> {
  const capacitor = typeof window !== "undefined" ? (window as unknown as { Capacitor?: NativeCapacitor }).Capacitor : undefined;
  if (capacitor?.isNativePlatform?.()) {
    const filesystem = capacitor.Plugins?.Filesystem;
    const share = capacitor.Plugins?.Share;
    if (!filesystem || !share) throw new Error("Native file saving is unavailable. Reinstall the latest BRUXEON Android app.");
    const safeName = name.replace(/[\\/]/g, "_");
    const written = await filesystem.writeFile({ path: `BRUXEON/${safeName}`, data: await blobToBase64(blob), directory: "CACHE", recursive: true });
    await share.share({ title: name, url: written.uri, dialogTitle: "Save encrypted file" });
    return "native";
  }
  downloadBlob(blob, name);
  return "download";
}

export function canShareFile(blob: Blob, name: string) {
  try { return typeof navigator !== "undefined" && !!navigator.canShare?.({ files: [new File([blob], name)] }); } catch { return false; }
}
export async function shareFile(blob: Blob, name: string) {
  try { await navigator.share({ files: [new File([blob], name, { type: blob.type || "application/octet-stream" })], title: name }); }
  catch (e) { if ((e as Error).name !== "AbortError") throw e; }
}
export async function shareText(text: string) {
  if (navigator.share) { try { await navigator.share({ text }); return true; } catch (e) { if ((e as Error).name === "AbortError") return true; } }
  return false;
}

export interface PickedItem { path: string; file: File }
export interface Picked { kind: "file" | "dir"; name: string; size: number; items: PickedItem[] }

export function fromFileList(list: FileList | File[], asDir: boolean): Picked | null {
  const files = Array.from(list); if (!files.length) return null;
  if (!asDir && files.length === 1) { const f = files[0]!; return { kind: "file", name: f.name, size: f.size, items: [{ path: f.name, file: f }] }; }
  const first = (files[0] as File & { webkitRelativePath?: string }).webkitRelativePath || "";
  const root = first.split("/")[0] || "files";
  const items = files.map((f) => {
    const rel = (f as File & { webkitRelativePath?: string }).webkitRelativePath || f.name;
    return { path: rel.startsWith(root + "/") ? rel.slice(root.length + 1) : rel, file: f };
  });
  return { kind: "dir", name: root, size: items.reduce((n, i) => n + i.file.size, 0), items };
}

type Entry = { isFile: boolean; isDirectory: boolean; name: string; file?: (cb: (f: File) => void, err: (e: unknown) => void) => void; createReader?: () => { readEntries: (cb: (e: Entry[]) => void, err: (e: unknown) => void) => void } };

async function walk(entry: Entry, prefix: string, out: PickedItem[]) {
  if (entry.isFile) { const f = await new Promise<File>((res, rej) => entry.file!(res, rej)); out.push({ path: prefix + entry.name, file: f }); return; }
  const reader = entry.createReader!();
  for (;;) {
    const batch = await new Promise<Entry[]>((res, rej) => reader.readEntries(res, rej));
    if (!batch.length) break;
    for (const e of batch) await walk(e, prefix + entry.name + "/", out);
  }
}

/** Read a drop: one file, or one folder (walked recursively), or several files as a folder. */
export async function fromDrop(dt: DataTransfer): Promise<Picked | null> {
  const entries = Array.from(dt.items).map((i) => (i as DataTransferItem & { webkitGetAsEntry?: () => Entry | null }).webkitGetAsEntry?.()).filter(Boolean) as Entry[];
  if (entries.length === 1 && entries[0]!.isDirectory) {
    const items: PickedItem[] = []; await walk(entries[0]!, "", items);
    const root = entries[0]!.name;
    const stripped = items.map((i) => ({ ...i, path: i.path.slice(root.length + 1) }));
    return { kind: "dir", name: root, size: stripped.reduce((n, i) => n + i.file.size, 0), items: stripped };
  }
  return fromFileList(dt.files, false);
}

export async function readText(f: File) { return f.text(); }
export async function readBytes(f: File) { return new Uint8Array(await f.arrayBuffer()); }
