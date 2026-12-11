import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Compass, Lock, PlayCircle, Sparkles, Target } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { usePurchase } from "@/pages/Billing";
import { Badge, Button, Card, ErrorBox, Meter, Select, Skeleton } from "@/components/ui";
import { VideoPlayer } from "@/components/media";
import { Modal } from "@/components/ui";
import { api, assetUrl, errMsg } from "@/lib/api";
import { rupees } from "@/lib/format";

function Report({ r }: { r: any }) {
  return (
    <div className="space-y-4">
      <Card className="p-6"><div className="flex flex-wrap items-center gap-6"><div className="w-full max-w-xs flex-1"><p className="text-xs text-neutral-500">Match for</p><h2 className="text-xl font-semibold">{r.target_role}</h2><div className="mt-3"><Meter label="Skill match" value={r.match_percent} /></div></div>
        <div className="text-sm"><p className="text-xs text-neutral-500">Your level</p><b className="capitalize">{r.level}</b></div></div></Card>
      <div className="grid gap-4 md:grid-cols-2">
        <Card className="p-6"><h3 className="mb-3 font-semibold">Skills you have</h3><div className="flex flex-wrap gap-2">{r.have.length ? r.have.map((s: string) => <Badge key={s} tone="green" className="px-3 py-1 text-xs">{s}</Badge>) : <p className="text-sm text-neutral-500">Add skills to your profile to see them here.</p>}</div></Card>
        <Card className="p-6"><h3 className="mb-3 font-semibold">Skill gap</h3><div className="flex flex-wrap gap-2">{r.gap.length ? r.gap.map((s: string) => <Badge key={s} tone="amber" className="px-3 py-1 text-xs">{s}</Badge>) : <p className="text-sm text-emerald-700">No gaps. You cover every skill we track.</p>}</div></Card></div>
      <Card className="p-6"><h3 className="mb-4 font-semibold">Your roadmap</h3><ol className="space-y-4">{r.plan.map((p: any, i: number) => (
        <li key={i} className="flex gap-4"><span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-neutral-900 text-sm font-semibold text-white">{i + 1}</span>
          <div><p className="font-semibold">{p.phase}: <span className="font-normal capitalize">{p.focus}</span></p><ul className="mt-1 list-disc space-y-0.5 pl-5 text-sm text-neutral-600">{p.actions.map((a: string) => <li key={a}>{a}</li>)}</ul></div></li>))}</ol></Card>
      <Card className="p-6"><h3 className="mb-2 font-semibold">Advice</h3><ul className="list-disc space-y-1 pl-5 text-sm text-neutral-700">{r.advice.map((a: string) => <li key={a}>{a}</li>)}</ul></Card>
      <div className="grid gap-4 md:grid-cols-2">
        <Card className="p-6"><h3 className="mb-3 font-semibold">Recommended courses</h3>{r.courses.length ? <ul className="space-y-2">{r.courses.map((c: any) => <li key={c.id}><Link to={`/courses/${c.id}`} className="flex items-center justify-between rounded-xl bg-neutral-50 px-3 py-2 text-sm hover:bg-neutral-100"><span>{c.title}</span><b>{rupees(c.price_paise)}</b></Link></li>)}</ul> : <p className="text-sm text-neutral-500">No matching courses yet.</p>}</Card>
        <Card className="p-6"><h3 className="mb-3 font-semibold">Open roles like this</h3>{r.jobs.length ? <ul className="space-y-2">{r.jobs.map((j: any) => <li key={j.id}><Link to={`/jobs/${j.id}`} className="block rounded-xl bg-neutral-50 px-3 py-2 text-sm hover:bg-neutral-100">{j.title}</Link></li>)}</ul> : <p className="text-sm text-neutral-500">No open roles right now.</p>}</Card></div>
    </div>
  );
}

function Guides({ onBuy, busy, price }: { onBuy: () => void; busy: boolean; price?: number }) {
  const list = useQuery({ queryKey: ["guides"], queryFn: async () => (await api.get<{ pro: boolean; guides: any[] }>("/career/guides")).data });
  const [open, setOpen] = useState<number | null>(null);
  const one = useQuery({ queryKey: ["guides", open], enabled: open != null, queryFn: async () => (await api.get(`/career/guides/${open}`)).data });
  if (!list.data?.guides.length) return null;
  return (
    <div className="space-y-3"><h2 className="px-1 text-lg font-semibold">Guidance videos &amp; articles</h2>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{list.data.guides.map((g) => (
        <button key={g.id} onClick={() => setOpen(g.id)} className="overflow-hidden rounded-3xl bg-white text-left shadow-card transition hover:-translate-y-0.5 hover:shadow-xl">
          <div className="relative flex h-32 items-center justify-center bg-gradient-to-br from-violet-500 to-blue-700">{g.thumbnail_url && <img src={assetUrl(g.thumbnail_url)} alt="" className="absolute inset-0 h-full w-full object-cover" />}
            {g.has_video && <PlayCircle className="relative h-10 w-10 text-white drop-shadow" />}{g.locked && <span className="absolute right-3 top-3 rounded-full bg-black/70 p-1.5 text-white"><Lock className="h-3.5 w-3.5" /></span>}</div>
          <div className="p-4"><Badge>{g.category}</Badge>{g.is_premium && <Badge tone="amber" className="ml-1">Premium</Badge>}<p className="mt-2 font-semibold leading-snug">{g.title}</p><p className="mt-1 line-clamp-2 text-xs text-neutral-500">{g.summary}</p></div></button>))}</div>
      {open != null && <Modal open onClose={() => setOpen(null)} title={one.data?.title ?? "Guide"} wide>
        {one.isLoading ? <Skeleton className="h-40" /> : one.data?.locked ? <div className="space-y-3 py-6 text-center"><Lock className="mx-auto h-8 w-8 text-neutral-300" /><p className="font-semibold">This is a premium guide</p><p className="text-sm text-neutral-600">Unlock Career Pro to watch it and get unlimited career reports.</p>
          <Button loading={busy} onClick={onBuy}>Unlock {price != null && rupees(price)}</Button></div>
          : <div className="space-y-4">{one.data?.video_url && <VideoPlayer src={one.data.video_url} />}<div className="whitespace-pre-line text-sm leading-relaxed text-neutral-700">{one.data?.body}</div></div>}</Modal>}
    </div>
  );
}

export default function Career() {
  const qc = useQueryClient();
  const roles = useQuery({ queryKey: ["career", "roles"], queryFn: async () => (await api.get<string[]>("/career/roles")).data });
  const status = useQuery({ queryKey: ["career", "status"], queryFn: async () => (await api.get("/career/status")).data });
  const past = useQuery({ queryKey: ["career", "reports"], queryFn: async () => (await api.get<any[]>("/career/reports")).data });
  const prices = useQuery({ queryKey: ["billing", "catalog"], queryFn: async () => (await api.get("/billing/catalog")).data });
  const [role, setRole] = useState(""); const [custom, setCustom] = useState(""); const [view, setView] = useState<any>(null); const [err, setErr] = useState("");
  const { buy, busy, err: payErr, modal } = usePurchase();
  const gen = useMutation({ mutationFn: async () => (await api.post("/career/report", { target_role: custom || role })).data, onSuccess: (r) => { setView(r); setErr(""); qc.invalidateQueries({ queryKey: ["career"] }); }, onError: (e) => setErr(errMsg(e)) });
  const shown = view ?? past.data?.[0];
  const price = prices.data?.products.find((p: any) => p.code === "career_pro")?.price_paise;
  return (
    <div className="mx-auto max-w-4xl space-y-5 pt-6">
      <div className="flex items-center gap-3"><span className="flex h-11 w-11 items-center justify-center rounded-2xl bg-gradient-to-br from-violet-500 to-blue-600 text-white"><Compass className="h-5 w-5" /></span><div><h1 className="text-2xl font-semibold">Career guidance</h1><p className="text-sm text-neutral-600">Pick a target role and get a personal skill-gap analysis and 90-day plan.</p></div></div>
      <Card className="p-6"><div className="grid items-end gap-3 sm:grid-cols-[1fr_1fr_auto]">
        <Select label="Target role" value={role} onChange={(e) => { setRole(e.target.value); setCustom(""); }}><option value="">Choose a role…</option>{roles.data?.map((r) => <option key={r}>{r}</option>)}</Select>
        <label className="block text-xs font-semibold">Or type your own<input value={custom} onChange={(e) => setCustom(e.target.value)} maxLength={120} placeholder="e.g. Cloud Engineer" className="mt-1.5 w-full rounded-xl bg-neutral-100 px-3.5 py-2.5 text-sm font-normal" /></label>
        <Button loading={gen.isPending} disabled={!(role || custom.trim().length > 1) || status.data?.can_generate === false} onClick={() => gen.mutate()}><Target className="h-4 w-4" />Generate</Button></div>
        {status.data && !status.data.pro && <p className="mt-3 text-xs text-neutral-500">{status.data.can_generate ? "Your first report is free." : "You have used your free report."}</p>}
        {err && <div className="mt-3"><ErrorBox message={err} /></div>}{payErr && <ErrorBox message={payErr} />}</Card>
      {status.data && !status.data.pro && (!status.data.can_generate || !shown) && (
        <Card className="flex flex-wrap items-center gap-4 bg-gradient-to-r from-violet-600 to-blue-600 p-6 text-white"><Sparkles className="h-8 w-8" /><div className="flex-1"><p className="font-semibold">Career Pro: unlimited reports</p><p className="text-sm text-white/80">Compare roles and re-run your plan as your skills grow.</p></div>
          <Button variant="white" loading={busy} onClick={() => buy("career_pro")}><Lock className="h-4 w-4" />Unlock {price != null && rupees(price)}</Button></Card>)}
      <Guides onBuy={() => buy("career_pro")} busy={busy} price={price} />
      {status.isLoading || past.isLoading ? <Skeleton className="h-60" /> : shown ? <Report r={shown} /> : null}
      {past.data && past.data.length > 1 && <Card className="p-5"><h3 className="mb-2 text-sm font-semibold">Earlier reports</h3><div className="flex flex-wrap gap-2">{past.data.map((r) => <button key={r.id} onClick={() => setView(r)} className="rounded-full bg-neutral-100 px-3 py-1.5 text-xs hover:bg-neutral-200">{r.target_role} · {r.match_percent}%</button>)}</div></Card>}
      {modal}
    </div>
  );
}
