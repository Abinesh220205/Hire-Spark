import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Award, Briefcase, Camera, Download, Eye, FileUp, FolderGit2, GraduationCap, Code2, Globe, Link2, Lock, MapPin, Pencil, Plus, Sparkles, Trash2 } from "lucide-react";
import { useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ActivitySection, FeaturedSection, ServicesSection } from "@/components/ProfileExtras";
import { Badges, ConnectBtn, FollowBtn, MessageBtn } from "@/components/social";
import { Avatar, Badge, Button, Card, ErrorBox, Input, Modal, Select, Skeleton } from "@/components/ui";
import { Me, api, assetUrl, errMsg } from "@/lib/api";
import { useAuth } from "@/lib/auth";

const ACCENTS = ["#2563eb", "#7c3aed", "#db2777", "#ea580c", "#059669", "#0891b2", "#334155"];
const gradeText = (e: any) => (e.score == null ? null : e.grade_type === "percentage" ? `${e.score}%` : `${e.score} / ${e.grade_max ?? 10} CGPA`);

type Field = { k: string; l: string; type?: string; optional?: boolean; select?: [string, string][]; area?: boolean };
const SECTIONS: Record<string, { title: string; icon: any; fields: Field[] }> = {
  experience: { title: "Experience", icon: Briefcase, fields: [{ k: "title", l: "Title" }, { k: "company", l: "Company" }, { k: "start_date", l: "Start (e.g. Jan 2024)", optional: true }, { k: "end_date", l: "End (blank = present)", optional: true }, { k: "description", l: "Description", optional: true, area: true }] },
  education: { title: "Education", icon: GraduationCap, fields: [{ k: "institution", l: "Institution" }, { k: "degree", l: "Degree" }, { k: "field", l: "Field of study", optional: true }, { k: "start_year", l: "Start year", type: "number", optional: true }, { k: "end_year", l: "End year", type: "number", optional: true },
    { k: "grade_type", l: "Grade type", optional: true, select: [["", "Not shown"], ["percentage", "Percentage (%)"], ["cgpa", "CGPA"]] }, { k: "score", l: "Score (e.g. 82.5 or 8.4)", type: "number", optional: true }, { k: "grade_max", l: "CGPA scale (10 or 4)", type: "number", optional: true }] },
  projects: { title: "Projects", icon: FolderGit2, fields: [{ k: "title", l: "Title" }, { k: "url", l: "URL", optional: true }, { k: "description", l: "Description", optional: true, area: true }] },
  certifications: { title: "Certifications", icon: Award, fields: [{ k: "name", l: "Name" }, { k: "issuer", l: "Issuer", optional: true }, { k: "year", l: "Year", type: "number", optional: true }] },
};

function ItemModal({ kind, item, open, onClose, onDone }: { kind: string; item?: any; open: boolean; onClose: () => void; onDone: () => void }) {
  const cfg = SECTIONS[kind];
  const [v, setV] = useState<Record<string, string>>({});
  const [err, setErr] = useState("");
  const init = () => setV(Object.fromEntries(cfg.fields.map((f) => [f.k, item?.[f.k] == null ? "" : String(item[f.k])])));
  const save = useMutation({
    mutationFn: () => {
      const body = Object.fromEntries(cfg.fields.map((f) => [f.k, v[f.k] === "" || v[f.k] == null ? null : f.type === "number" ? Number(v[f.k]) : v[f.k]]));
      return item ? api.put(`/users/me/${kind}/${item.id}`, body) : api.post(`/users/me/${kind}`, body);
    },
    onSuccess: () => { onClose(); onDone(); }, onError: (e) => setErr(errMsg(e)),
  });
  return (
    <Modal open={open} onClose={onClose} title={`${item ? "Edit" : "Add"} ${cfg.title.toLowerCase().replace(/s$/, "")}`}>
      <form onSubmit={(e) => { e.preventDefault(); save.mutate(); }} className="space-y-3" ref={(el) => { if (el && !el.dataset.init) { el.dataset.init = "1"; init(); } }}>
        {cfg.fields.map((f) => f.select ? <Select key={f.k} label={f.l} value={v[f.k] ?? ""} onChange={(e) => setV({ ...v, [f.k]: e.target.value })}>{f.select.map(([a, b]) => <option key={a} value={a}>{b}</option>)}</Select>
          : f.area ? <label key={f.k} className="block text-xs font-semibold">{f.l}<textarea rows={3} value={v[f.k] ?? ""} onChange={(e) => setV({ ...v, [f.k]: e.target.value })} className="mt-1.5 w-full rounded-xl bg-neutral-100 p-3 text-sm font-normal" /></label>
          : <Input key={f.k} label={f.l} type={f.type ?? "text"} step={f.type === "number" ? "any" : undefined} required={!f.optional} value={v[f.k] ?? ""} onChange={(e) => setV({ ...v, [f.k]: e.target.value })} />)}
        {err && <ErrorBox message={err} />}<Button type="submit" loading={save.isPending} className="w-full">Save</Button></form>
    </Modal>
  );
}

function Section({ kind, items, mine, onDone }: { kind: string; items: any[]; mine: boolean; onDone: () => void }) {
  const cfg = SECTIONS[kind];
  const [modal, setModal] = useState<{ item?: any } | null>(null);
  const del = useMutation({ mutationFn: (id: number) => api.delete(`/users/me/${kind}/${id}`), onSuccess: onDone });
  if (!mine && !items.length) return null;
  const Icon = cfg.icon;
  return (
    <Card className="p-6">
      <div className="mb-4 flex items-center justify-between"><h2 className="flex items-center gap-2 font-semibold"><Icon className="h-4 w-4 text-neutral-500" />{cfg.title}</h2>
        {mine && <Button size="sm" variant="outline" onClick={() => setModal({})} aria-label={`Add ${cfg.title}`}><Plus className="h-3.5 w-3.5" />Add</Button>}</div>
      {items.length ? <div className="space-y-4">{items.map((e) => (
        <div key={e.id} className="group flex gap-3"><span className="mt-1 h-2.5 w-2.5 shrink-0 rounded-full bg-neutral-300" />
          <div className="min-w-0 flex-1 text-sm">
            {kind === "experience" && <><b>{e.title}</b><p className="text-neutral-700">{e.company}</p><p className="text-xs text-neutral-500">{e.start_date} – {e.end_date || "Present"}</p>{e.description && <p className="mt-1 whitespace-pre-line text-neutral-600">{e.description}</p>}</>}
            {kind === "education" && <><b>{e.institution}</b><p className="text-neutral-700">{e.degree}{e.field && `, ${e.field}`}</p><p className="text-xs text-neutral-500">{e.start_year} – {e.end_year}</p>
              {gradeText(e) && <span className="mt-1 inline-block rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-semibold text-emerald-700">{gradeText(e)}</span>}</>}
            {kind === "projects" && <><b>{e.title}</b>{e.url && <a href={e.url} target="_blank" rel="noreferrer noopener" className="ml-2 text-xs text-blue-700 underline">View</a>}<p className="text-neutral-600">{e.description}</p></>}
            {kind === "certifications" && <><b>{e.name}</b><p className="text-xs text-neutral-500">{[e.issuer, e.year].filter(Boolean).join(" · ")}</p></>}
          </div>
          {mine && <div className="flex shrink-0 gap-1 opacity-60 group-hover:opacity-100"><button aria-label="Edit" onClick={() => setModal({ item: e })} className="rounded-full p-1.5 hover:bg-neutral-100"><Pencil className="h-3.5 w-3.5" /></button>
            <button aria-label="Delete" onClick={() => confirm("Delete this entry?") && del.mutate(e.id)} className="rounded-full p-1.5 text-red-600 hover:bg-red-50"><Trash2 className="h-3.5 w-3.5" /></button></div>}
        </div>))}</div> : <p className="text-sm text-neutral-500">Nothing added yet.</p>}
      {modal && <ItemModal key={modal.item?.id ?? "new"} kind={kind} item={modal.item} open onClose={() => setModal(null)} onDone={onDone} />}
    </Card>
  );
}

function Viewers() {
  const [days, setDays] = useState(30);
  const v = useQuery({ queryKey: ["profile-views", days], queryFn: async () => (await api.get("/users/me/views", { params: { days } })).data });
  if (!v.data) return null;
  const max = Math.max(1, ...v.data.series.map((s: any) => s.views));
  return (
    <Card className="p-6">
      <div className="mb-3 flex items-center justify-between"><h2 className="flex items-center gap-2 font-semibold"><Eye className="h-4 w-4 text-neutral-500" />Who viewed your profile</h2>
        <select aria-label="Period" value={days} onChange={(e) => setDays(Number(e.target.value))} className="rounded-full bg-neutral-100 px-3 py-1 text-xs"><option value={7}>7 days</option><option value={30}>30 days</option><option value={90}>90 days</option></select></div>
      <div className="mb-3 flex gap-6 text-sm"><div><b className="text-2xl">{v.data.total}</b><p className="text-xs text-neutral-500">Profile views</p></div><div><b className="text-2xl">{v.data.recruiters}</b><p className="text-xs text-neutral-500">From recruiters</p></div><div><b className="text-2xl">{v.data.companies}</b><p className="text-xs text-neutral-500">Companies</p></div></div>
      {!!v.data.series.length && <div className="flex h-14 items-end gap-0.5" aria-label="Views per day">{v.data.series.map((s: any) => <div key={s.day} title={`${s.day}: ${s.views}`} className="flex-1 rounded-t bg-blue-500/70" style={{ height: `${(s.views / max) * 100}%`, minHeight: 3 }} />)}</div>}
      {v.data.unlocked ? (v.data.viewers.length ? <ul className="mt-4 divide-y divide-neutral-100">{v.data.viewers.map((x: any, i: number) => (
        <li key={i} className="flex items-center gap-3 py-2.5 text-sm"><Avatar name={x.full_name} url={x.avatar_url} size={36} /><div className="min-w-0 flex-1">{x.user_id ? <Link to={`/profile/${x.user_id}`} className="font-medium hover:underline">{x.full_name}</Link> : <span className="font-medium text-neutral-600">{x.full_name}</span>}<p className="truncate text-xs text-neutral-500">{x.company ? x.company.name : x.headline}</p></div><span className="text-xs text-neutral-400">{new Date(x.at).toLocaleDateString("en-GB", { day: "numeric", month: "short" })}</span></li>))}</ul> : <p className="mt-3 text-sm text-neutral-500">No visitors in this period yet.</p>)
        : <div className="mt-4 flex items-center gap-3 rounded-2xl bg-gradient-to-r from-amber-50 to-orange-50 p-4"><Lock className="h-5 w-5 shrink-0 text-amber-700" /><p className="flex-1 text-xs text-amber-900">See exactly who looked at your profile, including recruiters and companies.</p><Link to="/billing"><Button size="sm">Unlock</Button></Link></div>}
    </Card>
  );
}

export default function Profile() {
  const { id } = useParams();
  const { me: self } = useAuth();
  const qc = useQueryClient();
  const mine = !id || Number(id) === self?.id;
  const q = useQuery({ queryKey: ["profile", id ?? "me"], queryFn: async () => (await api.get<Me>(mine ? "/users/me" : `/users/${id}`)).data });
  const [edit, setEdit] = useState(false);
  const [form, setForm] = useState<any>({});
  const fileRef = useRef<HTMLInputElement>(null); const avatarRef = useRef<HTMLInputElement>(null); const coverRef = useRef<HTMLInputElement>(null);
  const [err, setErr] = useState("");
  const refresh = () => { qc.invalidateQueries({ queryKey: ["profile"] }); qc.invalidateQueries({ queryKey: ["me"] }); };
  const save = useMutation({
    mutationFn: () => api.put("/users/me", { ...form, languages: typeof form.languages === "string" ? form.languages.split(",").map((s: string) => s.trim()).filter(Boolean) : undefined,
      skills: typeof form.skills === "string" ? form.skills.split(",").map((s: string) => s.trim()).filter(Boolean) : undefined }),
    onSuccess: () => { setEdit(false); setErr(""); refresh(); }, onError: (e) => setErr(errMsg(e)),
  });
  const quick = useMutation({ mutationFn: (b: object) => api.put("/users/me", b), onSuccess: refresh });
  const upload = useMutation({ mutationFn: async (f: File) => { const fd = new FormData(); fd.append("file", f); return api.post("/users/me/resume", fd); }, onSuccess: refresh, onError: (e) => setErr(errMsg(e)) });
  const uploadImg = useMutation({ mutationFn: async ({ kind, f }: { kind: "avatar" | "cover"; f: File }) => { const fd = new FormData(); fd.append("file", f); return api.post(`/users/me/${kind}`, fd); }, onSuccess: refresh, onError: (e) => setErr(errMsg(e)) });
  const download = async (rid: number, name: string) => {
    const r = await api.get(`/users/me/resume/${rid}`, { responseType: "blob" });
    const a = document.createElement("a"); a.href = URL.createObjectURL(r.data); a.download = name; a.click(); URL.revokeObjectURL(a.href);
  };
  if (q.isLoading) return <div className="space-y-4 pt-6"><Skeleton className="h-60" /><Skeleton className="h-40" /></div>;
  if (q.isError || !q.data) return <ErrorBox message={errMsg(q.error, "Profile not found")} />;
  const p = q.data;
  const accent = p.accent ?? "#2563eb";
  const status = p.connection_status ?? "none";
  return (
    <div className="mx-auto grid max-w-6xl gap-5 pt-6 lg:grid-cols-[1fr_300px]">
      <div className="min-w-0 space-y-4">
        <Card className="overflow-hidden p-0">
          <div className="relative h-40 sm:h-48" style={p.cover_url ? { backgroundImage: `url(${assetUrl(p.cover_url)})`, backgroundSize: "cover", backgroundPosition: "center" } : { background: `linear-gradient(120deg, ${accent}, #0f172a 85%)` }}>
            {mine && <><input ref={coverRef} hidden type="file" accept="image/png,image/jpeg,image/webp" onChange={(e) => e.target.files?.[0] && uploadImg.mutate({ kind: "cover", f: e.target.files[0] })} />
              <button aria-label="Change cover image" onClick={() => coverRef.current?.click()} className="absolute right-3 top-3 rounded-full bg-white/90 p-2 shadow hover:bg-white"><Camera className="h-4 w-4" /></button></>}</div>
          <div className="relative px-6 pb-6">
            <div className="relative -mt-14 w-fit rounded-full border-4 border-white bg-white"><Avatar name={p.full_name} url={p.avatar_url} size={104} />
              {mine && <><input ref={avatarRef} hidden type="file" accept="image/png,image/jpeg,image/webp" onChange={(e) => e.target.files?.[0] && uploadImg.mutate({ kind: "avatar", f: e.target.files[0] })} />
                <button aria-label="Change profile picture" onClick={() => avatarRef.current?.click()} className="absolute bottom-1 right-1 rounded-full bg-black p-1.5 text-white"><Camera className="h-3.5 w-3.5" /></button></>}</div>
            <div className="mt-3 flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0"><h1 className="flex flex-wrap items-center gap-2 text-2xl font-semibold">{p.full_name}
                {p.featured && <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 px-2 py-0.5 text-[11px] font-bold text-amber-800"><Sparkles className="h-3 w-3" />Featured</span>}
                {p.open_to_work && <Badge tone="green">Open to work</Badge>}</h1>
                <p className="mt-0.5 text-neutral-700">{p.headline ?? (mine ? "Add a headline so people know what you do" : "")}</p>
                {p.company && <p className="mt-1 text-sm"><Link to={`/companies/${p.company.id}`} className="font-medium hover:underline">{p.company.name}</Link> <Badges list={p.company.badges} max={2} /></p>}
                <p className="mt-1.5 flex flex-wrap items-center gap-x-3 text-xs text-neutral-500">{p.location && <span className="flex items-center gap-1"><MapPin className="h-3 w-3" />{p.location}</span>}
                  <b className="text-neutral-800">{p.connections}</b> connections{p.show_followers !== false && <><span><b className="text-neutral-800">{p.followers ?? 0}</b> followers</span></>}
                  {!!p.mutual_connections && <span>{p.mutual_connections} mutual</span>}</p></div>
              {mine ? <Button variant="outline" onClick={() => { setForm({ full_name: p.full_name, headline: p.headline ?? "", about: p.about ?? "", location: p.location ?? "", skills: p.skills.join(", "), languages: (p.languages ?? []).join(", "), phone: p.phone ?? "", portfolio_url: p.portfolio_url ?? "", github_url: p.github_url ?? "", linkedin_url: p.linkedin_url ?? "", open_to_work: !!p.open_to_work, accent }); setEdit(true); }}><Pencil className="h-4 w-4" /> Edit profile</Button>
                : <div className="flex flex-wrap gap-2"><ConnectBtn userId={p.id} status={status} /><FollowBtn userId={p.id} following={p.following === true} /><MessageBtn userId={p.id} status={status} /></div>}</div>
            {mine && <div className="mt-4 flex flex-wrap items-center gap-3 border-t border-neutral-100 pt-3 text-xs"><label className="flex cursor-pointer items-center gap-2"><input type="checkbox" checked={!!p.open_to_work} onChange={(e) => quick.mutate({ open_to_work: e.target.checked })} />Open to work (recruiters can see this)</label>
              <span className="ml-auto flex items-center gap-1.5">Theme {ACCENTS.map((c) => <button key={c} aria-label={`Use colour ${c}`} onClick={() => quick.mutate({ accent: c })} className="h-5 w-5 rounded-full ring-offset-2 hover:scale-110" style={{ background: c, boxShadow: c === accent ? `0 0 0 2px #fff, 0 0 0 4px ${c}` : undefined }} />)}</span></div>}
            {err && <p role="status" className="mt-2 text-xs text-red-600">{err}</p>}
          </div>
        </Card>
        {p.limited ? <Card className="p-6 text-center"><Lock className="mx-auto mb-2 h-6 w-6 text-neutral-400" /><p className="font-semibold">Connect to see the full profile</p><p className="mt-1 text-sm text-neutral-500">{p.full_name.split(" ")[0]} shares experience, education and skills with connections.</p></Card> : (<>
          {(p.about || mine) && <Card className="p-6"><h2 className="mb-2 font-semibold">About</h2><p className="whitespace-pre-line text-sm text-neutral-700">{p.about || "Write a short summary about yourself."}</p>
            <div className="mt-3 flex flex-wrap gap-3 text-xs">{([["Portfolio", p.portfolio_url, Globe], ["GitHub", p.github_url, Code2], ["LinkedIn", p.linkedin_url, Link2]] as const).map(([l, u, I]) => u && <a key={l} href={u} target="_blank" rel="noreferrer noopener" className="flex items-center gap-1 rounded-full bg-neutral-100 px-3 py-1 font-medium hover:bg-neutral-200"><I className="h-3 w-3" />{l}</a>)}</div></Card>}
          <FeaturedSection items={p.featured_items ?? []} mine={mine} onDone={refresh} />
          <ActivitySection userId={p.id} />
          <Section kind="experience" items={p.experience} mine={mine} onDone={refresh} />
          <Section kind="education" items={p.education} mine={mine} onDone={refresh} />
          <Card className="p-6"><h2 className="mb-3 font-semibold">Skills</h2>{p.skills.length ? <div className="flex flex-wrap gap-2">{p.skills.map((s) => <Badge key={s} tone="blue" className="px-3 py-1 text-xs">{s}</Badge>)}</div> : <p className="text-sm text-neutral-500">{mine ? "Add skills with Edit profile, or upload a resume and we'll detect them." : "No skills listed."}</p>}
            {!!p.languages?.length && <p className="mt-3 text-xs text-neutral-500">Languages: {p.languages.join(", ")}</p>}</Card>
          <ServicesSection items={p.services ?? []} mine={mine} onDone={refresh} />
          <Section kind="projects" items={p.projects} mine={mine} onDone={refresh} />
          <Section kind="certifications" items={p.certifications} mine={mine} onDone={refresh} />
          {mine && <Card className="p-6"><div className="mb-3 flex items-center justify-between"><h2 className="font-semibold">Resumes</h2><span className="flex gap-2"><Link to="/resume-maker"><Button size="sm" variant="outline">Resume maker</Button></Link>
            <input ref={fileRef} hidden type="file" accept=".pdf,.docx" onChange={(e) => e.target.files?.[0] && upload.mutate(e.target.files[0])} /><Button size="sm" variant="outline" loading={upload.isPending} onClick={() => fileRef.current?.click()}><FileUp className="h-3.5 w-3.5" />Upload</Button></span></div>
            {p.resumes.length ? <ul className="space-y-2">{p.resumes.map((r) => <li key={r.id} className="flex items-center justify-between rounded-xl bg-neutral-50 px-3 py-2 text-sm"><span className="truncate">{r.filename}</span><button aria-label={`Download ${r.filename}`} onClick={() => download(r.id, r.filename)} className="rounded-full p-1.5 hover:bg-neutral-200"><Download className="h-4 w-4" /></button></li>)}</ul> : <p className="text-sm text-neutral-500">No resume uploaded.</p>}</Card>}
        </>)}
      </div>
      <aside className="space-y-4 lg:sticky lg:top-4 lg:self-start">
        {mine && p.strength && <Card className="p-5"><h2 className="mb-3 text-sm font-semibold">Profile strength</h2>
          <div className="mb-3 flex items-center gap-4"><svg viewBox="0 0 36 36" className="h-16 w-16 -rotate-90" aria-label={`${p.strength.percent}% complete`}><circle cx="18" cy="18" r="15.9" fill="none" stroke="#e5e7eb" strokeWidth="3.5" /><circle cx="18" cy="18" r="15.9" fill="none" stroke={accent} strokeWidth="3.5" strokeLinecap="round" strokeDasharray={`${p.strength.percent} 100`} /></svg><div><b className="text-2xl">{p.strength.percent}%</b><p className="text-xs text-neutral-500">{p.strength.percent >= 80 ? "All-star profile" : "Keep going"}</p></div></div>
          {!!p.strength.todo.length && <ul className="space-y-1 text-xs text-neutral-600">{p.strength.todo.slice(0, 5).map((t) => <li key={t} className="flex gap-1.5"><Plus className="mt-0.5 h-3 w-3 shrink-0 text-neutral-400" />{t}</li>)}</ul>}</Card>}
        {mine && <Viewers />}
        {mine && <Card className="p-5"><h2 className="mb-2 text-sm font-semibold">Boost your reach</h2><p className="mb-3 text-xs text-neutral-500">Appear first when recruiters search for talent.</p><Link to="/billing"><Button size="sm" className="w-full">See plans</Button></Link></Card>}
      </aside>
      <Modal open={edit} onClose={() => setEdit(false)} title="Edit profile" wide>
        <form onSubmit={(e) => { e.preventDefault(); save.mutate(); }} className="space-y-3">
          {([["full_name", "Full name"], ["headline", "Headline"], ["location", "Location"], ["phone", "Phone"], ["skills", "Skills (comma separated)"], ["languages", "Languages (comma separated)"], ["portfolio_url", "Portfolio URL"], ["github_url", "GitHub URL"], ["linkedin_url", "LinkedIn URL"]] as const).map(([k, l]) => <Input key={k} label={l} value={form[k] ?? ""} onChange={(e) => setForm({ ...form, [k]: e.target.value })} />)}
          <label className="block text-xs font-semibold">About<textarea rows={5} value={form.about ?? ""} onChange={(e) => setForm({ ...form, about: e.target.value })} className="mt-1.5 w-full rounded-xl bg-neutral-100 p-3 text-sm font-normal" /></label>
          {err && <ErrorBox message={err} />}<Button type="submit" loading={save.isPending} className="w-full">Save changes</Button></form></Modal>
    </div>
  );
}
