import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, FilePlus2, Lock, Plus, Save, Trash2 } from "lucide-react";
import { useState } from "react";
import { usePurchase } from "@/pages/Billing";
import { Button, Card, ErrorBox, Input, Skeleton, cn } from "@/components/ui";
import { api, errMsg } from "@/lib/api";
import { download, rupees } from "@/lib/format";

type TStyle = { c: string; serif?: boolean; mono?: boolean; head: "left" | "center" | "band"; caps?: boolean; rule?: boolean; secRule?: boolean; small?: boolean; blurb: string };
export const TEMPLATES: Record<string, TStyle> = {
  classic: { c: "#111827", head: "left", caps: true, rule: true, blurb: "Clean and ATS-safe" },
  modern: { c: "#2563EB", head: "band", caps: true, blurb: "Blue banner header" },
  compact: { c: "#047857", head: "left", caps: true, rule: true, small: true, blurb: "Fits more on one page" },
  executive: { c: "#7C2D12", serif: true, head: "center", caps: true, rule: true, blurb: "Serif, senior roles" },
  elegant: { c: "#92400E", serif: true, head: "center", caps: true, secRule: true, blurb: "Refined serif" },
  creative: { c: "#DB2777", head: "band", caps: true, secRule: true, blurb: "Bold pink banner" },
  minimal: { c: "#374151", head: "left", blurb: "Quiet and simple" },
  tech: { c: "#059669", mono: true, head: "left", caps: true, secRule: true, small: true, blurb: "Monospace for engineers" },
};
const COLORS: Record<string, string> = Object.fromEntries(Object.entries(TEMPLATES).map(([k, v]) => [k, v.c]));
type Data = { name?: string; headline?: string; email?: string; phone?: string; location?: string; summary?: string; links?: string[]; skills?: string[];
  experience?: any[]; education?: any[]; projects?: any[] };

function Preview({ d, template, watermark }: { d: Data; template: string; watermark: boolean }) {
  const t = TEMPLATES[template] ?? TEMPLATES.classic, c = t.c;
  const H = ({ x }: { x: string }) => <h3 className={cn("mb-1 mt-4 pb-0.5 text-[11px] font-bold tracking-wider", t.caps && "uppercase", t.secRule && "border-b border-neutral-300")} style={{ color: c }}>{x}</h3>;
  const band = t.head === "band", centre = t.head === "center";
  return (
    <div className={cn("relative aspect-[1/1.414] w-full overflow-hidden rounded-lg bg-white p-7 leading-snug text-neutral-800 shadow-card", t.small ? "text-[9.5px]" : "text-[10.5px]", t.serif && "font-serif", t.mono && "font-mono")}>
      {watermark && <div className="pointer-events-none absolute inset-0 flex items-center justify-center"><span className="-rotate-45 text-3xl font-black text-black/5">Made with Hire Spark</span></div>}
      <div className={cn(band && "-mx-7 -mt-7 mb-2 px-7 py-4 text-white", centre && "text-center")} style={band ? { background: c } : undefined}>
        <h2 className="text-xl font-bold" style={band ? undefined : { color: c }}>{d.name || "Your Name"}</h2>{d.headline && <p className={band ? "text-white/90" : "text-neutral-600"}>{d.headline}</p>}
        <p className={band ? "text-white/80" : "text-neutral-500"}>{[d.email, d.phone, d.location, ...(d.links ?? [])].filter(Boolean).join(" | ")}</p></div>
      {t.rule && !band && <hr className="mt-1" style={{ borderColor: c }} />}
      {!!d.experience?.length && <><H x="Experience" />{d.experience.map((e, i) => <div key={i} className="mb-1.5"><b>{e.title}</b>, {e.company} <span className="text-neutral-500">({e.period})</span><p className="whitespace-pre-line">{e.description}</p></div>)}</>}
      {!!d.education?.length && <><H x="Education" />{d.education.map((e, i) => <p key={i}><b>{e.degree}</b> {e.field}, {e.institution} <span className="text-neutral-500">{e.years}</span>{e.grade && ` | ${e.grade}`}</p>)}</>}
      {!!d.projects?.length && <><H x="Projects" />{d.projects.map((p, i) => <p key={i}><b>{p.name}</b>: {p.description}</p>)}</>}
      {!!d.skills?.length && <><H x="Skills" /><p>{d.skills.join(", ")}</p></>}
    </div>
  );
}

function List({ title, items, set, fields, blank }: { title: string; items: any[]; set: (v: any[]) => void; fields: [string, string][]; blank: object }) {
  return (
    <div><div className="mb-2 flex items-center justify-between"><h3 className="text-sm font-semibold">{title}</h3><Button size="sm" variant="outline" onClick={() => set([...items, blank])}><Plus className="h-3.5 w-3.5" />Add</Button></div>
      {items.map((it, i) => (<div key={i} className="mb-2 grid gap-2 rounded-2xl bg-neutral-50 p-3 sm:grid-cols-2">{fields.map(([k, l]) => (
        <label key={k} className={cn("block text-[11px] font-semibold", k === "description" && "sm:col-span-2")}>{l}{k === "description" ? <textarea rows={3} value={it[k] ?? ""} onChange={(e) => set(items.map((x, j) => (j === i ? { ...x, [k]: e.target.value } : x)))} className="mt-1 w-full rounded-lg bg-white p-2 text-sm font-normal" />
          : <input value={it[k] ?? ""} onChange={(e) => set(items.map((x, j) => (j === i ? { ...x, [k]: e.target.value } : x)))} className="mt-1 w-full rounded-lg bg-white px-2.5 py-1.5 text-sm font-normal" />}</label>))}
        <button aria-label={`Remove ${title} entry`} onClick={() => set(items.filter((_, j) => j !== i))} className="justify-self-end rounded-full p-1.5 text-red-600 hover:bg-red-50 sm:col-span-2"><Trash2 className="h-3.5 w-3.5" /></button></div>))}</div>
  );
}

function Editor({ resume, access, onClose }: { resume: any; access: any; onClose: () => void }) {
  const qc = useQueryClient();
  const [title, setTitle] = useState(resume.title); const [template, setTemplate] = useState(resume.template); const [d, setD] = useState<Data>(resume.data); const [msg, setMsg] = useState(""); const [err, setErr] = useState("");
  const { buy, busy, err: payErr, modal } = usePurchase();
  const prices = useQuery({ queryKey: ["billing", "catalog"], queryFn: async () => (await api.get("/billing/catalog")).data });
  const price = prices.data?.products.find((p: any) => p.code === "resume_pro")?.price_paise;
  const set = (k: keyof Data, v: any) => setD({ ...d, [k]: v });
  const save = useMutation({ mutationFn: async () => (await api.put(`/resumes/${resume.id}`, { title, template, data: d })).data, onSuccess: () => { setMsg("Saved"); setErr(""); qc.invalidateQueries({ queryKey: ["resumes"] }); setTimeout(() => setMsg(""), 1500); }, onError: (e) => setErr(errMsg(e)) });
  const pdf = async () => { try { await save.mutateAsync(); await download(api, `/resumes/${resume.id}/pdf`, `${title}.pdf`); } catch (e) { setErr(errMsg(e)); } };
  const locked = (_t: string) => false; // every template is free; only the watermark is paid
  return (
    <div className="space-y-4 pt-6">
      <div className="flex flex-wrap items-center gap-3"><button onClick={onClose} className="text-sm text-neutral-500 hover:underline">← All resumes</button><input aria-label="Resume title" value={title} onChange={(e) => setTitle(e.target.value)} className="min-w-48 flex-1 rounded-full bg-white px-4 py-2 text-sm font-semibold shadow-card" />
        <span role="status" className="text-xs text-neutral-500">{msg}</span><Button variant="outline" loading={save.isPending} disabled={locked(template)} onClick={() => save.mutate()}><Save className="h-4 w-4" />Save</Button><Button onClick={pdf} disabled={locked(template)}><Download className="h-4 w-4" />Download PDF</Button></div>
      {(err || payErr) && <ErrorBox message={err || payErr} />}
      <div className="flex flex-wrap items-center gap-2">{Object.keys(COLORS).map((t) => <button key={t} title={TEMPLATES[t].blurb} onClick={() => setTemplate(t)} className={cn("flex items-center gap-1.5 rounded-full px-4 py-2 text-sm font-medium capitalize", template === t ? "bg-black text-white" : "bg-white hover:bg-neutral-100")}><span className="h-3 w-3 rounded-full" style={{ background: COLORS[t] }} />{t}{locked(t) && <Lock className="h-3 w-3" />}</button>)}
        {!access.pro ? <Button size="sm" variant="brand" loading={busy} onClick={() => buy("resume_pro")}>Remove watermark {price != null && `· ${rupees(price)}`}</Button> : <span className="text-xs font-medium text-emerald-700">Watermark removed ✓</span>}
        {!access.pro && <span className="text-xs text-neutral-500">All templates are free. PDFs carry a small "Made with Hire Spark" watermark until you remove it (one-time payment).</span>}</div>
      <div className="grid gap-5 lg:grid-cols-[1fr_420px]">
        <Card className="space-y-5 p-6">
          <div className="grid gap-3 sm:grid-cols-2">{([["name", "Full name"], ["headline", "Headline"], ["email", "Email"], ["phone", "Phone"], ["location", "Location"]] as const).map(([k, l]) => <Input key={k} label={l} value={(d[k] as string) ?? ""} onChange={(e) => set(k, e.target.value)} />)}
            <Input label="Links (comma separated)" value={(d.links ?? []).join(", ")} onChange={(e) => set("links", e.target.value.split(",").map((x) => x.trim()).filter(Boolean))} /></div>
          <label className="block text-xs font-semibold">Summary<textarea rows={4} value={d.summary ?? ""} onChange={(e) => set("summary", e.target.value)} className="mt-1.5 w-full rounded-xl bg-neutral-100 p-3 text-sm font-normal" /></label>
          <Input label="Skills (comma separated)" value={(d.skills ?? []).join(", ")} onChange={(e) => set("skills", e.target.value.split(",").map((x) => x.trim()).filter(Boolean))} />
          <List title="Experience" items={d.experience ?? []} set={(v) => set("experience", v)} blank={{}} fields={[["title", "Title"], ["company", "Company"], ["period", "Period"], ["description", "Description (one bullet per line)"]]} />
          <List title="Education" items={d.education ?? []} set={(v) => set("education", v)} blank={{}} fields={[["degree", "Degree"], ["field", "Field"], ["institution", "Institution"], ["years", "Years"], ["grade", "Grade (82% or 8.4 CGPA)"]]} />
          <List title="Projects" items={d.projects ?? []} set={(v) => set("projects", v)} blank={{}} fields={[["name", "Name"], ["description", "Description"]]} /></Card>
        <div className="lg:sticky lg:top-4 lg:self-start"><p className="mb-2 text-xs font-semibold text-neutral-500">Live preview</p><Preview d={d} template={template} watermark={!access.pro} /></div></div>
      {modal}
    </div>
  );
}

export default function ResumeMaker() {
  const qc = useQueryClient();
  const list = useQuery({ queryKey: ["resumes"], queryFn: async () => (await api.get<any[]>("/resumes")).data });
  const access = useQuery({ queryKey: ["resumes", "access"], queryFn: async () => (await api.get("/resumes/access")).data });
  const [open, setOpen] = useState<any>(null); const [err, setErr] = useState("");
  const create = useMutation({ mutationFn: async () => { const pre = (await api.get("/resumes/prefill")).data; return (await api.post("/resumes", { title: "My resume", template: "classic", data: pre })).data; }, onSuccess: (r) => { qc.invalidateQueries({ queryKey: ["resumes"] }); setOpen(r); }, onError: (e) => setErr(errMsg(e)) });
  const del = useMutation({ mutationFn: (id: number) => api.delete(`/resumes/${id}`), onSuccess: () => qc.invalidateQueries({ queryKey: ["resumes"] }) });
  if (open && access.data) return <Editor resume={open} access={access.data} onClose={() => setOpen(null)} />;
  return (
    <div className="mx-auto max-w-4xl space-y-5 pt-6">
      <div className="flex flex-wrap items-center justify-between gap-3"><div><h1 className="text-2xl font-semibold">Resume maker</h1><p className="text-sm text-neutral-600">Build a clean, ATS-friendly resume from your profile in a minute.</p></div><Button loading={create.isPending} onClick={() => create.mutate()}><FilePlus2 className="h-4 w-4" />New resume</Button></div>
      {err && <ErrorBox message={err} />}
      {list.isLoading ? <Skeleton className="h-40" /> : list.data?.length ? <div className="grid gap-4 sm:grid-cols-2">{list.data.map((r) => (
        <Card key={r.id} className="flex items-center gap-4 p-5"><span className="h-12 w-1.5 rounded-full" style={{ background: COLORS[r.template] }} /><div className="min-w-0 flex-1"><p className="truncate font-semibold">{r.title}</p><p className="text-xs capitalize text-neutral-500">{r.template} template</p></div>
          <Button size="sm" variant="outline" onClick={() => setOpen(r)}>Edit</Button><button aria-label={`Delete ${r.title}`} onClick={() => confirm("Delete this resume?") && del.mutate(r.id)} className="rounded-full p-2 text-red-600 hover:bg-red-50"><Trash2 className="h-4 w-4" /></button></Card>))}</div>
        : <Card className="py-14 text-center"><p className="font-semibold">No resumes yet</p><p className="mt-1 text-sm text-neutral-500">Create one and we'll fill it in from your profile.</p></Card>}
    </div>
  );
}
