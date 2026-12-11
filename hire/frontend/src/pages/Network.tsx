import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bookmark, Building2, Clapperboard, Flame, Hash, ImagePlus, Newspaper, Search, UserPlus, Users, Video, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { CompanyLogo } from "@/components/JobCard";
import { AdCard, CompanyRow, FollowBtn, ConnectBtn, PersonRow, PostCard, useAds } from "@/components/social";
import { Avatar, Button, Card, Empty, ErrorBox, Skeleton, cn } from "@/components/ui";
import { Job, api, assetUrl, errMsg } from "@/lib/api";
import { useAuth } from "@/lib/auth";

type Tab = "feed" | "videos" | "saved" | "connections" | "requests" | "followers" | "following" | "companies" | "search";
const TABS: [Tab, string, any][] = [["feed", "Feed", Newspaper], ["videos", "Videos", Clapperboard], ["saved", "Saved", Bookmark], ["connections", "Connections", Users],
  ["requests", "Requests", UserPlus], ["followers", "Followers", Users], ["following", "Following", Users], ["companies", "Companies", Building2]];

function Composer() {
  const qc = useQueryClient();
  const [text, setText] = useState(""); const [link, setLink] = useState(""); const [err, setErr] = useState("");
  const [image, setImage] = useState<string | null>(null); const [video, setVideo] = useState<string | null>(null);
  const vidRef = useRef<HTMLInputElement>(null); const imgRef = useRef<HTMLInputElement>(null);
  const post = useMutation({ mutationFn: () => api.post("/posts", { content: text, link_url: link || undefined, image_url: image || undefined, video_url: video || undefined }),
    onSuccess: () => { setText(""); setLink(""); setImage(null); setVideo(null); setErr(""); qc.invalidateQueries({ queryKey: ["posts"] }); }, onError: (e) => setErr(errMsg(e)) });
  const upload = (kind: "video" | "image", set: (u: string) => void) => useMutation({
    mutationFn: async (f: File) => { const fd = new FormData(); fd.append("file", f); return (await api.post(`/posts/${kind}`, fd)).data.url as string; },
    onSuccess: (u) => { set(u); setErr(""); }, onError: (e) => setErr(errMsg(e)) });
  const pickVideo = upload("video", setVideo); const pickImage = upload("image", setImage);
  return (
    <Card className="p-5"><label className="sr-only" htmlFor="newpost">Create a post</label>
      <textarea id="newpost" value={text} onChange={(e) => setText(e.target.value)} maxLength={3000} rows={3} placeholder="Share an update, a lesson or a job opportunity…" className="w-full resize-none rounded-2xl bg-neutral-100 p-4 text-sm" />
      {image && <div className="relative mt-3"><img src={assetUrl(image)} alt="Attached preview" className="max-h-56 w-full rounded-2xl object-cover" /><button type="button" onClick={() => setImage(null)} className="absolute right-2 top-2 rounded-full bg-black/70 px-2.5 py-1 text-xs text-white">Remove</button></div>}
      {video && <div className="relative mt-3"><video src={assetUrl(video)} controls className="max-h-56 w-full rounded-2xl bg-black" aria-label="Attached video preview" /><button type="button" onClick={() => setVideo(null)} className="absolute right-2 top-2 rounded-full bg-black/70 px-2.5 py-1 text-xs text-white">Remove</button></div>}
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <input ref={vidRef} hidden type="file" accept="video/mp4,video/webm" onChange={(e) => e.target.files?.[0] && pickVideo.mutate(e.target.files[0])} />
        <input ref={imgRef} hidden type="file" accept="image/png,image/jpeg,image/webp,image/gif" onChange={(e) => e.target.files?.[0] && pickImage.mutate(e.target.files[0])} />
        <Button type="button" variant="outline" size="sm" loading={pickImage.isPending} onClick={() => imgRef.current?.click()} aria-label="Attach image"><ImagePlus className="h-4 w-4" /> Photo</Button>
        <Button type="button" variant="outline" size="sm" loading={pickVideo.isPending} onClick={() => vidRef.current?.click()} aria-label="Attach video"><Video className="h-4 w-4" /> Video</Button>
        <input value={link} onChange={(e) => setLink(e.target.value)} aria-label="Link (optional)" placeholder="Link (optional, https://…)" className="min-w-0 flex-1 rounded-full bg-neutral-100 px-4 py-2 text-xs" />
        <Button loading={post.isPending} disabled={!text.trim()} onClick={() => post.mutate()}>Post</Button></div>
      {err && <p role="alert" className="mt-2 text-xs text-red-600">{err}</p>}</Card>
  );
}

function FeedList({ me, scope, media, tag, setTag, saved, focus }: { me: any; scope: string; media?: string; tag: string | null; setTag: (t: string | null) => void; saved?: boolean; focus?: number }) {
  const ads = useAds("feed");
  const posts = useQuery({ queryKey: ["posts", scope, media, tag, saved], queryFn: async () => (saved ? (await api.get<any[]>("/posts/saved/me")).data : (await api.get<any[]>("/posts", { params: { scope, tag: tag ?? undefined, media } })).data) });
  useEffect(() => { if (focus && posts.data) document.getElementById(`post-${focus}`)?.scrollIntoView({ block: "center" }); }, [focus, posts.data]);
  if (posts.isLoading) return <>{[0, 1].map((i) => <Skeleton key={i} className="h-40" />)}</>;
  if (posts.isError) return <ErrorBox message={errMsg(posts.error)} onRetry={() => posts.refetch()} />;
  if (!posts.data?.length) return <Empty title={saved ? "No saved posts" : media === "video" ? "No videos yet" : "Nothing here yet"} hint={saved ? "Tap Save on any post to keep it here." : media === "video" ? "Videos shared by your network appear here." : "Be the first to share something with the community."} />;
  return <>{posts.data.map((p, i) => (<div key={p.id} className="space-y-4"><PostCard p={p} onTag={setTag} myId={me.id} highlight={focus === p.id} />{i % 3 === 2 && ads.data?.length ? <AdCard ad={ads.data[Math.floor(i / 3) % ads.data.length]} /> : null}</div>))}</>;
}

export default function Network() {
  const { me } = useAuth();
  const [sp, setSp] = useSearchParams();
  const tab = (sp.get("tab") as Tab) || "feed";
  const [q, setQ] = useState(sp.get("q") ?? "");
  const [scope, setScope] = useState<"all" | "following">("all");
  const [tag, setTag] = useState<string | null>(null);
  const [debounced, setDebounced] = useState(q);
  useEffect(() => { const t = setTimeout(() => setDebounced(q.trim()), 300); return () => clearTimeout(t); }, [q]);
  const setTab = (t: Tab) => { const n = new URLSearchParams(sp); n.set("tab", t); n.delete("post"); setSp(n, { replace: true }); };
  const net = useQuery({ queryKey: ["network"], queryFn: async () => (await api.get("/network")).data });
  const search = useQuery({ queryKey: ["people", debounced], enabled: debounced.length > 0, queryFn: async () => (await api.get("/search", { params: { q: debounced } })).data });
  const trending = useQuery({ queryKey: ["trending"], queryFn: async () => (await api.get<{ topics: { tag: string; posts: number }[]; discussions: any[] }>("/trending")).data });
  const sugg = useQuery({ queryKey: ["suggestions"], queryFn: async () => (await api.get<any[]>("/connections/suggestions")).data });
  const recs = useQuery({ queryKey: ["recommended"], enabled: me?.role === "job_seeker", queryFn: async () => (await api.get<(Job & { match_pct: number })[]>("/jobs/recommended/me", { params: { limit: 4 } })).data });
  const side = useAds("sidebar");
  if (!me) return null;
  const counts = net.data?.counts ?? {};
  const searching = debounced.length > 0;
  const list = (rows?: any[], empty = "Nobody here yet.") => !rows?.length ? <Empty title={empty} /> : <div className="space-y-2.5">{rows.map((r) => <PersonRow key={r.user_id} p={r} />)}</div>;
  const badge: Partial<Record<Tab, number>> = { connections: counts.connections, requests: counts.requests, followers: counts.followers, following: counts.following, companies: counts.companies };
  return (
    <div className="grid gap-5 pt-6 lg:grid-cols-[250px_1fr_290px]">
      <aside className="space-y-4 lg:sticky lg:top-4 lg:self-start">
        <Card className="overflow-hidden p-0 text-center"><div className="h-14" style={{ background: `linear-gradient(120deg, ${me.accent ?? "#2563eb"}, #0f172a)` }} />
          <div className="-mt-8 flex justify-center"><span className="rounded-full border-4 border-white"><Avatar name={me.full_name} url={me.avatar_url} size={64} /></span></div>
          <div className="p-4 pt-2"><Link to="/profile" className="block font-semibold hover:underline">{me.full_name}</Link>
            <p className="text-xs text-neutral-500">{me.headline ?? "Add a headline"}</p>
            <div className="mt-3 grid grid-cols-3 gap-1 text-center text-[11px]">{([["connections", "Connections"], ["followers", "Followers"], ["following", "Following"]] as const).map(([k, l]) => (
              <button key={k} onClick={() => setTab(k)} className="rounded-xl py-1.5 hover:bg-neutral-100"><b className="block text-sm">{counts[k] ?? 0}</b>{l}</button>))}</div></div></Card>
        <Card className="space-y-1 p-3 text-sm">{[["/jobs", "Find jobs"], ["/messages", "Messages"], ["/courses", "Courses"], ["/career", "Career guidance"], ["/resume-maker", "Resume maker"], ["/settings", "Settings"]].map(([to, t]) => <Link key={to} to={to} className="block rounded-xl px-3 py-2 hover:bg-neutral-100">{t}</Link>)}</Card>
      </aside>
      <section className="min-w-0 space-y-4">
        <div className="relative"><Search className="pointer-events-none absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-neutral-400" aria-hidden />
          <input value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search people and companies" placeholder="Search people, skills, companies…" className="w-full rounded-full bg-white py-3 pl-11 pr-11 text-sm shadow-card" />
          {q && <button onClick={() => setQ("")} aria-label="Clear search" className="absolute right-3 top-1/2 -translate-y-1/2 rounded-full p-1.5 hover:bg-neutral-100"><X className="h-4 w-4" /></button>}</div>
        {searching ? (
          <div className="space-y-4">{search.isLoading ? <Skeleton className="h-24" /> : (<>
            <h2 className="text-sm font-semibold">People</h2>{list(search.data?.people, `No people match “${debounced}”`)}
            <h2 className="pt-2 text-sm font-semibold">Companies</h2>{search.data?.companies.length ? <div className="space-y-2.5">{search.data.companies.map((c: any) => <CompanyRow key={c.id} c={c} />)}</div> : <Empty title={`No companies match “${debounced}”`} />}</>)}</div>
        ) : (<>
          <div className="flex gap-1.5 overflow-x-auto pb-1" role="tablist" aria-label="Network sections">{TABS.map(([k, l, Icon]) => (
            <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)} className={cn("flex shrink-0 items-center gap-1.5 rounded-full px-4 py-2 text-sm font-medium", tab === k ? "bg-black text-white" : "bg-white text-neutral-700 hover:bg-neutral-100")}>
              <Icon className="h-4 w-4" />{l}{!!badge[k] && <span className={cn("rounded-full px-1.5 text-[10px] font-semibold", k === "requests" ? "bg-red-500 text-white" : tab === k ? "bg-white/25" : "bg-neutral-200")}>{badge[k]}</span>}</button>))}</div>
          {tab === "feed" && (<><Composer />
            <div className="flex flex-wrap items-center gap-2" role="tablist" aria-label="Feed filter">{(["all", "following"] as const).map((k) => <button key={k} role="tab" aria-selected={scope === k} onClick={() => setScope(k)} className={cn("rounded-full px-4 py-1.5 text-sm font-medium", scope === k ? "bg-neutral-800 text-white" : "bg-white/70 text-neutral-700 hover:bg-white")}>{k === "all" ? "For you" : "Following"}</button>)}
              {tag && <button onClick={() => setTag(null)} className="flex items-center gap-1 rounded-full bg-blue-50 px-3 py-1.5 text-xs font-medium text-blue-800">#{tag} <X className="h-3 w-3" /></button>}</div>
            <FeedList me={me} scope={scope} tag={tag} setTag={setTag} focus={sp.get("post") ? Number(sp.get("post")) : undefined} /></>)}
          {tab === "videos" && <FeedList me={me} scope="all" media="video" tag={tag} setTag={setTag} />}
          {tab === "saved" && <FeedList me={me} scope="all" tag={null} setTag={setTag} saved />}
          {tab === "connections" && (net.isLoading ? <Skeleton className="h-24" /> : list(net.data?.connections, "No connections yet. Search for people or use suggestions."))}
          {tab === "requests" && (<>{list(net.data?.requests, "No pending requests")}{!!net.data?.sent.length && <><h2 className="pt-2 text-sm font-semibold">Sent by you</h2>{list(net.data.sent)}</>}</>)}
          {tab === "followers" && list(net.data?.followers, "No followers yet. Share posts to grow your audience.")}
          {tab === "following" && list(net.data?.following, "You are not following anyone yet.")}
          {tab === "companies" && (net.data?.companies.length ? <div className="space-y-2.5">{net.data.companies.map((c: any) => <CompanyRow key={c.id} c={c} />)}</div> : <Empty title="You are not following any company" hint="Follow companies to see their jobs and updates." action={<Link to="/companies"><Button size="sm">Browse companies</Button></Link>} />)}
        </>)}
      </section>
      <aside className="space-y-4 lg:sticky lg:top-4 lg:self-start">
        {side.data?.map((a: any) => <AdCard key={a.id} ad={a} />)}
        {me.role === "job_seeker" && !!recs.data?.length && <Card className="p-5"><h2 className="mb-3 text-sm font-semibold">Recommended jobs</h2><ul className="space-y-3">{recs.data.map((j) => (
          <li key={j.id}><Link to={`/jobs/${j.id}`} className="flex items-center gap-3 hover:opacity-80"><CompanyLogo name={j.company.name} color={j.company.logo_color} size={36} /><span className="min-w-0 text-xs"><b className="block truncate">{j.title}</b><span className="text-neutral-500">{j.company.name} · {j.match_pct}% match</span></span></Link></li>))}</ul></Card>}
        <Card className="p-5"><h2 className="mb-3 flex items-center gap-1.5 text-sm font-semibold"><Flame className="h-4 w-4" /> Trending now</h2>
          {trending.data?.topics.length ? <div className="flex flex-wrap gap-2">{trending.data.topics.map((t) => <button key={t.tag} onClick={() => { setTab("feed"); setTag(t.tag); }} className={cn("flex items-center gap-1 rounded-full px-3 py-1 text-xs font-medium", tag === t.tag ? "bg-black text-white" : "bg-neutral-100 hover:bg-neutral-200")}><Hash className="h-3 w-3" />{t.tag}<span className="opacity-60">{t.posts}</span></button>)}</div> : <p className="text-xs text-neutral-500">Add #hashtags to your posts to start a topic.</p>}</Card>
        <Card className="p-5"><h2 className="mb-3 text-sm font-semibold">People you may know</h2><ul className="space-y-3">{sugg.data?.map((s) => (
          <li key={s.user_id} className="flex items-center gap-3"><Avatar name={s.full_name} url={s.avatar_url} size={36} /><div className="min-w-0 flex-1 text-xs"><Link to={`/profile/${s.user_id}`} className="block truncate font-semibold hover:underline">{s.full_name}</Link><span className="block truncate text-neutral-500">{s.headline}</span></div>
            <div className="flex flex-col gap-1"><FollowBtn userId={s.user_id} following={!!s.following} /><ConnectBtn userId={s.user_id} status="none" /></div></li>))}{!sugg.data?.length && <p className="text-xs text-neutral-500">No suggestions right now.</p>}</ul></Card>
      </aside>
    </div>
  );
}
