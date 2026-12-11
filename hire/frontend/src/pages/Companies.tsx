import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, CalendarDays, Globe, Heart, MapPin, Tag, Users } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { JobCard, JobCardSkeleton } from "@/components/JobCard";
import { Badges } from "@/components/social";
import { Badge, Button, Card, Empty, ErrorBox, Skeleton } from "@/components/ui";
import { api, assetUrl, errMsg } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { ago } from "@/lib/format";

export function Logo({ c, size = 48 }: { c: { name: string; logo_url?: string | null; logo_color?: string | null }; size?: number }) {
  return c.logo_url ? <img src={assetUrl(c.logo_url)} alt="" style={{ width: size, height: size }} className="shrink-0 rounded-2xl bg-white object-cover" />
    : <span style={{ width: size, height: size, background: c.logo_color ?? "#334155", fontSize: size / 3 }} className="flex shrink-0 items-center justify-center rounded-2xl font-bold text-white">{c.name.slice(0, 2).toUpperCase()}</span>;
}

export function Companies() {
  const [q, setQ] = useState("");
  const list = useQuery({ queryKey: ["companies", q], queryFn: async () => (await api.get<any[]>("/companies", { params: { q: q || undefined } })).data });
  return (
    <div className="space-y-5 pt-6">
      <div className="flex flex-wrap items-end justify-between gap-3 px-2"><h1 className="text-4xl font-light tracking-tight">Companies</h1>
        <input aria-label="Search companies" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search companies…" className="w-64 rounded-full bg-white px-5 py-2.5 text-sm shadow-card" /></div>
      {list.isError && <ErrorBox message={errMsg(list.error)} onRetry={() => list.refetch()} />}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {list.isLoading ? Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-40" />) : list.data?.map((c) => (
          <Link key={c.id} to={`/companies/${c.id}`}><Card className="h-full p-5 transition hover:-translate-y-0.5 hover:shadow-lg">
            <div className="flex items-center gap-3"><Logo c={c} /><div className="min-w-0"><p className="truncate font-semibold">{c.name}</p><p className="text-xs text-neutral-500">{c.industry}</p></div></div>
            <div className="mt-3"><Badges list={c.badges} max={3} /></div>
            <div className="mt-3 flex flex-wrap gap-3 text-[11px] text-neutral-600">{c.location && <span className="flex items-center gap-1"><MapPin className="h-3 w-3" />{c.location}</span>}<span className="flex items-center gap-1"><Users className="h-3 w-3" />{c.followers} followers</span><span>{c.open_jobs} open jobs</span>{c.is_sample && <Badge tone="amber">Sample</Badge>}</div></Card></Link>))}
      </div>
      {!list.isLoading && !list.data?.length && <Empty title="No companies found" />}
    </div>
  );
}

export function CompanyDetail() {
  const { id } = useParams();
  const { me } = useAuth();
  const qc = useQueryClient();
  const c = useQuery({ queryKey: ["company", id], queryFn: async () => (await api.get(`/companies/${id}`)).data });
  const follow = useMutation({ mutationFn: () => (c.data.following ? api.delete(`/companies/${id}/follow`) : api.post(`/companies/${id}/follow`)), onSuccess: () => { qc.invalidateQueries({ queryKey: ["company", id] }); qc.invalidateQueries({ queryKey: ["network"] }); } });
  const [hover, setHover] = useState<number | null>(null);
  if (c.isLoading) return <div className="grid gap-4 pt-6 sm:grid-cols-3"><JobCardSkeleton /><JobCardSkeleton /><JobCardSkeleton /></div>;
  if (c.isError) return <ErrorBox message={errMsg(c.error, "Company not found")} />;
  const co = c.data.company;
  const d = c.data;
  const facts: [any, string, string | number | null | undefined][] = [[Building2, "Industry", co.industry], [Users, "Company size", co.employee_count], [MapPin, "Headquarters", co.location], [CalendarDays, "Founded", co.founded_year]];
  return (
    <div className="mx-auto max-w-5xl space-y-5 pt-6">
      <Card className="overflow-hidden p-0">
        <div className="h-36 sm:h-44" style={co.cover_url ? { backgroundImage: `url(${assetUrl(co.cover_url)})`, backgroundSize: "cover", backgroundPosition: "center" } : { background: `linear-gradient(120deg, ${co.logo_color ?? "#334155"}, #0f172a)` }} />
        <div className="px-6 pb-6"><div className="-mt-10 flex flex-wrap items-end gap-4"><span className="rounded-2xl border-4 border-white bg-white"><Logo c={co} size={84} /></span>
          <div className="min-w-0 flex-1 pt-10 sm:pt-0"><h1 className="text-2xl font-semibold">{co.name}</h1>{co.tagline && <p className="text-sm text-neutral-600">{co.tagline}</p>}</div>
          <div className="flex gap-2">{d.can_edit && <Link to="/recruiter"><Button variant="outline">Edit page</Button></Link>}<Button variant={d.following ? "outline" : "black"} aria-pressed={d.following} loading={follow.isPending} onClick={() => follow.mutate()}><Heart className="h-4 w-4" />{d.following ? "Following" : "Follow"}</Button></div></div>
          <div className="mt-3 flex flex-wrap items-center gap-2"><Badges list={d.badges} max={8} />{co.is_sample && <Badge tone="amber">Sample company</Badge>}<Badge>{d.followers} followers</Badge><Badge>{d.open_jobs} open jobs</Badge></div></div>
      </Card>
      <div className="grid gap-5 lg:grid-cols-[1fr_300px]">
        <div className="min-w-0 space-y-5">
          <Card className="p-6"><h2 className="mb-2 font-semibold">About</h2><p className="whitespace-pre-line text-sm leading-relaxed text-neutral-700">{co.description ?? "This company has not added a description yet."}</p>
            {co.culture && <><h3 className="mb-1 mt-5 text-sm font-semibold">Culture</h3><p className="text-sm text-neutral-700">{co.culture}</p></>}
            {!!co.specialties?.length && <><h3 className="mb-2 mt-5 flex items-center gap-1.5 text-sm font-semibold"><Tag className="h-3.5 w-3.5" />Specialties</h3><div className="flex flex-wrap gap-2">{co.specialties.map((s: string) => <Badge key={s} tone="blue" className="px-3 py-1">{s}</Badge>)}</div></>}
            {!!co.benefits?.length && <><h3 className="mb-2 mt-5 text-sm font-semibold">Benefits</h3><ul className="grid gap-1.5 text-sm sm:grid-cols-2">{co.benefits.map((b: string) => <li key={b} className="flex gap-2"><span className="text-emerald-600">✓</span>{b}</li>)}</ul></>}</Card>
          <section><h2 className="mb-3 px-1 text-lg font-semibold">Open positions ({d.openings.length})</h2>{d.openings.length ? <div className="grid gap-4 sm:grid-cols-2">{d.openings.map((j: any) => <JobCard key={j.id} job={j} active={hover === j.id} onHover={setHover} />)}</div> : <Empty title="No open positions right now" hint="Follow the company to hear when they hire." />}</section>
          {!!d.posts.length && <section><h2 className="mb-3 px-1 text-lg font-semibold">Updates</h2><div className="space-y-3">{d.posts.slice(0, 5).map((p: any) => <Card key={p.id} className="p-5"><p className="whitespace-pre-line text-sm">{p.content}</p><p className="mt-2 text-xs text-neutral-500">{p.author.full_name} · {ago(p.created_at)}</p></Card>)}</div></section>}
        </div>
        <aside className="space-y-4">
          <Card className="p-5"><h2 className="mb-3 text-sm font-semibold">Company facts</h2><dl className="space-y-3">{facts.filter(([, , v]) => v).map(([I, l, v]) => <div key={l} className="flex gap-3"><I className="mt-0.5 h-4 w-4 shrink-0 text-neutral-400" /><div><dt className="text-[11px] text-neutral-500">{l}</dt><dd className="text-sm font-medium">{v}</dd></div></div>)}</dl>
            {co.website && <a href={co.website} target="_blank" rel="noreferrer noopener" className="mt-4 flex items-center gap-1.5 text-sm text-blue-700 underline"><Globe className="h-4 w-4" />Visit website</a>}</Card>
          {!!d.badges.length && <Card className="p-5"><h2 className="mb-3 text-sm font-semibold">Badges</h2><ul className="space-y-2.5">{d.badges.map((b: any) => <li key={b.code}><Badges list={[b]} /><p className="mt-0.5 text-[11px] text-neutral-500">{b.description}</p></li>)}</ul></Card>}
          {me?.role === "job_seeker" && co.is_platform && <Card className="p-5 text-sm"><p className="font-semibold">Official Hire Spark page</p><p className="mt-1 text-xs text-neutral-500">Product updates and announcements from the platform team.</p></Card>}
        </aside>
      </div>
    </div>
  );
}
