import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Bookmark, FileUp, Flag } from "lucide-react";
import { useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { CompanyLogo } from "@/components/JobCard";
import { Badge, Button, Card, ErrorBox, Meter, Modal, Skeleton, fmtDate, fmtSalary, label } from "@/components/ui";
import { Ats, INTERVIEW_LABEL, Job, api, errMsg } from "@/lib/api";
import { useAuth } from "@/lib/auth";

function AtsReport({ r }: { r: Ats }) {
  return (
    <div className="space-y-4">
      <div className="flex items-center gap-4 rounded-2xl bg-neutral-50 p-4">
        <div className="flex h-20 w-20 items-center justify-center rounded-full border-[6px] border-black text-xl font-semibold">{r.overall}%</div>
        <div><p className="font-semibold">{r.verdict}</p><p className="text-xs text-neutral-500">Overall ATS compatibility</p></div>
      </div>
      <div className="space-y-3"><Meter label="Skills match" value={r.skills_match} /><Meter label="Experience match" value={r.experience_match} /><Meter label="Education match" value={r.education_match} /></div>
      <div>
        <p className="mb-1.5 text-xs font-semibold">Matching skills</p>
        <div className="flex flex-wrap gap-1.5">{r.matching_skills.length ? r.matching_skills.map((s) => <Badge key={s} tone="green">{s}</Badge>) : <span className="text-xs text-neutral-500">None detected</span>}</div>
      </div>
      <div>
        <p className="mb-1.5 text-xs font-semibold">Missing skills</p>
        <div className="flex flex-wrap gap-1.5">{r.missing_skills.length ? r.missing_skills.map((s) => <Badge key={s} tone="red">{s}</Badge>) : <span className="text-xs text-neutral-500">Nothing missing 🎉</span>}</div>
      </div>
      <details className="rounded-2xl bg-neutral-50 p-3 text-xs text-neutral-600"><summary className="cursor-pointer font-semibold text-neutral-800">How this score was calculated</summary>
        <ul className="mt-2 list-disc space-y-1 pl-4">{r.explanation.map((e, i) => <li key={i}>{e}</li>)}</ul></details>
    </div>
  );
}

function ApplyModal({ job, open, onClose }: { job: Job; open: boolean; onClose: () => void }) {
  const qc = useQueryClient();
  const nav = useNavigate();
  const [step, setStep] = useState(1);
  const [resumeId, setResumeId] = useState<number | undefined>(undefined);
  const [note, setNote] = useState("");
  const [analysis, setAnalysis] = useState<{ eligible: boolean; problems: string[]; result: Ats } | null>(null);
  const [err, setErr] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);
  const { me: user } = useAuth();
  const resumes = user?.resumes ?? [];

  const analyze = useMutation({
    mutationFn: async (file?: File) => {
      let rid = resumeId ?? resumes[0]?.id;
      if (file) { const fd = new FormData(); fd.append("file", file); rid = (await api.post("/users/me/resume", fd)).data.id; await qc.invalidateQueries({ queryKey: ["me"] }); setResumeId(rid); }
      if (!rid) throw new Error("Please upload a resume first");
      return (await api.post("/ats/analyze", { job_id: job.id, resume_id: rid })).data;
    },
    onSuccess: (d) => { setAnalysis(d); setErr(""); setStep(2); },
    onError: (e: any) => setErr(e?.message && !e.response ? e.message : errMsg(e)),
  });
  const submit = useMutation({
    mutationFn: async () => (await api.post("/applications", { job_id: job.id, resume_id: resumeId ?? resumes[0]?.id, cover_note: note || undefined })).data,
    onSuccess: () => { ["my-applications", "jobs", "dashboard"].forEach((k) => qc.invalidateQueries({ queryKey: [k] })); setStep(3); },
    onError: (e) => setErr(errMsg(e)),
  });

  return (
    <Modal open={open} onClose={onClose} title={`Apply · ${job.title}`} wide>
      <ol className="mb-5 flex gap-2 text-[11px]" aria-label="Progress">{["Resume", "ATS review", "Submitted"].map((s, i) => (
        <li key={s} className={`flex-1 rounded-full px-3 py-1.5 text-center ${step === i + 1 ? "bg-black text-white" : step > i + 1 ? "bg-emerald-100 text-emerald-700" : "bg-neutral-100 text-neutral-500"}`}>{i + 1}. {s}</li>))}</ol>
      {err && <div className="mb-3"><ErrorBox message={err} /></div>}
      {step === 1 && (
        <div className="space-y-4">
          <p className="text-sm text-neutral-600">Choose a resume (PDF or DOCX, max 5 MB). We extract your skills and compare them with this job's requirements.</p>
          {resumes.length > 0 && (
            <fieldset className="space-y-2"><legend className="mb-1 text-xs font-semibold">Saved resumes</legend>
              {resumes.map((r) => (
                <label key={r.id} className="flex cursor-pointer items-center gap-3 rounded-2xl border border-neutral-200 p-3 text-sm has-[:checked]:border-black has-[:checked]:bg-neutral-50">
                  <input type="radio" name="resume" checked={(resumeId ?? resumes[0].id) === r.id} onChange={() => setResumeId(r.id)} />
                  <span className="flex-1 truncate">{r.filename}</span><span className="text-xs text-neutral-600">{r.skills.length} skills</span></label>))}</fieldset>)}
          <input ref={fileRef} hidden type="file" accept=".pdf,.docx" onChange={(e) => e.target.files?.[0] && analyze.mutate(e.target.files[0])} />
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" onClick={() => fileRef.current?.click()} loading={analyze.isPending}><FileUp className="h-4 w-4" /> Upload new resume</Button>
            {resumes.length > 0 && <Button onClick={() => analyze.mutate(undefined)} loading={analyze.isPending}>Analyse with selected resume</Button>}
          </div>
        </div>)}
      {step === 2 && analysis && (
        <div className="space-y-4">
          {!analysis.eligible && <ErrorBox message={analysis.problems.join(" ")} />}
          <AtsReport r={analysis.result} />
          <label className="block text-xs font-semibold">Cover note (optional)
            <textarea value={note} onChange={(e) => setNote(e.target.value)} maxLength={1500} rows={3} className="mt-1.5 w-full rounded-xl bg-neutral-100 p-3 text-sm font-normal" placeholder="Why are you a good fit?" /></label>
          <p className="text-[11px] text-neutral-500">This score is advisory. A recruiter reviews every application; you are never auto-rejected based on it.</p>
          <div className="flex justify-between"><Button variant="ghost" onClick={() => setStep(1)}>Back</Button>
            <Button onClick={() => submit.mutate()} loading={submit.isPending} disabled={!analysis.eligible}>Submit application</Button></div>
        </div>)}
      {step === 3 && (
        <div className="space-y-4 py-6 text-center"><p className="text-4xl">✅</p><p className="text-lg font-semibold">Application submitted</p>
          <p className="text-sm text-neutral-500">Track every stage of the pipeline from your applications dashboard.</p>
          <Button onClick={() => nav("/applications")}>View my applications</Button></div>)}
    </Modal>
  );
}

export default function JobDetail() {
  const { id } = useParams();
  const { me } = useAuth();
  const qc = useQueryClient();
  const [applying, setApplying] = useState(false);
  const job = useQuery({ queryKey: ["job", id], queryFn: async () => (await api.get<Job>(`/jobs/${id}`)).data });
  const apps = useQuery({ queryKey: ["my-applications"], enabled: me?.role === "job_seeker", queryFn: async () => (await api.get<any[]>("/applications/me")).data });
  const save = useMutation({ mutationFn: () => api.post(`/jobs/${id}/save`), onSuccess: () => qc.invalidateQueries({ queryKey: ["job", id] }) });
  const report = useMutation({ mutationFn: () => api.post("/reports", { target_type: "job", target_id: Number(id), reason: "Reported by user as suspicious or fraudulent" }) });

  if (job.isLoading) return <div className="space-y-4 p-4"><Skeleton className="h-40" /><Skeleton className="h-64" /></div>;
  if (job.isError || !job.data) return <ErrorBox message={errMsg(job.error, "Job not found")} />;
  const j = job.data;
  const existing = apps.data?.find((a) => a.job_id === j.id);
  return (
    <div className="mx-auto max-w-4xl space-y-5 pt-4">
      <Link to="/jobs" className="inline-flex items-center gap-1 text-sm text-neutral-700 hover:underline"><ArrowLeft className="h-4 w-4" /> Back to jobs</Link>
      <Card className="p-6">
        <div className="flex flex-wrap items-start gap-4">
          <CompanyLogo name={j.company.name} color={j.company.logo_color} size={60} />
          <div className="min-w-0 flex-1">
            <h1 className="text-2xl font-semibold">{j.title}</h1>
            <Link to={`/companies/${j.company.id}`} className="text-sm text-neutral-600 hover:underline">{j.company.name}</Link>
            <p className="mt-1 text-xs text-neutral-500">{j.location} · {label(j.work_mode)} · {label(j.employment_type)} · Posted {fmtDate(j.created_at)}</p>
            <div className="mt-3 flex flex-wrap gap-2">
              <Badge tone="blue">{label(j.experience_level)}{j.min_experience_years ? ` · ${j.min_experience_years}+ yrs` : ""}</Badge>
              <Badge>{fmtSalary(j.salary_min, j.salary_max, j.salary_currency)}</Badge>
              <Badge tone="green">{j.vacancies} vacanc{j.vacancies === 1 ? "y" : "ies"}{j.vacancies_left !== j.vacancies ? ` · ${j.vacancies_left} left` : ""}</Badge>
              <Badge>{INTERVIEW_LABEL[j.interview_mode]}</Badge>
              {j.apply_status === "expired" ? <Badge tone="red">Expired · closed {fmtDate(j.apply_deadline!)}</Badge>
                : j.apply_status === "upcoming" ? <Badge tone="amber">Applications open {fmtDate(j.apply_start!)}</Badge>
                : j.apply_deadline && <Badge tone="amber">Apply by {fmtDate(j.apply_deadline)}</Badge>}
            </div>
          </div>
          <div className="flex gap-2">
            <Button variant="outline" aria-pressed={j.saved} onClick={() => save.mutate()}><Bookmark className={`h-4 w-4 ${j.saved ? "fill-current" : ""}`} />{j.saved ? "Saved" : "Save"}</Button>
            {me?.role === "job_seeker" && (existing ? <Link to="/applications"><Button variant="brand">Applied · {existing.stage_label}</Button></Link> : j.apply_status === "open" ? <Button onClick={() => setApplying(true)}>Apply now</Button> : <Button disabled>{j.apply_status === "expired" ? "Applications closed" : "Not open yet"}</Button>)}
          </div>
        </div>
      </Card>
      <Card className="p-6">
        <h2 className="mb-2 font-semibold">About the role</h2><p className="whitespace-pre-line text-sm leading-relaxed text-neutral-700">{j.description}</p>
        <h2 className="mb-2 mt-6 font-semibold">Required skills</h2>
        <div className="flex flex-wrap gap-2">{j.skills.map((s) => <Badge key={s} tone="blue">{s}</Badge>)}</div>
        <button onClick={() => report.mutate()} disabled={report.isSuccess} className="mt-6 inline-flex items-center gap-1.5 text-xs text-neutral-500 hover:text-red-600"><Flag className="h-3.5 w-3.5" />{report.isSuccess ? "Reported. Thank you." : "Report this job"}</button>
      </Card>
      {applying && <ApplyModal job={j} open onClose={() => setApplying(false)} />}
    </div>
  );
}
