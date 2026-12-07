import { Download, Share2, ShieldCheck } from "lucide-react";
import { useEffect, useState } from "react";
import { Sheet, GhostButton, HoloButton } from "./parts";
import { canShareFile, downloadBlob, formatBytes, shareFile } from "@/lib/files";

export function ResultSheet({ result, title, note, onClose, again }: { result: { blob: Blob; name: string } | null; title: string; note?: string; onClose: () => void; again: string }) {
  const [share, setShare] = useState(false);
  useEffect(() => { if (result) setShare(canShareFile(result.blob, result.name)); }, [result]);
  return (
    <Sheet open={!!result} onClose={onClose} title={title}>
      {result && (
        <div className="space-y-4">
          <div className="flex items-center gap-3 rounded-[20px] border border-lime/30 bg-lime/5 p-4">
            <ShieldCheck className="shrink-0 text-lime" size={26} />
            <div className="min-w-0">
              <p className="truncate font-mono text-[13px]">{result.name}</p>
              <p className="font-mono text-[11px] text-mist">{formatBytes(result.blob.size)}</p>
            </div>
          </div>
          {note && <p className="text-[13px] text-mist">{note}</p>}
          <HoloButton onClick={() => downloadBlob(result.blob, result.name)}><Download size={18} />SAVE</HoloButton>
          <div className="flex gap-2">
            {share && <GhostButton className="flex-1" onClick={() => shareFile(result.blob, result.name)}><Share2 size={15} />Share</GhostButton>}
            <GhostButton className="flex-1" onClick={onClose}>{again}</GhostButton>
          </div>
        </div>
      )}
    </Sheet>
  );
}
