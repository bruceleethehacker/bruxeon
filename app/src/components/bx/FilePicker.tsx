import { useRef, useState, type ReactNode } from "react";
import { FileIcon, FolderOpen } from "lucide-react";
import { fromDrop, fromFileList, type Picked } from "@/lib/files";
import { Sheet } from "./parts";
import { cn } from "@/lib/utils";

/** Wraps the lattice: tap to pick (file or folder), or drop onto it. */
export function DropTarget({ children, onPick, allowFolder = true, accept, disabled, label }: {
  children: ReactNode; onPick: (p: Picked) => void; allowFolder?: boolean; accept?: string; disabled?: boolean; label: string;
}) {
  const fileRef = useRef<HTMLInputElement>(null);
  const dirRef = useRef<HTMLInputElement>(null);
  const [choose, setChoose] = useState(false);
  const [over, setOver] = useState(false);
  const open = () => { if (disabled) return; if (allowFolder) setChoose(true); else fileRef.current?.click(); };
  return (
    <>
      <div role="button" tabIndex={0} aria-label={label} aria-disabled={disabled}
        onClick={open} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(); } }}
        onDragOver={(e) => { e.preventDefault(); if (!disabled) setOver(true); }} onDragLeave={() => setOver(false)}
        onDrop={async (e) => { e.preventDefault(); setOver(false); if (disabled) return; const p = await fromDrop(e.dataTransfer); if (p) onPick(allowFolder ? p : p.kind === "file" ? p : { ...p, kind: "file", items: p.items.slice(0, 1), name: p.items[0]!.file.name, size: p.items[0]!.file.size }); }}
        className={cn("block cursor-pointer rounded-full outline-none transition-transform", over && "scale-[1.04]", disabled && "cursor-default")}>
        {children}
      </div>
      <input ref={fileRef} type="file" hidden accept={accept} onChange={(e) => { const p = e.target.files && fromFileList(e.target.files, false); e.target.value = ""; if (p) onPick(p); }} />
      <input ref={dirRef} type="file" hidden {...({ webkitdirectory: "", directory: "" } as object)} multiple onChange={(e) => { const p = e.target.files && fromFileList(e.target.files, true); e.target.value = ""; if (p) onPick(p); }} />
      <Sheet open={choose} onClose={() => setChoose(false)} title="Choose what to encrypt">
        <div className="grid grid-cols-2 gap-3">
          {[{ icon: <FileIcon size={22} />, t: "A file", d: "Any type, any size", f: () => fileRef.current?.click() },
            { icon: <FolderOpen size={22} />, t: "A folder", d: "Packed with everything inside", f: () => dirRef.current?.click() }].map((o) => (
            <button key={o.t} onClick={() => { setChoose(false); o.f(); }} className="rounded-[20px] border border-line bg-ink/50 p-4 text-left transition-colors hover:border-cyan/60">
              <span className="text-cyan">{o.icon}</span>
              <span className="mt-3 block font-medium">{o.t}</span>
              <span className="block text-[12px] text-mist">{o.d}</span>
            </button>
          ))}
        </div>
      </Sheet>
    </>
  );
}
