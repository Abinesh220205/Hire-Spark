import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2, Video } from "lucide-react";
import { useState } from "react";
import { MediaField } from "@/components/media";
import { Badge, Button, Card, ErrorBox, Input, Modal } from "@/components/ui";
import { api, errMsg } from "@/lib/api";

const blank = { title: "", category: "General", summary: "", body: "", video_url: null as string | null, thumbnail_url: null as string | null, is_premium: false, is_published: true };

function GuideForm({ guide, onClose }: { guide?: any; onClose: () => void }) {
  const qc = useQueryClient();
  const [f, setF] = useState<any>(guide ? { ...blank, ...guide } : blank); const [err, setErr] = useState("");
  const set = (k: string, v: any) => setF({ ...f, [k]: v });
  const save = useMutation({
    mutationFn: () => { const body = { title: f.title, category: f.category, summary: f.summary || null, body: f.body || null, video_url: f.video_url || null, thumbnail_url: f.thumbnail_url || null, is_premium: f.is_premium, is_published: f.is_published };
      return guide ? api.put(`/admin/career/guides/${guide.id}`, body) : api.post("/admin/career/guides", body); },
    onSuccess: () => { ["admin-guides", "guides"].forEach((k) => qc.invalidateQueries({ queryKey: [k] })); onClose(); }, onError: (e) => setErr(errMsg(e)),
  });
  return (
    <Modal open onClose={onClose} title={guide ? "Edit guide" : "New career guide"} wide>
      <form onSubmit={(e) => { e.preventDefault(); save.mutate(); }} className="space-y-3">
        <Input label="Title" required minLength={3} value={f.title} onChange={(e) => set("title", e.target.value)} />
        <div className="grid gap-3 sm:grid-cols-2"><Input label="Category" required value={f.category} onChange={(e) => set("category", e.target.value)} /><Input label="Short summary" maxLength={300} value={f.summary ?? ""} onChange={(e) => set("summary", e.target.value)} /></div>
        <label className="block text-xs font-semibold">Guide text<textarea rows={8} value={f.body ?? ""} onChange={(e) => set("body", e.target.value)} className="mt-1.5 w-full rounded-xl bg-neutral-100 p-3 text-sm font-normal" /></label>
        <div className="grid gap-3 sm:grid-cols-2"><MediaField admin kind="video" label="Guidance video" value={f.video_url} onChange={(u) => set("video_url", u)} /><MediaField admin kind="image" label="Thumbnail" value={f.thumbnail_url} onChange={(u) => set("thumbnail_url", u)} /></div>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.is_premium} onChange={(e) => set("is_premium", e.target.checked)} />Premium: only students who bought Career Pro can open it</label>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.is_published} onChange={(e) => set("is_published", e.target.checked)} />Published</label>
        {err && <ErrorBox message={err} />}<Button type="submit" loading={save.isPending} className="w-full">Save guide</Button>
      </form>
    </Modal>
  );
}

/** Admin tab: write and film every career-guidance article. */
export function GuidesTab() {
  const qc = useQueryClient();
  const list = useQuery({ queryKey: ["admin-guides"], queryFn: async () => (await api.get<any[]>("/admin/career/guides")).data });
  const [edit, setEdit] = useState<any>(null); const [creating, setCreating] = useState(false);
  const del = useMutation({ mutationFn: (id: number) => api.delete(`/admin/career/guides/${id}`), onSuccess: () => { qc.invalidateQueries({ queryKey: ["admin-guides"] }); qc.invalidateQueries({ queryKey: ["guides"] }); } });
  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between"><p className="text-sm text-neutral-600">Career guidance shown to students: your text and videos.</p><Button onClick={() => setCreating(true)}><Plus className="h-4 w-4" />New guide</Button></div>
      {list.data?.map((g) => (
        <Card key={g.id} className="flex flex-wrap items-center gap-3 p-4"><div className="min-w-0 flex-1"><p className="font-medium">{g.title}</p><p className="text-xs text-neutral-500">{g.category}{g.has_video && <span className="ml-2 inline-flex items-center gap-1"><Video className="h-3 w-3" />video</span>}</p></div>
          {g.is_premium && <Badge tone="amber">Premium</Badge>}{!g.is_published && <Badge>Draft</Badge>}
          <Button size="sm" variant="outline" onClick={() => setEdit(g)}>Edit</Button><Button size="sm" variant="ghost" className="text-red-600" aria-label="Delete guide" onClick={() => confirm("Delete this guide?") && del.mutate(g.id)}><Trash2 className="h-3.5 w-3.5" /></Button></Card>))}
      {list.data && !list.data.length && <Card className="p-8 text-center text-sm text-neutral-500">No guides yet. Create the first one.</Card>}
      {(creating || edit) && <GuideForm guide={edit ?? undefined} onClose={() => { setCreating(false); setEdit(null); }} />}
    </div>
  );
}
