import { Film, ImagePlus, Loader2, X } from "lucide-react";
import { useState } from "react";
import { api, assetUrl, errMsg } from "@/lib/api";
import { cn } from "@/components/ui";

const ENDPOINT = { admin: { video: "/admin/media/video", image: "/admin/media/image" }, user: { video: "/posts/video", image: "/posts/image" } };

/** Upload (or paste a link to) one image or video and report the stored URL. `admin` uses the admin-only endpoints (bigger videos). */
export function MediaField({ label, kind, value, onChange, admin = false, className }: { label: string; kind: "video" | "image"; value?: string | null; onChange: (url: string | null) => void; admin?: boolean; className?: string }) {
  const [busy, setBusy] = useState(false); const [err, setErr] = useState("");
  const pick = async (f: File) => {
    setBusy(true); setErr("");
    try { const fd = new FormData(); fd.append("file", f); onChange((await api.post(ENDPOINT[admin ? "admin" : "user"][kind], fd)).data.url); }
    catch (e) { setErr(errMsg(e)); } finally { setBusy(false); }
  };
  return (
    <div className={cn("space-y-1.5", className)}>
      <span className="block text-xs font-semibold text-neutral-800">{label}</span>
      {value && (kind === "video" ? <video src={assetUrl(value)} controls preload="metadata" className="max-h-44 w-full rounded-xl bg-black" /> : <img src={assetUrl(value)} alt="" className="max-h-40 rounded-xl object-cover" />)}
      <div className="flex flex-wrap items-center gap-2">
        <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-full bg-neutral-100 px-4 py-2 text-xs font-semibold hover:bg-neutral-200">
          {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : kind === "video" ? <Film className="h-4 w-4" /> : <ImagePlus className="h-4 w-4" />}
          {value ? `Replace ${kind}` : `Upload ${kind}`}
          <input hidden type="file" accept={kind === "video" ? "video/mp4,video/webm" : "image/png,image/jpeg,image/webp"} onChange={(e) => { const f = e.target.files?.[0]; if (f) pick(f); e.target.value = ""; }} />
        </label>
        {value && <button type="button" onClick={() => onChange(null)} className="inline-flex items-center gap-1 rounded-full px-3 py-2 text-xs text-red-600 hover:bg-red-50"><X className="h-3.5 w-3.5" />Remove</button>}
      </div>
      {err && <p role="alert" className="text-xs text-red-600">{err}</p>}
    </div>
  );
}

/** Plays an uploaded or external video file. */
export const VideoPlayer = ({ src, className }: { src: string; className?: string }) => <video src={assetUrl(src)} controls preload="metadata" playsInline className={cn("w-full rounded-2xl bg-black", className)} />;
