import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BadgeCheck, Megaphone, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { AdCard, Badges } from "@/components/social";
import { Badge, Button, Card, ErrorBox, Input, Modal, Select, Skeleton, cn, label } from "@/components/ui";
import { api, errMsg } from "@/lib/api";
import { rupees } from "@/lib/format";
import { CourseEditor, SubmissionsReview } from "@/components/CourseEditor";
import { MediaField } from "@/components/media";
import { GuidesTab } from "@/components/GuidesAdmin";

const TABS = [["overview", "Overview"], ["ads", "Ads"], ["badges", "Company badges"], ["pricing", "Pricing"], ["courses", "Courses"], ["submissions", "Exercise reviews"], ["guides", "Career guides"], ["orders", "Orders"], ["moderation", "Moderation & users"]] as const;
type Tab = (typeof TABS)[number][0];
const money = new Set(["revenue_paise"]);

function Overview() {
  const stats = useQuery({ queryKey: ["admin-stats"], queryFn: async () => (await api.get("/admin/stats")).data });
  const rev = useQuery({ queryKey: ["admin-revenue"], queryFn: async () => (await api.get("/admin/revenue")).data });
  const max = Math.max(1, ...(rev.data?.by_month.map((m: any) => m.revenue_paise) ?? [1]));
  return (<div className="space-y-4">
    <div className="grid grid-cols-2 gap-3 md:grid-cols-5">{stats.isLoading ? Array.from({ length: 10 }).map((_, i) => <Skeleton key={i} className="h-20" />) : Object.entries<number>(stats.data).map(([k, v]) => (
      <Card key={k} className="p-4"><p className="text-[11px] text-neutral-500">{label(k.replace("_paise", ""))}</p><p className="mt-1 text-3xl font-light">{money.has(k) ? rupees(v) : v}</p></Card>))}</div>
    {rev.data && <div className="grid gap-4 md:grid-cols-2"><Card className="p-5"><h2 className="mb-3 text-sm font-semibold">Revenue by product</h2>{rev.data.by_product.length ? <ul className="space-y-2 text-sm">{rev.data.by_product.map((p: any) => <li key={p.product} className="flex justify-between"><span>{label(p.product)} <span className="text-xs text-neutral-500">× {p.orders}</span></span><b>{rupees(p.revenue_paise)}</b></li>)}</ul> : <p className="text-sm text-neutral-500">No paid orders yet.</p>}
      <p className="mt-3 text-xs text-neutral-500">Gateway: {rev.data.gateway === "test" ? "Test mode (simulated)" : "Razorpay (live)"}</p></Card>
      <Card className="p-5"><h2 className="mb-3 text-sm font-semibold">Monthly revenue</h2>{rev.data.by_month.length ? <div className="flex h-32 items-end gap-2">{rev.data.by_month.map((m: any) => <div key={m.month} className="flex flex-1 flex-col items-center gap-1"><div className="w-full rounded-t bg-neutral-900" style={{ height: `${(m.revenue_paise / max) * 100}%`, minHeight: 4 }} title={rupees(m.revenue_paise)} /><span className="text-[10px] text-neutral-500">{m.month.slice(5)}</span></div>)}</div> : <p className="text-sm text-neutral-500">Nothing yet.</p>}</Card></div>}
  </div>);
}

function AdForm({ ad, onClose }: { ad?: any; onClose: () => void }) {
  const qc = useQueryClient();
  const [f, setF] = useState<any>({ title: "", body: "", cta: "Learn more", link_url: "", audience: "all", placement: "both", accent: "#4F46E5", image_url: "", video_url: "", is_active: true, announce: false, ...(ad ?? {}) });
  const [err, setErr] = useState("");
  const set = (k: string, v: any) => setF({ ...f, [k]: v });
  const save = useMutation({
    mutationFn: () => { const body = { title: f.title, body: f.body || null, cta: f.cta, link_url: f.link_url || null, audience: f.audience, placement: f.placement, accent: f.accent, image_url: f.image_url || null, video_url: f.video_url || null, is_active: f.is_active, announce: !ad && f.announce };
      return ad ? api.put(`/admin/ads/${ad.id}`, body) : api.post("/admin/ads", body); },
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["admin-ads"] }); qc.invalidateQueries({ queryKey: ["ads"] }); onClose(); }, onError: (e) => setErr(errMsg(e)) });
  return (
    <Modal open onClose={onClose} title={ad ? "Edit ad" : "Create ad"} wide>
      <div className="grid gap-5 md:grid-cols-2">
        <form onSubmit={(e) => { e.preventDefault(); save.mutate(); }} className="space-y-3">
          <Input label="Headline" required minLength={3} maxLength={120} value={f.title} onChange={(e) => set("title", e.target.value)} />
          <Input label="Text" maxLength={300} value={f.body ?? ""} onChange={(e) => set("body", e.target.value)} />
          <div className="grid grid-cols-2 gap-2"><Input label="Button text" value={f.cta} onChange={(e) => set("cta", e.target.value)} /><Input label="Link (https:// or /path)" value={f.link_url ?? ""} onChange={(e) => set("link_url", e.target.value)} /></div>
          <div className="grid grid-cols-2 gap-2"><Select label="Show to" value={f.audience} onChange={(e) => set("audience", e.target.value)}><option value="all">Everyone</option><option value="job_seeker">Job seekers</option><option value="recruiter">Recruiters</option></Select>
            <Select label="Placement" value={f.placement} onChange={(e) => set("placement", e.target.value)}><option value="both">Feed and sidebar</option><option value="feed">Feed</option><option value="sidebar">Sidebar</option></Select></div>
          <div className="flex items-center gap-3"><label className="text-xs font-semibold">Colour<input type="color" value={f.accent ?? "#4F46E5"} onChange={(e) => set("accent", e.target.value)} className="ml-2 h-8 w-12 align-middle" /></label>
</div>
          <MediaField admin kind="image" label="Ad image" value={f.image_url} onChange={(u) => set("image_url", u ?? "")} />
          <MediaField admin kind="video" label="Ad video (plays in the feed; MP4 or WebM)" value={f.video_url} onChange={(u) => set("video_url", u ?? "")} />
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.is_active} onChange={(e) => set("is_active", e.target.checked)} />Active</label>
          {!ad && <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.announce} onChange={(e) => set("announce", e.target.checked)} />Also send as a notification to the audience</label>}
          {err && <ErrorBox message={err} />}<Button type="submit" loading={save.isPending} className="w-full">{ad ? "Save changes" : "Publish ad"}</Button></form>
        <div><p className="mb-2 text-xs font-semibold text-neutral-500">Preview</p><AdCard ad={{ ...f, id: 0 }} /></div></div>
    </Modal>
  );
}

function Ads() {
  const qc = useQueryClient();
  const ads = useQuery({ queryKey: ["admin-ads"], queryFn: async () => (await api.get<any[]>("/admin/ads")).data });
  const [edit, setEdit] = useState<any>(null); const [creating, setCreating] = useState(false);
  const del = useMutation({ mutationFn: (id: number) => api.delete(`/admin/ads/${id}`), onSuccess: () => qc.invalidateQueries({ queryKey: ["admin-ads"] }) });
  const toggle = useMutation({ mutationFn: (a: any) => api.put(`/admin/ads/${a.id}`, { title: a.title, body: a.body, cta: a.cta, link_url: a.link_url, audience: a.audience, placement: a.placement, accent: a.accent, image_url: a.image_url, video_url: a.video_url, is_active: !a.is_active }), onSuccess: () => qc.invalidateQueries({ queryKey: ["admin-ads"] }) });
  return (<div className="space-y-4">
    <div className="flex items-center justify-between"><p className="text-sm text-neutral-600">Ads appear in every user's feed and sidebar. Track impressions and clicks.</p><Button onClick={() => setCreating(true)}><Plus className="h-4 w-4" />Create ad</Button></div>
    <div className="grid gap-4 md:grid-cols-2">{ads.data?.map((a) => (
      <Card key={a.id} className="space-y-3 p-4"><AdCard ad={a} slim />
        <div className="flex flex-wrap items-center gap-2 text-xs"><Badge tone={a.is_active ? "green" : "gray"}>{a.is_active ? "Active" : "Paused"}</Badge><Badge>{label(a.audience)}</Badge><Badge>{a.placement}</Badge><span className="text-neutral-500">{a.impressions} views · {a.clicks} clicks · {a.ctr}% CTR</span></div>
        <div className="flex gap-2"><Button size="sm" variant="outline" onClick={() => setEdit(a)}>Edit</Button><Button size="sm" variant="ghost" onClick={() => toggle.mutate(a)}>{a.is_active ? "Pause" : "Resume"}</Button><Button size="sm" variant="ghost" className="text-red-600" onClick={() => confirm("Delete this ad?") && del.mutate(a.id)}><Trash2 className="h-3.5 w-3.5" /></Button></div></Card>))}
      {ads.data && !ads.data.length && <Card className="p-8 text-center text-sm text-neutral-500 md:col-span-2"><Megaphone className="mx-auto mb-2 h-6 w-6" />No ads yet.</Card>}</div>
    {(creating || edit) && <AdForm ad={edit ?? undefined} onClose={() => { setCreating(false); setEdit(null); }} />}
  </div>);
}

function BadgesTab() {
  const qc = useQueryClient();
  const cat = useQuery({ queryKey: ["admin-badges"], queryFn: async () => (await api.get<any[]>("/admin/badges")).data });
  const cos = useQuery({ queryKey: ["companies", ""], queryFn: async () => (await api.get<any[]>("/companies")).data });
  const [msg, setMsg] = useState("");
  const inv = () => { qc.invalidateQueries({ queryKey: ["companies"] }); qc.invalidateQueries({ queryKey: ["company"] }); };
  const award = useMutation({ mutationFn: ({ id, code }: { id: number; code: string }) => api.put(`/admin/companies/${id}/badges/${code}`), onSuccess: inv, onError: (e) => setMsg(errMsg(e)) });
  const revoke = useMutation({ mutationFn: ({ id, code }: { id: number; code: string }) => api.delete(`/admin/companies/${id}/badges/${code}`), onSuccess: inv, onError: (e) => setMsg(errMsg(e)) });
  const verify = useMutation({ mutationFn: (id: number) => api.patch(`/admin/companies/${id}/verify`), onSuccess: inv });
  const awardable = cat.data?.filter((b) => b.awardable) ?? [];
  return (<div className="space-y-4">
    <Card className="p-5"><h2 className="mb-3 text-sm font-semibold">Badge types</h2><div className="grid gap-3 sm:grid-cols-2">{cat.data?.map((b) => <div key={b.code} className="flex items-start gap-2 text-xs"><Badges list={[b]} /><span className="text-neutral-500">{b.description}{!b.awardable && " (automatic)"}</span></div>)}</div></Card>
    {msg && <ErrorBox message={msg} />}
    <Card className="p-5"><h2 className="mb-3 text-sm font-semibold">Companies</h2><ul className="divide-y divide-neutral-100">{cos.data?.map((c) => (
      <li key={c.id} className="flex flex-wrap items-center gap-3 py-3"><div className="min-w-0 flex-1"><p className="font-medium">{c.name}</p><Badges list={c.badges} max={8} /></div>
        {!c.is_verified && <Button size="sm" variant="outline" onClick={() => verify.mutate(c.id)}><BadgeCheck className="h-3.5 w-3.5" />Verify</Button>}
        <select aria-label={`Award badge to ${c.name}`} value="" onChange={(e) => e.target.value && award.mutate({ id: c.id, code: e.target.value })} className="rounded-full bg-neutral-100 px-3 py-1.5 text-xs"><option value="">Award badge…</option>{awardable.filter((b) => !c.badges.some((x: any) => x.code === b.code)).map((b) => <option key={b.code} value={b.code}>{b.label}</option>)}</select>
        <select aria-label={`Revoke badge from ${c.name}`} value="" onChange={(e) => e.target.value && revoke.mutate({ id: c.id, code: e.target.value })} className="rounded-full bg-neutral-100 px-3 py-1.5 text-xs"><option value="">Revoke…</option>{c.badges.filter((x: any) => awardable.some((b) => b.code === x.code)).map((x: any) => <option key={x.code} value={x.code}>{x.label}</option>)}</select></li>))}</ul></Card>
  </div>);
}

function Pricing() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["admin-products"], queryFn: async () => (await api.get<any[]>("/admin/products")).data });
  const [edit, setEdit] = useState<Record<string, any>>({}); const [msg, setMsg] = useState("");
  const save = useMutation({ mutationFn: (p: any) => api.put(`/admin/products/${p.code}`, { name: p.name, description: p.description, features: p.features, price_paise: Math.round(Number(p.price) * 100), is_active: p.is_active }),
    onSuccess: (_, p) => { setMsg(`${p.name} updated`); setEdit((e) => { const n = { ...e }; delete n[p.code]; return n; }); qc.invalidateQueries({ queryKey: ["admin-products"] }); qc.invalidateQueries({ queryKey: ["billing"] }); }, onError: (e) => setMsg(errMsg(e)) });
  return (<div className="space-y-3"><p className="text-sm text-neutral-600">Set what companies and users pay. Prices are in rupees and include GST. Set 0 to make an item free.</p>{msg && <p role="status" className="text-xs text-emerald-700">{msg}</p>}
    {q.data?.map((p) => { const e = edit[p.code] ?? { ...p, price: p.price_paise / 100 }; const set = (k: string, v: any) => setEdit({ ...edit, [p.code]: { ...e, [k]: v } });
      return <Card key={p.code} className="grid items-end gap-3 p-4 md:grid-cols-[1.4fr_1fr_130px_auto_auto]"><Input label={`${p.name} · ${p.audience === "recruiter" ? "Company" : "User"}`} value={e.name} onChange={(x) => set("name", x.target.value)} /><Input label="Description" value={e.description ?? ""} onChange={(x) => set("description", x.target.value)} />
        <Input label="Price (₹)" type="number" min={0} step="0.01" value={e.price} onChange={(x) => set("price", x.target.value)} /><label className="flex items-center gap-2 pb-2.5 text-xs"><input type="checkbox" checked={e.is_active} onChange={(x) => set("is_active", x.target.checked)} />On sale</label>
        <Button size="sm" disabled={!edit[p.code]} loading={save.isPending} onClick={() => save.mutate(e)}>Save</Button></Card>; })}</div>);
}

function parseModules(t: string) {
  const mods: any[] = [];
  for (const line of t.split("\n")) {
    if (line.startsWith("# ")) mods.push({ title: line.slice(2).trim(), lessons: [] });
    else if (line.startsWith("- ") && mods.length) { const [title, ...rest] = line.slice(2).split("|"); mods[mods.length - 1].lessons.push({ title: title.trim(), content: rest.join("|").trim() || title.trim(), minutes: 6 }); }
  }
  return mods;
}

function CoursesTab() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["admin-courses"], queryFn: async () => (await api.get<any[]>("/admin/courses")).data });
  const [edit, setEdit] = useState<number | "new" | null>(null);
  const del = useMutation({ mutationFn: (id: number) => api.delete(`/admin/courses/${id}`), onSuccess: () => { qc.invalidateQueries({ queryKey: ["admin-courses"] }); qc.invalidateQueries({ queryKey: ["courses"] }); } });
  return (<div className="space-y-3"><div className="flex justify-between"><p className="text-sm text-neutral-600">Create courses and set their price.</p><Button onClick={() => setEdit("new")}><Plus className="h-4 w-4" />New course</Button></div>
    {q.data?.map((c) => <Card key={c.id} className="flex flex-wrap items-center gap-3 p-4"><div className="min-w-0 flex-1"><p className="font-medium">{c.title}</p><p className="text-xs text-neutral-500">{c.category} · {c.lessons} lessons · {c.enrollments} enrolled</p></div>
      {!c.is_published && <Badge>Hidden</Badge>}<b>{rupees(c.price_paise)}</b><Button size="sm" variant="outline" onClick={() => setEdit(c.id)}>Edit</Button><Button size="sm" variant="ghost" className="text-red-600" onClick={() => confirm("Delete this course?") && del.mutate(c.id)}><Trash2 className="h-3.5 w-3.5" /></Button></Card>)}
    {edit != null && <CourseEditor id={edit === "new" ? undefined : edit} onClose={() => setEdit(null)} />}</div>);
}

function Orders() {
  const [st, setSt] = useState("");
  const q = useQuery({ queryKey: ["admin-orders", st], queryFn: async () => (await api.get<any[]>("/admin/orders", { params: { status: st || undefined } })).data });
  return (<Card className="p-5"><div className="mb-3 flex items-center justify-between"><h2 className="font-semibold">Orders</h2><select aria-label="Status" value={st} onChange={(e) => setSt(e.target.value)} className="rounded-full bg-neutral-100 px-3 py-1.5 text-xs"><option value="">All</option><option value="paid">Paid</option><option value="created">Created</option><option value="failed">Failed</option></select></div>
    <div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead className="text-xs text-neutral-500"><tr><th className="py-2">Invoice</th><th>Buyer</th><th>Item</th><th>Amount</th><th>Status</th></tr></thead>
      <tbody>{q.data?.map((o) => <tr key={o.id} className="border-t border-neutral-100"><td className="py-2 text-xs">{o.invoice_no ?? `#${o.id}`}</td><td>{o.buyer}<span className="block text-xs text-neutral-500">{o.email}</span></td><td>{o.title}</td><td>{rupees(o.amount_paise)}</td><td><Badge tone={o.status === "paid" ? "green" : o.status === "failed" ? "red" : "gray"}>{o.status}</Badge></td></tr>)}</tbody></table>{q.data && !q.data.length && <p className="py-4 text-sm text-neutral-500">No orders.</p>}</div></Card>);
}

function Moderation() {
  const qc = useQueryClient();
  const users = useQuery({ queryKey: ["admin-users"], queryFn: async () => (await api.get<any[]>("/admin/users")).data });
  const reports = useQuery({ queryKey: ["admin-reports"], queryFn: async () => (await api.get<any[]>("/admin/reports")).data });
  const inv = () => ["admin-stats", "admin-users", "admin-reports"].forEach((k) => qc.invalidateQueries({ queryKey: [k] }));
  const toggle = useMutation({ mutationFn: ({ id, active }: { id: number; active: boolean }) => api.patch(`/admin/users/${id}`, null, { params: { active } }), onSuccess: inv });
  const flag = useMutation({ mutationFn: (id: number) => api.patch(`/admin/jobs/${id}/flag`, null, { params: { flagged: true } }), onSuccess: inv });
  const resolve = useMutation({ mutationFn: ({ id, status }: { id: number; status: string }) => api.patch(`/admin/reports/${id}`, null, { params: { status } }), onSuccess: inv });
  return (<div className="space-y-4">
    <Card className="p-5"><h2 className="mb-3 font-semibold">Reports & complaints</h2>{reports.data?.length ? <ul className="space-y-2">{reports.data.map((r) => (
      <li key={r.id} className="flex flex-wrap items-center gap-3 rounded-xl bg-neutral-50 p-3 text-sm"><Badge tone={r.status === "open" ? "red" : "gray"}>{r.status}</Badge><span className="flex-1">{label(r.target_type)} #{r.target_id}: {r.reason}</span>
        {r.target_type === "job" && <Button size="sm" variant="danger" onClick={() => flag.mutate(r.target_id)}>Remove job</Button>}
        {r.status === "open" && <><Button size="sm" variant="outline" onClick={() => resolve.mutate({ id: r.id, status: "resolved" })}>Resolve</Button><Button size="sm" variant="ghost" onClick={() => resolve.mutate({ id: r.id, status: "dismissed" })}>Dismiss</Button></>}</li>))}</ul> : <p className="text-sm text-neutral-500">No reports.</p>}</Card>
    <Card className="p-5"><h2 className="mb-3 font-semibold">Users</h2><div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead className="text-xs text-neutral-500"><tr><th className="py-2">Name</th><th>Email</th><th>Role</th><th /></tr></thead>
      <tbody>{users.data?.map((u) => <tr key={u.id} className="border-t border-neutral-100"><td className="py-2">{u.full_name}</td><td className="text-neutral-500">{u.email}</td><td>{label(u.role)}</td>
        <td className="text-right">{u.role !== "admin" && <Button size="sm" variant={u.is_active ? "outline" : "black"} onClick={() => toggle.mutate({ id: u.id, active: !u.is_active })}>{u.is_active ? "Deactivate" : "Activate"}</Button>}</td></tr>)}</tbody></table></div></Card>
  </div>);
}

export default function Admin() {
  const [tab, setTab] = useState<Tab>("overview");
  return (
    <div className="space-y-5 pt-6">
      <h1 className="px-2 text-4xl font-light tracking-tight">Admin console</h1>
      <div role="tablist" className="flex flex-wrap gap-1.5">{TABS.map(([k, l]) => <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)} className={cn("rounded-full px-4 py-2 text-sm font-medium", tab === k ? "bg-black text-white" : "bg-white text-neutral-700 hover:bg-neutral-100")}>{l}</button>)}</div>
      {tab === "overview" && <Overview />}{tab === "ads" && <Ads />}{tab === "badges" && <BadgesTab />}{tab === "pricing" && <Pricing />}{tab === "courses" && <CoursesTab />}{tab === "submissions" && <SubmissionsReview />}{tab === "guides" && <GuidesTab />}{tab === "orders" && <Orders />}{tab === "moderation" && <Moderation />}
    </div>
  );
}
