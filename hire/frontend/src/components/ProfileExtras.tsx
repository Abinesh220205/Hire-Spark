import { useMutation, useQuery } from "@tanstack/react-query";
import { ExternalLink, Heart, MessageCircle, Pencil, Plus, Star, Trash2, Wrench } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { MediaField, VideoPlayer } from "@/components/media";
import { Button, Card, ErrorBox, Input, Modal, Skeleton, cn } from "@/components/ui";
import { api, assetUrl, errMsg } from "@/lib/api";
import { ago } from "@/lib/format";

function FeaturedForm({ item, onClose, onDone }: { item?: any; onClose: () => void; onDone: () => void }) {
  const [f, setF] = useState<any>({ title: "", text: "", image_url: null, video_url: null, link_url: "", ...(item ?? {}) }); const [err, setErr] = useState("");
  const set = (k: string, v: any) => setF({ ...f, [k]: v });
  const save = useMutation({
    mutationFn: () => { const body = { title: f.title, text: f.text || null, image_url: f.image_url || null, video_url: f.video_url || null, link_url: f.link_url || null };
      return item ? api.put(`/users/me/featured_items/${item.id}`, body) : api.post("/users/me/featured_items", body); },
    onSuccess: () => { onClose(); onDone(); }, onError: (e) => setErr(errMsg(e)),
  });
  return (
    <Modal open onClose={onClose} title={item ? "Edit featured item" : "Add featured item"} wide>
      <form onSubmit={(e) => { e.preventDefault(); save.mutate(); }} className="space-y-3">
        <Input label="Title" required minLength={2} maxLength={120} value={f.title} onChange={(e) => set("title", e.target.value)} />
        <label className="block text-xs font-semibold">Text<textarea rows={4} maxLength={2000} value={f.text ?? ""} onChange={(e) => set("text", e.target.value)} className="mt-1.5 w-full rounded-xl bg-neutral-100 p-3 text-sm font-normal" placeholder="Describe your project, article or achievement" /></label>
        <div className="grid gap-3 sm:grid-cols-2"><MediaField kind="image" label="Photo" value={f.image_url} onChange={(u) => set("image_url", u)} /><MediaField kind="video" label="Video (MP4 / WebM, up to 40 MB)" value={f.video_url} onChange={(u) => set("video_url", u)} /></div>
        <Input label="Link (optional, https://)" value={f.link_url ?? ""} onChange={(e) => set("link_url", e.target.value)} />
        {err && <ErrorBox message={err} />}<Button type="submit" loading={save.isPending} className="w-full">Save</Button>
      </form>
    </Modal>
  );
}

/** LinkedIn-style "Featured": text + photo + video highlights. */
export function FeaturedSection({ items, mine, onDone }: { items: any[]; mine: boolean; onDone: () => void }) {
  const [modal, setModal] = useState<{ item?: any } | null>(null);
  const del = useMutation({ mutationFn: (id: number) => api.delete(`/users/me/featured_items/${id}`), onSuccess: onDone });
  if (!mine && !items.length) return null;
  return (
    <Card className="p-6">
      <div className="mb-4 flex items-center justify-between"><h2 className="flex items-center gap-2 font-semibold"><Star className="h-4 w-4 text-neutral-500" />Featured</h2>
        {mine && <Button size="sm" variant="outline" aria-label="Add featured" onClick={() => setModal({})}><Plus className="h-3.5 w-3.5" />Add</Button>}</div>
      {items.length ? <div className="grid gap-4 sm:grid-cols-2">{items.map((it) => (
        <div key={it.id} className="group overflow-hidden rounded-2xl border border-neutral-200">
          {it.video_url ? <VideoPlayer src={it.video_url} className="aspect-video rounded-none" /> : it.image_url ? <img src={assetUrl(it.image_url)} alt="" className="aspect-video w-full object-cover" /> : null}
          <div className="p-4"><div className="flex items-start gap-2"><p className="min-w-0 flex-1 font-semibold leading-snug">{it.title}</p>
            {mine && <div className="flex shrink-0 gap-1"><button aria-label="Edit featured item" onClick={() => setModal({ item: it })} className="rounded-full p-1.5 hover:bg-neutral-100"><Pencil className="h-3.5 w-3.5" /></button>
              <button aria-label="Delete featured item" onClick={() => confirm("Remove this featured item?") && del.mutate(it.id)} className="rounded-full p-1.5 text-red-600 hover:bg-red-50"><Trash2 className="h-3.5 w-3.5" /></button></div>}</div>
            {it.text && <p className="mt-1 whitespace-pre-line text-sm text-neutral-600">{it.text}</p>}
            {it.link_url && <a href={it.link_url} target="_blank" rel="noreferrer noopener" className="mt-2 inline-flex items-center gap-1 text-xs font-medium text-blue-700 underline"><ExternalLink className="h-3 w-3" />Open link</a>}</div>
        </div>))}</div> : <p className="text-sm text-neutral-500">Show your best work: add text, a photo or a video.</p>}
      {modal && <FeaturedForm key={modal.item?.id ?? "new"} item={modal.item} onClose={() => setModal(null)} onDone={onDone} />}
    </Card>
  );
}

function ServiceForm({ item, onClose, onDone }: { item?: any; onClose: () => void; onDone: () => void }) {
  const [f, setF] = useState<any>({ title: "", description: "", price_text: "", link_url: "", ...(item ?? {}) }); const [err, setErr] = useState("");
  const save = useMutation({
    mutationFn: () => { const body = { title: f.title, description: f.description || null, price_text: f.price_text || null, link_url: f.link_url || null };
      return item ? api.put(`/users/me/services/${item.id}`, body) : api.post("/users/me/services", body); },
    onSuccess: () => { onClose(); onDone(); }, onError: (e) => setErr(errMsg(e)),
  });
  return (
    <Modal open onClose={onClose} title={item ? "Edit service" : "Add service"}>
      <form onSubmit={(e) => { e.preventDefault(); save.mutate(); }} className="space-y-3">
        <Input label="Service" required minLength={2} maxLength={120} value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} placeholder="e.g. Backend API development" />
        <label className="block text-xs font-semibold">Description<textarea rows={4} maxLength={2000} value={f.description ?? ""} onChange={(e) => setF({ ...f, description: e.target.value })} className="mt-1.5 w-full rounded-xl bg-neutral-100 p-3 text-sm font-normal" /></label>
        <div className="grid gap-3 sm:grid-cols-2"><Input label="Price (optional)" maxLength={60} value={f.price_text ?? ""} onChange={(e) => setF({ ...f, price_text: e.target.value })} placeholder="From ₹5,000 / project" /><Input label="Link (optional)" value={f.link_url ?? ""} onChange={(e) => setF({ ...f, link_url: e.target.value })} /></div>
        {err && <ErrorBox message={err} />}<Button type="submit" loading={save.isPending} className="w-full">Save</Button>
      </form>
    </Modal>
  );
}

export function ServicesSection({ items, mine, onDone }: { items: any[]; mine: boolean; onDone: () => void }) {
  const [modal, setModal] = useState<{ item?: any } | null>(null);
  const del = useMutation({ mutationFn: (id: number) => api.delete(`/users/me/services/${id}`), onSuccess: onDone });
  if (!mine && !items.length) return null;
  return (
    <Card className="p-6">
      <div className="mb-4 flex items-center justify-between"><h2 className="flex items-center gap-2 font-semibold"><Wrench className="h-4 w-4 text-neutral-500" />Services</h2>
        {mine && <Button size="sm" variant="outline" aria-label="Add service" onClick={() => setModal({})}><Plus className="h-3.5 w-3.5" />Add</Button>}</div>
      {items.length ? <ul className="space-y-3">{items.map((s) => (
        <li key={s.id} className="flex items-start gap-3 rounded-2xl bg-neutral-50 p-4"><div className="min-w-0 flex-1"><p className="font-semibold">{s.title}</p>{s.description && <p className="mt-1 whitespace-pre-line text-sm text-neutral-600">{s.description}</p>}
          <div className="mt-2 flex flex-wrap items-center gap-3 text-xs">{s.price_text && <span className="rounded-full bg-white px-2.5 py-1 font-semibold">{s.price_text}</span>}{s.link_url && <a href={s.link_url} target="_blank" rel="noreferrer noopener" className="inline-flex items-center gap-1 text-blue-700 underline"><ExternalLink className="h-3 w-3" />Learn more</a>}</div></div>
          {mine && <div className="flex shrink-0 gap-1"><button aria-label="Edit service" onClick={() => setModal({ item: s })} className="rounded-full p-1.5 hover:bg-neutral-200"><Pencil className="h-3.5 w-3.5" /></button>
            <button aria-label="Delete service" onClick={() => confirm("Remove this service?") && del.mutate(s.id)} className="rounded-full p-1.5 text-red-600 hover:bg-red-50"><Trash2 className="h-3.5 w-3.5" /></button></div>}</li>))}</ul>
        : <p className="text-sm text-neutral-500">List what you offer: freelancing, mentoring, consulting…</p>}
      {modal && <ServiceForm key={modal.item?.id ?? "new"} item={modal.item} onClose={() => setModal(null)} onDone={onDone} />}
    </Card>
  );
}

/** Activity: the person's posts, comments and likes. */
export function ActivitySection({ userId }: { userId: number }) {
  const [kind, setKind] = useState<"posts" | "comments" | "likes">("posts");
  const q = useQuery({ queryKey: ["activity", userId, kind], queryFn: async () => (await api.get<{ items: any[]; limited: boolean }>(`/users/${userId}/activity`, { params: { kind } })).data });
  return (
    <Card className="p-6">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2"><h2 className="font-semibold">Activity</h2>
        <div className="flex gap-1 rounded-full bg-neutral-100 p-1 text-xs font-medium" role="tablist">{(["posts", "comments", "likes"] as const).map((k) => <button key={k} role="tab" aria-selected={kind === k} onClick={() => setKind(k)} className={cn("rounded-full px-3 py-1 capitalize", kind === k ? "bg-white shadow" : "text-neutral-600")}>{k}</button>)}</div></div>
      {q.isLoading ? <Skeleton className="h-20" /> : q.isError ? <ErrorBox message={errMsg(q.error)} /> : !q.data?.items.length ? <p className="text-sm text-neutral-500">No {kind} to show yet.</p> : (
        <ul className="divide-y divide-neutral-100">{q.data.items.map((it: any, i: number) => {
          const post = it.post; const content = it.type === "post" ? post.content : post.content;
          return (<li key={i} className="py-3 text-sm">
            {it.type === "comment" && <p className="mb-1 text-xs text-neutral-500">Commented: <span className="text-neutral-800">“{it.text}”</span></p>}
            {it.type === "like" && <p className="mb-1 flex items-center gap-1 text-xs text-neutral-500"><Heart className="h-3 w-3" />Liked a post</p>}
            <Link to={post.url} className="line-clamp-3 whitespace-pre-line hover:underline">{content}</Link>
            {it.type === "post" && <p className="mt-1 flex items-center gap-3 text-xs text-neutral-500"><span className="flex items-center gap-1"><Heart className="h-3 w-3" />{post.likes}</span><span className="flex items-center gap-1"><MessageCircle className="h-3 w-3" />{post.comments}</span><span>{ago(it.at)}</span></p>}
          </li>);
        })}</ul>)}
    </Card>
  );
}
