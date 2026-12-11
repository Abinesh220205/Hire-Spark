import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BadgeCheck, Bookmark, Heart, Link2, MessageCircle, Repeat2, Send, Share2, Sparkles, UserCheck, UserPlus } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Avatar, Button, Card, Modal, cn } from "@/components/ui";
import { api, assetUrl, errMsg } from "@/lib/api";
import { ago } from "@/lib/format";

const ALL_KEYS = ["posts", "network", "suggestions", "following", "profile", "people", "company", "companies", "saved"];
export const useRefresh = () => { const qc = useQueryClient(); return () => ALL_KEYS.forEach((k) => qc.invalidateQueries({ queryKey: [k] })); };

export function FollowBtn({ userId, following }: { userId: number; following: boolean }) {
  const refresh = useRefresh();
  const m = useMutation({ mutationFn: () => (following ? api.delete(`/follow/${userId}`) : api.post(`/follow/${userId}`)), onSuccess: refresh });
  return <Button size="sm" variant={following ? "outline" : "black"} aria-pressed={following} loading={m.isPending} onClick={() => m.mutate()}>{following ? "Following" : "Follow"}</Button>;
}

/** Connect button that understands the current relationship: connect / pending / accept / connected. */
export function ConnectBtn({ userId, status }: { userId: number; status: string }) {
  const refresh = useRefresh();
  const send = useMutation({ mutationFn: () => api.post(`/connections/${userId}`), onSuccess: refresh });
  const accept = useMutation({ mutationFn: (a: boolean) => api.patch(`/connections/${userId}`, null, { params: { accept: a } }), onSuccess: refresh });
  const remove = useMutation({ mutationFn: () => api.delete(`/connections/${userId}`), onSuccess: refresh });
  if (status === "self") return null;
  if (status === "connected") return <Button size="sm" variant="outline" loading={remove.isPending} onClick={() => confirm("Remove this connection?") && remove.mutate()}><UserCheck className="h-3.5 w-3.5" /> Connected</Button>;
  if (status === "pending_out") return <Button size="sm" variant="outline" loading={remove.isPending} onClick={() => remove.mutate()} title="Withdraw request">Pending</Button>;
  if (status === "pending_in") return <span className="flex gap-1"><Button size="sm" loading={accept.isPending} onClick={() => accept.mutate(true)}>Accept</Button><Button size="sm" variant="ghost" onClick={() => accept.mutate(false)}>Ignore</Button></span>;
  return <Button size="sm" variant="outline" loading={send.isPending} onClick={() => send.mutate()}><UserPlus className="h-3.5 w-3.5" /> Connect</Button>;
}

export function MessageBtn({ userId, status }: { userId: number; status?: string }) {
  const nav = useNavigate();
  return <Button size="sm" variant="outline" onClick={() => nav(`/messages?user=${userId}`)} title={status && status !== "connected" ? "Messages may be limited to connections" : "Send a message"}><MessageCircle className="h-3.5 w-3.5" /> Message</Button>;
}

export function Badges({ list, max = 4 }: { list?: { code: string; label: string; color: string; description?: string }[]; max?: number }) {
  if (!list?.length) return null;
  return <span className="inline-flex flex-wrap gap-1">{list.slice(0, max).map((b) => (
    <span key={b.code} title={b.description} className="inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-semibold" style={{ background: b.color + "22", color: b.color }}>
      <BadgeCheck className="h-3 w-3" />{b.label}</span>))}</span>;
}

export function PersonRow({ p, compact }: { p: any; compact?: boolean }) {
  return (
    <div className="flex items-center gap-3 rounded-2xl bg-white p-3 shadow-card">
      <Avatar name={p.full_name} url={p.avatar_url} size={compact ? 40 : 52} />
      <div className="min-w-0 flex-1">
        <Link to={`/profile/${p.user_id}`} className="flex items-center gap-1.5 truncate text-sm font-semibold hover:underline">{p.full_name}
          {p.featured && <span className="inline-flex items-center gap-0.5 rounded-full bg-amber-100 px-1.5 py-0.5 text-[9px] font-bold text-amber-800"><Sparkles className="h-2.5 w-2.5" />Featured</span>}</Link>
        <p className="truncate text-xs text-neutral-500">{p.headline ?? (p.role === "recruiter" ? "Recruiter" : "Hire Spark member")}{p.company && ` · ${p.company.name}`}</p>
        {p.open_to_work && <span className="mt-0.5 inline-block rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-medium text-emerald-700">Open to work</span>}
      </div>
      <div className="flex shrink-0 flex-wrap justify-end gap-1.5">
        <ConnectBtn userId={p.user_id} status={p.connection_status} />
        {!compact && <FollowBtn userId={p.user_id} following={p.following} />}
        {p.connection_status === "connected" && <MessageBtn userId={p.user_id} status={p.connection_status} />}
      </div>
    </div>
  );
}

export function CompanyRow({ c }: { c: any }) {
  const refresh = useRefresh();
  const f = useMutation({ mutationFn: () => (c.following ? api.delete(`/companies/${c.id}/follow`) : api.post(`/companies/${c.id}/follow`)), onSuccess: refresh });
  return (
    <div className="flex items-center gap-3 rounded-2xl bg-white p-3 shadow-card">
      {c.logo_url ? <img src={assetUrl(c.logo_url)} alt="" className="h-12 w-12 rounded-xl object-cover" /> :
        <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl text-sm font-bold text-white" style={{ background: c.logo_color ?? "#334155" }}>{c.name.slice(0, 2).toUpperCase()}</span>}
      <div className="min-w-0 flex-1">
        <Link to={`/companies/${c.id}`} className="block truncate text-sm font-semibold hover:underline">{c.name}</Link>
        <p className="truncate text-xs text-neutral-500">{c.industry ?? "Company"} · {c.followers} followers · {c.open_jobs} open jobs</p>
        <Badges list={c.badges} max={3} />
      </div>
      <Button size="sm" variant={c.following ? "outline" : "black"} loading={f.isPending} onClick={() => f.mutate()}>{c.following ? "Following" : "Follow"}</Button>
    </div>
  );
}

export function ShareModal({ post, open, onClose }: { post: any; open: boolean; onClose: () => void }) {
  const [users, setUsers] = useState<number[]>([]);
  const [groups, setGroups] = useState<number[]>([]);
  const [note, setNote] = useState("");
  const [msg, setMsg] = useState("");
  const conns = useQuery({ queryKey: ["network"], enabled: open, queryFn: async () => (await api.get("/network")).data });
  const grp = useQuery({ queryKey: ["groups"], enabled: open, queryFn: async () => (await api.get<any[]>("/groups")).data });
  const url = `${location.origin}/network?post=${post.id}`;
  const send = useMutation({ mutationFn: () => api.post(`/posts/${post.id}/share`, { user_ids: users, group_ids: groups, note: note || undefined }),
    onSuccess: () => { setMsg("Shared!"); setUsers([]); setGroups([]); setTimeout(onClose, 700); }, onError: (e) => setMsg(errMsg(e)) });
  const toggle = (arr: number[], set: (v: number[]) => void, id: number) => set(arr.includes(id) ? arr.filter((x) => x !== id) : [...arr, id]);
  return (
    <Modal open={open} onClose={onClose} title="Share this post">
      <button onClick={() => { navigator.clipboard?.writeText(url); setMsg("Link copied"); }} className="mb-4 flex w-full items-center gap-2 rounded-xl bg-neutral-100 px-3 py-2.5 text-left text-xs hover:bg-neutral-200"><Link2 className="h-4 w-4" /><span className="truncate">{url}</span><b className="ml-auto">Copy</b></button>
      <p className="mb-2 text-xs font-semibold">Send to connections</p>
      <div className="mb-3 max-h-40 space-y-1 overflow-y-auto">{conns.data?.connections.map((c: any) => (
        <label key={c.user_id} className="flex cursor-pointer items-center gap-2 rounded-xl px-2 py-1.5 text-sm hover:bg-neutral-50"><input type="checkbox" checked={users.includes(c.user_id)} onChange={() => toggle(users, setUsers, c.user_id)} /><Avatar name={c.full_name} url={c.avatar_url} size={28} />{c.full_name}</label>))}
        {!conns.data?.connections.length && <p className="text-xs text-neutral-500">No connections yet.</p>}</div>
      {!!grp.data?.length && <><p className="mb-2 text-xs font-semibold">Send to groups</p><div className="mb-3 space-y-1">{grp.data.map((g) => (
        <label key={g.id} className="flex cursor-pointer items-center gap-2 rounded-xl px-2 py-1.5 text-sm hover:bg-neutral-50"><input type="checkbox" checked={groups.includes(g.id)} onChange={() => toggle(groups, setGroups, g.id)} />{g.name}</label>))}</div></>}
      <input value={note} onChange={(e) => setNote(e.target.value)} maxLength={500} placeholder="Add a note (optional)" aria-label="Note" className="mb-3 w-full rounded-xl bg-neutral-100 px-3.5 py-2.5 text-sm" />
      {msg && <p role="status" className="mb-2 text-xs text-neutral-600">{msg}</p>}
      <Button className="w-full" disabled={!users.length && !groups.length} loading={send.isPending} onClick={() => send.mutate()}><Send className="h-4 w-4" /> Send</Button>
    </Modal>
  );
}

const TAG_RE = /(?<![\w&])(#[A-Za-z][A-Za-z0-9_]{1,29})/g;
function RichText({ text, onTag }: { text: string; onTag: (t: string) => void }) {
  return <>{text.split(TAG_RE).map((part, i) => part.startsWith("#") && i % 2 === 1
    ? <button key={i} type="button" onClick={() => onTag(part.slice(1).toLowerCase())} className="font-medium text-blue-700 hover:underline">{part}</button> : part)}</>;
}

export function PostCard({ p, onTag, myId, highlight }: { p: any; onTag: (t: string) => void; myId: number; highlight?: boolean }) {
  const refresh = useRefresh();
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [share, setShare] = useState(false);
  const [text, setText] = useState("");
  const like = useMutation({ mutationFn: () => api.post(`/posts/${p.id}/like`), onSuccess: refresh });
  const repost = useMutation({ mutationFn: () => api.post(`/posts/${p.id}/repost`), onSuccess: refresh });
  const save = useMutation({ mutationFn: () => api.post(`/posts/${p.id}/save`), onSuccess: refresh });
  const comments = useQuery({ queryKey: ["comments", p.id], enabled: open, queryFn: async () => (await api.get(`/posts/${p.id}/comments`)).data });
  const add = useMutation({ mutationFn: () => api.post(`/posts/${p.id}/comments`, { content: text }), onSuccess: () => { setText(""); refresh(); qc.invalidateQueries({ queryKey: ["comments", p.id] }); } });
  const body = p.repost_of ?? p;
  return (
    <Card id={`post-${p.id}`} className={cn("p-5", highlight && "ring-2 ring-blue-500")}>
      {p.repost_of && <p className="mb-2 flex items-center gap-1.5 text-xs text-neutral-500"><Repeat2 className="h-3.5 w-3.5" /> {p.author.full_name} reposted</p>}
      <div className="flex items-start gap-3"><Avatar name={body.author.full_name} url={body.author.avatar_url} />
        <div className="min-w-0 flex-1"><Link to={`/profile/${body.author.id}`} className="font-semibold hover:underline">{body.author.full_name}</Link>
          <p className="text-xs text-neutral-500">{body.author.headline ?? "Hire Spark member"} · {ago(body.created_at)}</p></div>
        {body.author.id !== myId && <FollowBtn userId={body.author.id} following={!!body.author.following} />}</div>
      <p className="mt-3 whitespace-pre-line text-sm leading-relaxed"><RichText text={body.content} onTag={onTag} /></p>
      {body.video_url && <video src={assetUrl(body.video_url)} controls preload="metadata" className="mt-3 max-h-96 w-full rounded-2xl bg-black" aria-label="Post video" />}
      {body.image_url && <img src={assetUrl(body.image_url)} alt="Post attachment" loading="lazy" className="mt-3 max-h-80 w-full rounded-2xl object-cover" />}
      {body.link_url && <a href={body.link_url} target="_blank" rel="noreferrer noopener nofollow" className="mt-3 block truncate rounded-xl bg-neutral-50 p-3 text-xs text-blue-700 underline">{body.link_url}</a>}
      <div className="mt-4 flex flex-wrap gap-1 border-t border-neutral-100 pt-3 text-xs text-neutral-600">
        <button onClick={() => like.mutate()} aria-pressed={p.liked} className={cn("flex items-center gap-1.5 rounded-full px-3 py-1.5 hover:bg-neutral-100", p.liked && "text-red-600")}><Heart className={cn("h-4 w-4", p.liked && "fill-current")} />{p.likes}</button>
        <button onClick={() => setOpen(!open)} className="flex items-center gap-1.5 rounded-full px-3 py-1.5 hover:bg-neutral-100"><MessageCircle className="h-4 w-4" />{p.comments}</button>
        <button onClick={() => repost.mutate()} className="flex items-center gap-1.5 rounded-full px-3 py-1.5 hover:bg-neutral-100"><Repeat2 className="h-4 w-4" />{p.reposts}</button>
        <button onClick={() => setShare(true)} className="flex items-center gap-1.5 rounded-full px-3 py-1.5 hover:bg-neutral-100"><Share2 className="h-4 w-4" />Share</button>
        <button onClick={() => save.mutate()} aria-pressed={!!p.saved} className={cn("ml-auto flex items-center gap-1.5 rounded-full px-3 py-1.5 hover:bg-neutral-100", p.saved && "text-blue-700")}><Bookmark className={cn("h-4 w-4", p.saved && "fill-current")} />{p.saved ? "Saved" : "Save"}</button>
      </div>
      {open && (<div className="mt-3 space-y-2">
        {comments.data?.map((c: any) => <p key={c.id} className="rounded-xl bg-neutral-50 px-3 py-2 text-xs"><b>{c.author.full_name}</b> {c.content}</p>)}
        <form onSubmit={(e) => { e.preventDefault(); text.trim() && add.mutate(); }} className="flex gap-2"><input value={text} onChange={(e) => setText(e.target.value)} aria-label="Write a comment" placeholder="Add a comment…" className="flex-1 rounded-full bg-neutral-100 px-4 py-2 text-xs" />
          <Button size="sm" type="submit" aria-label="Send comment"><Send className="h-3.5 w-3.5" /></Button></form></div>)}
      <ShareModal post={p} open={share} onClose={() => setShare(false)} />
    </Card>
  );
}

/** A platform ad (created by the admin). Impressions are counted by GET /ads; clicks by POST /ads/{id}/click. */
export function AdCard({ ad, slim }: { ad: any; slim?: boolean }) {
  const click = () => { if (ad.id) api.post(`/ads/${ad.id}/click`).catch(() => undefined); };
  const external = /^https?:/.test(ad.link_url ?? "");
  const media = ad.video_url && !slim
    ? <video src={assetUrl(ad.video_url)} poster={assetUrl(ad.image_url)} controls muted playsInline loop preload="metadata" aria-label={`Video ad: ${ad.title}`} className="mb-3 aspect-video w-full rounded-2xl bg-black object-cover" />
    : ad.image_url && !slim ? <img src={assetUrl(ad.image_url)} alt="" className="mb-3 h-32 w-full rounded-2xl object-cover" /> : null;
  const text = (<>
    <p className="pr-8 font-semibold leading-snug">{ad.title}</p>
    {ad.body && <p className="mt-1 text-xs text-white/80">{ad.body}</p>}
    <span className="mt-3 inline-block rounded-full bg-white px-4 py-1.5 text-xs font-semibold text-neutral-900">{ad.cta}</span></>);
  const frame = (children: React.ReactNode) => (
    <div className="relative overflow-hidden rounded-3xl p-5 text-white shadow-card" style={{ background: `linear-gradient(135deg, ${ad.accent ?? "#4F46E5"}, #0f172a)` }}>
      <span className="absolute right-3 top-3 z-10 rounded-full bg-white/20 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide">Ad</span>{children}</div>);
  const link = (children: React.ReactNode) => !ad.link_url ? <>{children}</> : external ? <a href={ad.link_url} target="_blank" rel="noreferrer noopener sponsored" onClick={click}>{children}</a> : <Link to={ad.link_url} onClick={click}>{children}</Link>;
  // a video must stay clickable on its own (play / pause), so only the text block is the link for video ads
  return frame(ad.video_url && !slim ? <>{media}{link(<div>{text}</div>)}</> : link(<div>{media}{text}</div>));
}

export function useAds(placement: "feed" | "sidebar", limit = placement === "feed" ? 6 : 2) {
  return useQuery({ queryKey: ["ads", placement, limit], staleTime: 60000, queryFn: async () => (await api.get<any[]>("/ads", { params: { placement, limit } })).data });
}
export { errMsg };
