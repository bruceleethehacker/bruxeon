import { Download, Share2, ShieldCheck } from "lucide-react";
import { useEffect, useState } from "react";
import { Sheet, GhostButton, HoloButton } from "./parts";
import { toast } from "sonner";
import { canShareFile, formatBytes, saveBlob, shareFile } from "@/lib/files";

export function ResultSheet({ result, title, note, onClose, again }: { result: { blob: Blob; name: string } | null; title: string; note?: string; onClose: () => void; again: string }) {
  const [share, setShare] = useState(false);
  const [saving, setSaving] = useState(false);
  useEffect(() => { if (result) { setShare(canShareFile(result.blob, result.name)); setSaving(false); } }, [result]);

  const save = async () => {
    if (!result || saving) return;
    setSaving(true);
    try {
      const method = await saveBlob(result.blob, result.name);
      toast.success(method === "native" ? "Choose where to save your encrypted file." : "Your download has started.");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Could not save the file. Please try again.");
    } finally { setSaving(false); }
  };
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
          <HoloButton onClick={save} busy={saving} disabled={saving}><Download size={18} />{saving ? "PREPARING" : "SAVE"}</HoloButton>
          <div className="flex gap-2">
            {share && <GhostButton className="flex-1" onClick={() => shareFile(result.blob, result.name)}><Share2 size={15} />Share</GhostButton>}
            <GhostButton className="flex-1" onClick={onClose}>{again}</GhostButton>
          </div>
        </div>
      )}
    </Sheet>
  );
}
