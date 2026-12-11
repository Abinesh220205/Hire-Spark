import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Lock, Plus, Search, Sparkles, Trophy } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Badge, Button, Card, Empty, ErrorBox, Input, Modal, Select, Skeleton, MODE_LABEL, cn, fmtDate, label } from "@/components/ui";
import { JobReports } from "@/components/JobReports";
import { QuestionManager } from "@/components/QuestionManager";
import { RoundBoard } from "@/components/RoundBoard";
import { RecordingPlayer } from "@/components/JobReports";
import { Application, Job, STAGES, STAGE_LABEL, api, errMsg } from "@/lib/api";
import { Avatar } from "@/components/ui";

function NewJob({ open, onClose }: { open: boolean; onClose: () => void }) {
  const qc = useQueryClient();
  const [f, setF] = useState<any>({ title: "", description: "", location: "", work_mode: "onsite", employment_type: "full_time", experience_level: "fresher", min_experience_years: 0, salary_min: "", salary_max: "", role_track: "Software Engineer", skills: "", vacancies: 1, apply_start: "", apply_deadline: "", interview_mode: "online" });
  const [err, setErr] = useState("");
  const save = useMutation({
    mutationFn: () => api.post("/jobs", { ...f, min_experience_years: Number(f.min_experience_years) || 0, salary_min: f.salary_min ? Number(f.salary_min) : null, salary_max: f.salary_max ? Number(f.salary_max) : null, skills: f.skills.split(",").map((s: string) => s.trim()).filter(Boolean),
      vacancies: Math.max(1, Number(f.vacancies) || 1), interview_mode: f.interview_mode,
      apply_start: f.apply_start ? `${f.apply_start}T00:00:00+05:30` : null, apply_deadline: f.apply_deadline ? `${f.apply_deadline}T23:59:59+05:30` : null }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["recruiter-jobs"] }); onClose(); }, onError: (e) => setErr(errMsg(e)),
  });
  const set = (k: string, v: any) => setF({ ...f, [k]: v });
  return (
    <Modal open={open} onClose={onClose} title="Publish a job" wide>
      <form onSubmit={(e) => { e.preventDefault(); save.mutate(); }} className="grid gap-3 sm:grid-cols-2">
        <div className="sm:col-span-2"><Input label="Job title" required value={f.title} onChange={(e) => set("title", e.target.value)} /></div>
        <label className="block text-xs font-semibold sm:col-span-2">Description<textarea required minLength={20} rows={4} value={f.description} onChange={(e) => set("description", e.target.value)} className="mt-1.5 w-full rounded-xl bg-neutral-100 p-3 text-sm font-normal" /></label>
        <Input label="Location" required value={f.location} onChange={(e) => set("location", e.target.value)} />
        <Input label="Required skills (comma separated)" value={f.skills} onChange={(e) => set("skills", e.target.value)} />
        <Select label="Work mode" value={f.work_mode} onChange={(e) => set("work_mode", e.target.value)}><option value="onsite">Onsite</option><option value="hybrid">Hybrid</option><option value="remote">Remote</option></Select>
        <Select label="Employment type" value={f.employment_type} onChange={(e) => set("employment_type", e.target.value)}>{["full_time", "part_time", "contract", "internship", "freelance"].map((x) => <option key={x} value={x}>{label(x)}</option>)}</Select>
        <Select label="Experience level" value={f.experience_level} onChange={(e) => set("experience_level", e.target.value)}>{["fresher", "junior", "mid", "senior"].map((x) => <option key={x} value={x}>{label(x)}</option>)}</Select>
        <Select label="Technical test track" value={f.role_track} onChange={(e) => set("role_track", e.target.value)}>{["Python Developer", "Backend Developer", "Java Developer", "Full Stack Developer", "Data Analyst", "AI/ML Engineer", "Software Engineer"].map((x) => <option key={x}>{x}</option>)}</Select>
        <Input label="Min experience (years)" type="number" min={0} step={0.5} value={f.min_experience_years} onChange={(e) => set("min_experience_years", e.target.value)} />
        <Input label="Salary min (₹/year)" type="number" min={0} value={f.salary_min} onChange={(e) => set("salary_min", e.target.value)} />
        <Input label="Salary max (₹/year)" type="number" min={0} value={f.salary_max} onChange={(e) => set("salary_max", e.target.value)} />
        <Input label="Number of vacancies" type="number" min={1} value={f.vacancies} onChange={(e) => set("vacancies", e.target.value)} />
        <Select label="Interview option" value={f.interview_mode} onChange={(e) => set("interview_mode", e.target.value)}><option value="online">Online (AI + video call)</option><option value="onsite">Onsite</option><option value="both">Online or onsite</option></Select>
        <Input label="Applications open (date)" type="date" value={f.apply_start} onChange={(e) => set("apply_start", e.target.value)} />
        <Input label="Applications close (date)" type="date" value={f.apply_deadline} min={f.apply_start || undefined} onChange={(e) => set("apply_deadline", e.target.value)} />
        {err && <div className="sm:col-span-2"><ErrorBox message={err} /></div>}
        <Button type="submit" loading={save.isPending} className="sm:col-span-2">Publish</Button>
      </form>
    </Modal>
  );
}

function Applicants({ job }: { job: Job }) {
  const qc = useQueryClient();
  const list = useQuery({ queryKey: ["applicants", job.id], queryFn: async () => (await api.get<Application[]>(`/applications/job/${job.id}`)).data });
  const [err, setErr] = useState("");
  const [review, setReview] = useState<Application | null>(null);
  const move = useMutation({
    mutationFn: ({ id, stage, note }: { id: number; stage: string; note?: string }) => api.patch(`/applications/${id}/status`, { stage, note }),
    onSuccess: () => { setErr(""); qc.invalidateQueries({ queryKey: ["applicants", job.id] }); qc.invalidateQueries({ queryKey: ["analytics"] }); }, onError: (e) => setErr(errMsg(e)),
  });
  const download = async (a: Application) => {
    const r = await api.get(`/applications/${a.id}/resume`, { responseType: "blob" });
    const el = document.createElement("a"); el.href = URL.createObjectURL(r.data); el.download = `${a.candidate?.full_name ?? "resume"}.pdf`; el.click(); URL.revokeObjectURL(el.href);
  };
  if (list.isLoading) return <Skeleton className="h-24" />;
  if (!list.data?.length) return <p className="py-3 text-sm text-neutral-500">No applicants yet.</p>;
  return (
    <div className="space-y-3">
      {err && <ErrorBox message={err} />}
      {list.data.map((a) => (
        <div key={a.id} className="rounded-2xl bg-neutral-50 p-4">
          <div className="flex flex-wrap items-center gap-3"><div className="min-w-0 flex-1"><b>{a.candidate?.full_name}</b><p className="text-xs text-neutral-500">{a.candidate?.email}</p></div>
            <Badge tone={(a.ats_score ?? 0) >= 75 ? "green" : (a.ats_score ?? 0) >= 50 ? "amber" : "red"}>ATS {a.ats_score}%</Badge><Badge tone="blue">{STAGE_LABEL[a.stage]}</Badge>
            <Button size="sm" variant="outline" onClick={() => download(a)}>Resume</Button><Button size="sm" variant="outline" onClick={() => setReview(a)}>Review</Button>
            <select aria-label={`Move ${a.candidate?.full_name} to stage`} value="" onChange={(e) => {
              const stage = e.target.value; if (!stage) return;
              const note = stage === "rejected" ? prompt("Feedback for the candidate (required):") ?? "" : prompt("Optional note for the candidate:") ?? undefined;
              if (stage === "rejected" && !note) return;
              move.mutate({ id: a.id, stage, note: note || undefined });
            }} className="rounded-full bg-black px-3 py-1.5 text-xs text-white">
              <option value="">Move to…</option>{[...STAGES, "rejected"].map((s) => <option key={s} value={s}>{STAGE_LABEL[s]}</option>)}</select></div>
          {a.ats_result && <p className="mt-2 text-xs text-neutral-600">✅ {a.ats_result.matching_skills.join(", ") || "—"} · ❌ missing: {a.ats_result.missing_skills.join(", ") || "none"}</p>}
        </div>))}
      {review && <ReviewModal a={review} onClose={() => setReview(null)} />}
    </div>
  );
}

function ScheduleForm({ applicationId, onMsg }: { applicationId: number; onMsg: (m: string) => void }) {
  const qc = useQueryClient();
  const [when, setWhen] = useState(""); const [mode, setMode] = useState("ai"); const [loc, setLoc] = useState(""); const [note, setNote] = useState(""); const [dur, setDur] = useState(30);
  const save = useMutation({
    mutationFn: () => api.post(`/interviews/application/${applicationId}/schedule`, { scheduled_at: new Date(when).toISOString(), mode, duration_minutes: dur, location: loc || undefined, note: note || undefined }),
    onSuccess: () => { onMsg("Interview scheduled. The candidate was notified by email and in-app."); setWhen(""); qc.invalidateQueries({ queryKey: ["schedule"] }); }, onError: (e) => onMsg(errMsg(e)),
  });
  return (
    <section><h3 className="mb-1 font-semibold">Schedule an interview</h3>
      <form onSubmit={(e) => { e.preventDefault(); save.mutate(); }} className="grid gap-2 sm:grid-cols-2">
        <label className="text-xs font-semibold">Date & time<input type="datetime-local" required value={when} onChange={(e) => setWhen(e.target.value)} className="mt-1 w-full rounded-xl bg-neutral-100 px-3 py-2 text-sm font-normal" /></label>
        <Select label="Type" value={mode} onChange={(e) => setMode(e.target.value)}><option value="ai">AI interview</option><option value="video">Video call</option><option value="onsite">Onsite</option></Select>
        <Input label="Link or address (optional)" value={loc} onChange={(e) => setLoc(e.target.value)} />
        <Input label="Duration (minutes)" type="number" min={10} max={240} value={dur} onChange={(e) => setDur(Number(e.target.value))} />
        <div className="sm:col-span-2"><Input label="Note to candidate (optional)" value={note} onChange={(e) => setNote(e.target.value)} /></div>
        <Button type="submit" size="sm" loading={save.isPending} className="sm:col-span-2">Schedule & notify candidate</Button></form></section>
  );
}

function ReviewModal({ a, onClose }: { a: Application; onClose: () => void }) {
  const qc = useQueryClient();
  const assess = useQuery({ queryKey: ["assess-report", a.id], queryFn: async () => (await api.get<any[]>(`/assessments/applications/${a.id}/report`)).data });
  const iv = useQuery({ queryKey: ["iv-report", a.id], retry: false, queryFn: async () => (await api.get(`/interviews/application/${a.id}`)).data });
  const [rating, setRating] = useState(4); const [comments, setComments] = useState(""); const [msg, setMsg] = useState("");
  const fb = useMutation({ mutationFn: () => api.post(`/interviews/application/${a.id}/feedback`, { rating, comments }), onSuccess: () => { setMsg("Feedback saved. You can now make an offer."); qc.invalidateQueries({ queryKey: ["iv-report", a.id] }); }, onError: (e) => setMsg(errMsg(e)) });
  const retake = useMutation({ mutationFn: () => api.patch(`/assessments/applications/${a.id}/allow-retake`), onSuccess: () => { setMsg("Retake granted."); assess.refetch(); }, onError: (e) => setMsg(errMsg(e)) });
  return (
    <Modal open onClose={onClose} title={`Review · ${a.candidate?.full_name}`} wide>
      <div className="space-y-4 text-sm">
        <section><h3 className="mb-1 font-semibold">Assessments</h3>{assess.data?.length ? assess.data.map((x, i) => (
          <div key={i} className="mb-2 rounded-xl bg-neutral-50 p-3 text-xs"><b>{label(x.kind)}:</b> {x.score ?? "in progress"}/{x.total} (pass {x.pass_mark}) · {x.passed ? "Passed" : x.terminated ? "Ended: violations" : "Not passed"}
            {x.attempt_id && <div className="mt-2"><RecordingPlayer kind="assessment" refId={x.attempt_id} /></div>}
            {x.violations?.length > 0 && <ul className="mt-1 list-disc pl-4 text-amber-700">{x.violations.map((v: any, k: number) => <li key={k}>{label(v.kind)} {v.detail && `(${v.detail})`}</li>)}</ul>}</div>)) : <p className="text-xs text-neutral-500">No attempts yet.</p>}
          {assess.data?.some((x) => x.passed === false) && <Button size="sm" variant="outline" onClick={() => retake.mutate()}>Allow retake</Button>}</section>
        <section><h3 className="mb-1 font-semibold">AI interview</h3>
          {iv.data ? (<><p className="text-xs text-neutral-600">{iv.data.report?.summary ?? "Interview in progress."}</p>
            {iv.data.id && <div className="my-2"><RecordingPlayer kind="interview" refId={iv.data.id} /></div>}
            {iv.data.violations?.length > 0 && <p className="text-xs text-amber-700">⚠ {iv.data.violations.length} proctoring flags</p>}
            {iv.data.transcript.map((t: any, i: number) => <div key={i} className="mt-2 rounded-xl bg-neutral-50 p-3 text-xs"><b>Q:</b> {t.q}<p className="mt-1"><b>A:</b> {t.a}</p><p className="mt-1 text-neutral-500">T {t.scores.technical} · C {t.scores.communication} · P {t.scores.problem_solving}</p></div>)}
            {iv.data.status === "completed" && !iv.data.feedback.length && <div className="mt-3 flex flex-wrap items-center gap-2"><select aria-label="Rating" value={rating} onChange={(e) => setRating(Number(e.target.value))} className="rounded-full bg-neutral-100 px-3 py-1.5 text-xs">{[1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>{n} ★</option>)}</select>
              <input value={comments} onChange={(e) => setComments(e.target.value)} placeholder="Your review comments" aria-label="Comments" className="min-w-0 flex-1 rounded-full bg-neutral-100 px-4 py-1.5 text-xs" /><Button size="sm" onClick={() => fb.mutate()}>Save review</Button></div>}
            {iv.data.feedback.length > 0 && <p className="mt-2 text-xs text-emerald-700">Reviewed: {iv.data.feedback[0].rating}★ {iv.data.feedback[0].comments}</p>}</>) : <p className="text-xs text-neutral-500">Not started.</p>}</section>
        <ScheduleForm applicationId={a.id} onMsg={setMsg} />
        {msg && <p role="status" className="text-xs text-neutral-600">{msg}</p>}
      </div>
    </Modal>
  );
}

function UpcomingInterviews() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["schedule"], queryFn: async () => (await api.get<any[]>("/interviews/schedule/recruiter")).data });
  const cancel = useMutation({ mutationFn: (id: number) => api.delete(`/interviews/schedule/${id}`), onSuccess: () => qc.invalidateQueries({ queryKey: ["schedule"] }) });
  const upcoming = (q.data ?? []).filter((x) => x.status === "scheduled");
  return (
    <Card className="p-5"><h2 className="mb-3 text-sm font-semibold">Upcoming interviews</h2>
      {upcoming.length ? <ul className="space-y-2">{upcoming.map((x) => (
        <li key={x.id} className="flex flex-wrap items-center gap-3 rounded-xl bg-neutral-50 p-3 text-sm"><Badge tone="blue">{MODE_LABEL[x.mode] ?? x.mode}</Badge><span className="flex-1"><b>{x.candidate}</b> · {x.job_title}<br /><span className="text-xs text-neutral-500">{new Date(x.scheduled_at).toLocaleString()} · {x.duration_minutes} min</span></span>
          <Button size="sm" variant="ghost" onClick={() => confirm("Cancel this interview and notify the candidate?") && cancel.mutate(x.id)}>Cancel</Button></li>))}</ul>
        : <p className="text-sm text-neutral-500">Nothing scheduled. Open an applicant and choose Review → Schedule an interview.</p>}</Card>
  );
}

function TopPerformers() {
  const [t, setT] = useState<"overall" | "aptitude" | "technical" | "interview">("overall");
  const q = useQuery({ queryKey: ["top-performers"], queryFn: async () => (await api.get("/recruiter/top-performers", { params: { limit: 5 } })).data });
  const rows: any[] = q.data?.[t] ?? [];
  return (
    <Card className="p-5"><div className="mb-3 flex flex-wrap items-center justify-between gap-2"><h2 className="flex items-center gap-1.5 text-sm font-semibold"><Trophy className="h-4 w-4 text-amber-500" />Top performers across your jobs</h2>
      <div className="flex gap-1">{(["overall", "aptitude", "technical", "interview"] as const).map((k) => <button key={k} onClick={() => setT(k)} className={cn("rounded-full px-3 py-1 text-xs font-medium capitalize", t === k ? "bg-black text-white" : "bg-neutral-100 hover:bg-neutral-200")}>{k === "interview" ? "AI interview" : k}</button>)}</div></div>
      {rows.length ? <ol className="space-y-1.5">{rows.map((r, i) => <li key={`${r.application_id}`} className="flex items-center gap-3 rounded-xl bg-neutral-50 px-3 py-2 text-sm"><b className="w-5 text-neutral-400">{i + 1}</b><span className="min-w-0 flex-1 truncate"><b>{r.candidate}</b><span className="text-xs text-neutral-500"> · {r.job}</span></span><b>{r.percentage != null ? `${r.percentage}%` : "—"}</b></li>)}</ol>
        : <p className="text-sm text-neutral-500">{q.isLoading ? "Loading…" : "Scores will appear once candidates complete tests."}</p>}</Card>
  );
}

function TalentSearch() {
  const [f, setF] = useState({ q: "", skill: "", location: "", open: false });
  const [page, setPage] = useState(1);
  const params = { q: f.q || undefined, skill: f.skill || undefined, location: f.location || undefined, open_to_work: f.open ? true : undefined, page };
  const q = useQuery({ queryKey: ["talent", params], queryFn: async () => (await api.get("/recruiter/talent", { params })).data });
  return (
    <Card className="p-5"><h2 className="mb-3 flex items-center gap-1.5 text-sm font-semibold"><Search className="h-4 w-4" />Talent search</h2>
      <div className="mb-3 grid gap-2 sm:grid-cols-4"><input aria-label="Name or headline" placeholder="Name or headline" value={f.q} onChange={(e) => { setF({ ...f, q: e.target.value }); setPage(1); }} className="rounded-full bg-neutral-100 px-4 py-2 text-sm" />
        <input aria-label="Skill" placeholder="Skill (e.g. Python)" value={f.skill} onChange={(e) => { setF({ ...f, skill: e.target.value }); setPage(1); }} className="rounded-full bg-neutral-100 px-4 py-2 text-sm" />
        <input aria-label="Location" placeholder="Location" value={f.location} onChange={(e) => { setF({ ...f, location: e.target.value }); setPage(1); }} className="rounded-full bg-neutral-100 px-4 py-2 text-sm" />
        <label className="flex items-center gap-2 text-xs"><input type="checkbox" checked={f.open} onChange={(e) => { setF({ ...f, open: e.target.checked }); setPage(1); }} />Open to work only</label></div>
      {q.data && <p className="mb-2 text-xs text-neutral-500">{q.data.total} candidate(s)</p>}
      <ul className="grid gap-2 sm:grid-cols-2">{q.data?.results.map((u: any) => (
        <li key={u.id}><Link to={`/profile/${u.id}`} className="flex items-center gap-3 rounded-2xl bg-neutral-50 p-3 hover:bg-neutral-100"><Avatar name={u.name} url={u.avatar_url} size={40} /><span className="min-w-0 flex-1 text-sm"><b className="flex items-center gap-1.5 truncate">{u.name}{u.featured && <Sparkles className="h-3 w-3 text-amber-500" />}</b><span className="block truncate text-xs text-neutral-500">{u.headline ?? "Job seeker"}{u.location && ` · ${u.location}`}</span></span>{u.open_to_work && <Badge tone="green">Open</Badge>}</Link></li>))}</ul>
      {q.data && !q.data.unlocked && q.data.total > q.data.free_limit && <div className="mt-3 flex items-center gap-3 rounded-2xl bg-gradient-to-r from-amber-50 to-orange-50 p-4"><Lock className="h-5 w-5 text-amber-700" /><p className="flex-1 text-xs text-amber-900">Showing {q.data.free_limit} of {q.data.total}. A hiring plan unlocks every result.</p><Link to="/billing"><Button size="sm">View plans</Button></Link></div>}
      {q.data?.unlocked && q.data.total > 20 && <div className="mt-3 flex justify-center gap-2"><Button size="sm" variant="outline" disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</Button><Button size="sm" variant="outline" disabled={page * 20 >= q.data.total} onClick={() => setPage(page + 1)}>Next</Button></div>}
    </Card>
  );
}

function PlanBanner() {
  const e = useQuery({ queryKey: ["entitlements"], queryFn: async () => (await api.get("/billing/entitlements")).data });
  const j = e.data?.company_jobs;
  if (!j) return null;
  return <Card className="flex flex-wrap items-center gap-3 p-4 text-sm"><Badge tone={j.has_plan ? "green" : "amber"}>{j.has_plan ? "Hiring plan active" : "Free plan"}</Badge>
    <span className="flex-1 text-neutral-600">{j.has_plan ? "Unlimited jobs and full talent search." : `${j.active_jobs} of ${j.limit} free jobs used.`}</span>{!j.has_plan && <Link to="/billing"><Button size="sm">Upgrade</Button></Link>}</Card>;
}

function CompanyEditor() {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const qc2 = useQueryClient(); const jobsData = qc2.getQueryData<Job[]>(["recruiter-jobs"]); const jobs = { data: jobsData };
  const companyId = jobs.data?.[0]?.company.id;
  const co = useQuery({ queryKey: ["my-company", companyId], enabled: !!companyId && open, queryFn: async () => (await api.get(`/companies/${companyId}`)).data.company });
  const [f, setF] = useState<any>(null);
  const [msg, setMsg] = useState("");
  const save = useMutation({ mutationFn: () => api.put(`/companies/${companyId}`, f), onSuccess: () => { setMsg("Company profile updated."); qc.invalidateQueries({ queryKey: ["my-company"] }); }, onError: (e) => setMsg(errMsg(e)) });
  if (!companyId) return null;
  const data = f ?? co.data;
  return (<>
    <Button variant="outline" onClick={() => { setOpen(true); setF(null); setMsg(""); }}>Edit company profile</Button>
    <Modal open={open} onClose={() => setOpen(false)} title="Company profile" wide>
      {!data ? <Skeleton className="h-40" /> : <form onSubmit={(e) => { e.preventDefault(); save.mutate(); }} className="grid gap-3 sm:grid-cols-2">
        {([["name", "Company name"], ["tagline", "Tagline"], ["industry", "Industry"], ["website", "Website"], ["location", "Location"], ["employee_count", "Employee count"], ["founded_year", "Founded (year)"]] as const).map(([k, l]) => <Input key={k} label={l} value={data[k] ?? ""} onChange={(e) => setF({ ...data, [k]: k === "founded_year" ? (e.target.value ? Number(e.target.value) : null) : e.target.value })} />)}
        <Input label="Specialties (comma separated)" value={Array.isArray(data.specialties) ? data.specialties.join(", ") : data.specialties ?? ""} onChange={(e) => setF({ ...data, specialties: e.target.value.split(",").map((x: string) => x.trim()).filter(Boolean) })} />
        <Input label="Benefits (comma separated)" value={Array.isArray(data.benefits) ? data.benefits.join(", ") : data.benefits ?? ""} onChange={(e) => setF({ ...data, benefits: e.target.value.split(",").map((x: string) => x.trim()).filter(Boolean) })} />
        <div className="flex gap-2 sm:col-span-2">{(["logo", "cover"] as const).map((kind) => <label key={kind} className="flex-1 cursor-pointer rounded-xl bg-neutral-100 px-3 py-2.5 text-center text-xs font-semibold hover:bg-neutral-200">Upload {kind}
          <input hidden type="file" accept="image/png,image/jpeg,image/webp" onChange={async (e) => { const file = e.target.files?.[0]; if (!file) return; const fd = new FormData(); fd.append("file", file); try { await api.post(`/companies/${companyId}/${kind}`, fd); setMsg(`${kind} updated.`); qc.invalidateQueries({ queryKey: ["company"] }); } catch (er) { setMsg(errMsg(er)); } }} /></label>)}</div>
        <label className="block text-xs font-semibold sm:col-span-2">Description<textarea rows={3} value={data.description ?? ""} onChange={(e) => setF({ ...data, description: e.target.value })} className="mt-1.5 w-full rounded-xl bg-neutral-100 p-3 text-sm font-normal" /></label>
        <label className="block text-xs font-semibold sm:col-span-2">Culture<textarea rows={3} value={data.culture ?? ""} onChange={(e) => setF({ ...data, culture: e.target.value })} className="mt-1.5 w-full rounded-xl bg-neutral-100 p-3 text-sm font-normal" /></label>
        {msg && <p role="status" className="text-xs text-neutral-600 sm:col-span-2">{msg}</p>}
        <Button type="submit" loading={save.isPending} className="sm:col-span-2">Save</Button></form>}
    </Modal></>);
}

export default function Recruiter() {
  const [creating, setCreating] = useState(false);
  const [open, setOpen] = useState<number | null>(null);
  const [qJob, setQJob] = useState<Job | null>(null);
  const [rJob, setRJob] = useState<Job | null>(null);
  const [bJob, setBJob] = useState<Job | null>(null);
  const jobs = useQuery({ queryKey: ["recruiter-jobs"], queryFn: async () => (await api.get<Job[]>("/recruiter/jobs")).data });
  const an = useQuery({ queryKey: ["analytics"], queryFn: async () => (await api.get("/recruiter/analytics")).data });
  const max = Math.max(1, ...Object.values<number>(an.data?.by_stage ?? { x: 1 }));
  return (
    <div className="space-y-5 pt-6">
      <div className="flex flex-wrap items-end justify-between gap-3 px-2"><h1 className="text-3xl font-light tracking-tight sm:text-4xl">Recruiter dashboard</h1><div className="flex flex-wrap gap-2"><CompanyEditor /><Button onClick={() => setCreating(true)}><Plus className="h-4 w-4" /> Publish job</Button></div></div>
      <div className="grid gap-3 sm:grid-cols-3">{[["Open jobs", an.data?.jobs], ["Applications", an.data?.applications], ["Avg ATS score", an.data?.avg_ats_score != null ? `${an.data.avg_ats_score}%` : "—"]].map(([l, v]) => <Card key={l as string} className="p-4"><p className="text-[11px] text-neutral-500">{l}</p><p className="mt-1 text-3xl font-light">{v ?? "…"}</p></Card>)}</div>
      <Card className="p-5"><h2 className="mb-3 text-sm font-semibold">Hiring funnel</h2><div className="space-y-2">{Object.entries<number>(an.data?.by_stage ?? {}).map(([s, n]) => (
        <div key={s} className="flex items-center gap-3 text-xs"><span className="w-40 shrink-0 text-neutral-600">{STAGE_LABEL[s]}</span><div className="h-3 flex-1 rounded-full bg-neutral-100"><div className={cn("h-3 rounded-full", s === "rejected" ? "bg-red-400" : "bg-black")} style={{ width: `${(n / max) * 100}%` }} /></div><span className="w-6 text-right font-semibold">{n}</span></div>))}</div></Card>
      <PlanBanner />
      <TopPerformers />
      <TalentSearch />
      <UpcomingInterviews />
      <h2 className="px-2 text-lg font-semibold">Your jobs</h2>
      {jobs.isLoading ? <Skeleton className="h-32" /> : jobs.isError ? <ErrorBox message={errMsg(jobs.error)} /> : jobs.data?.length ? jobs.data.map((j) => (
        <Card key={j.id} className="p-5"><div className="flex flex-wrap items-center gap-3"><div className="min-w-0 flex-1"><Link to={`/jobs/${j.id}`} className="font-semibold hover:underline">{j.title}</Link><p className="text-xs text-neutral-500">{j.location} · {j.applicants} applicants</p></div>
          <Button size="sm" onClick={() => setBJob(j)}>Round board</Button>
          <Button size="sm" variant="outline" onClick={() => setRJob(j)}>Reports</Button>
          <Button size="sm" variant="outline" onClick={() => setQJob(j)}>Questions</Button>
          <Button size="sm" variant="outline" onClick={() => setOpen(open === j.id ? null : j.id)}>{open === j.id ? "Hide applicants" : "View applicants"}</Button></div>
          {open === j.id && <div className="mt-4"><Applicants job={j} /></div>}</Card>)) : <Empty title="You haven't published any jobs" hint="Publish your first job to start receiving applications." />}
      {rJob && <JobReports job={rJob} onClose={() => setRJob(null)} />}
      {bJob && <RoundBoard job={bJob} onClose={() => setBJob(null)} onQuestions={() => setQJob(bJob)} />}
      {qJob && <QuestionManager job={qJob} onClose={() => setQJob(null)} />}
      <NewJob open={creating} onClose={() => setCreating(false)} />
    </div>
  );
}
