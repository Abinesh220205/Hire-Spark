import { useQuery } from "@tanstack/react-query";
import { Check } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import { CompanyLogo, JobCard } from "@/components/JobCard";
import { Badge, Button, Card, Empty, ErrorBox, Meter, Skeleton, MODE_LABEL, cn, fmtDate, label } from "@/components/ui";
import { Application, Job, STAGES, STAGE_LABEL, api, errMsg } from "@/lib/api";

function Tile({ label, value, tone }: { label: string; value: number | string; tone?: string }) {
  return (
    <Card className="p-4"><p className="text-[11px] text-neutral-500">{label}</p><p className={cn("mt-1 text-3xl font-light", tone)}>{value}</p></Card>
  );
}

function Pipeline({ stage }: { stage: string }) {
  const rejected = stage === "rejected";
  const idx = STAGES.indexOf(stage as (typeof STAGES)[number]);
  return (
    <ol className="mt-4 flex items-start overflow-x-auto pb-1" aria-label="Recruitment pipeline">
      {STAGES.map((s, i) => {
        const done = !rejected && i < idx || stage === "selected";
        const current = !rejected && i === idx && stage !== "selected";
        return (
          <li key={s} className="flex min-w-[92px] flex-1 flex-col items-center text-center">
            <div className="flex w-full items-center">
              <div className={cn("h-0.5 flex-1", i === 0 ? "bg-transparent" : done || current ? "bg-black" : "bg-neutral-200")} />
              <div className={cn("flex h-7 w-7 items-center justify-center rounded-full border-2 text-[11px] font-semibold",
                done ? "border-black bg-black text-white" : current ? "border-black bg-white ring-4 ring-black/10" : "border-neutral-200 bg-white text-neutral-600")}>{done ? <Check className="h-3.5 w-3.5" /> : i + 1}</div>
              <div className={cn("h-0.5 flex-1", i === STAGES.length - 1 ? "bg-transparent" : done ? "bg-black" : "bg-neutral-200")} />
            </div>
            <span className={cn("mt-1.5 px-1 text-[10px] leading-tight", current ? "font-semibold text-black" : "text-neutral-500")}>{STAGE_LABEL[s]}</span>
          </li>);
      })}
    </ol>
  );
}

function ApplicationCard({ a }: { a: Application }) {
  const next: Record<string, { to: string; text: string }> = {
    aptitude: { to: "/assessments", text: "Take aptitude test" }, technical: { to: "/assessments", text: "Take technical test" },
    ai_interview: { to: `/interview/${a.id}`, text: "Start AI interview" },
  };
  const n = next[a.stage];
  return (
    <Card className="p-5">
      <div className="flex flex-wrap items-center gap-3">
        <CompanyLogo name={a.job.company.name} color={a.job.company.logo_color} />
        <div className="min-w-0 flex-1">
          <Link to={`/jobs/${a.job.id}`} className="font-semibold hover:underline">{a.job.title}</Link>
          <p className="text-xs text-neutral-500">{a.job.company.name} · applied {fmtDate(a.created_at)}</p>
        </div>
        <Badge tone={a.stage === "rejected" ? "red" : a.stage === "selected" || a.stage === "offer" ? "green" : "blue"}>{STAGE_LABEL[a.stage]}</Badge>
        {n && <Link to={n.to}><Button size="sm">{n.text}</Button></Link>}
      </div>
      {a.stage === "rejected" ? <p className="mt-4 rounded-xl bg-red-50 p-3 text-sm text-red-700">This application was closed.{a.recruiter_feedback && <> Feedback: “{a.recruiter_feedback}”</>}</p> : <Pipeline stage={a.stage} />}
      {a.ats_result && (
        <details className="mt-4 rounded-2xl bg-neutral-50 p-3 text-xs"><summary className="cursor-pointer font-semibold">ATS result: {a.ats_score}% · {a.ats_result.verdict}</summary>
          <div className="mt-3 grid gap-3 sm:grid-cols-3"><Meter label="Skills" value={a.ats_result.skills_match} /><Meter label="Experience" value={a.ats_result.experience_match} /><Meter label="Education" value={a.ats_result.education_match} /></div>
          <p className="mt-3"><b>Matching:</b> {a.ats_result.matching_skills.join(", ") || "—"}</p><p><b>Missing:</b> {a.ats_result.missing_skills.join(", ") || "—"}</p></details>)}
      <details className="mt-3 text-xs"><summary className="cursor-pointer font-semibold text-neutral-700">Timeline ({a.history.length})</summary>
        <ul className="mt-2 space-y-2 border-l-2 border-neutral-200 pl-4">{a.history.map((h, i) => (
          <li key={i}><span className="font-medium">{h.label}</span> <span className="text-neutral-600">· {fmtDate(h.at)}</span>{h.note && <p className="text-neutral-500">{h.note}</p>}</li>))}</ul></details>
    </Card>
  );
}

export default function Applications() {
  const [sp, setSp] = useSearchParams();
  const tab = sp.get("tab") ?? "applications";
  const dash = useQuery({ queryKey: ["dashboard"], queryFn: async () => (await api.get("/applications/dashboard/me")).data });
  const apps = useQuery({ queryKey: ["my-applications"], queryFn: async () => (await api.get<Application[]>("/applications/me")).data });
  const saved = useQuery({ queryKey: ["saved"], queryFn: async () => (await api.get<Job[]>("/jobs/saved/me")).data });
  const slots = useQuery({ queryKey: ["my-schedule"], queryFn: async () => (await api.get<any[]>("/interviews/schedule/me")).data });
  const d = dash.data;
  return (
    <div className="space-y-5 pt-6">
      <h1 className="px-2 text-4xl font-light tracking-tight">My applications</h1>
      {slots.data && slots.data.length > 0 && (
        <Card className="border-l-4 border-black p-5"><h2 className="mb-2 text-sm font-semibold">Upcoming interviews</h2>
          <ul className="space-y-2 text-sm">{slots.data.map((x) => <li key={x.id} className="flex flex-wrap items-center gap-2"><Badge tone="blue">{MODE_LABEL[x.mode] ?? x.mode}</Badge><b>{x.job_title}</b> at {x.company}<span className="text-neutral-500">· {new Date(x.scheduled_at).toLocaleString()} ({x.duration_minutes} min)</span>
            {x.location && <span className="text-xs text-neutral-500">· {x.location}</span>}{x.note && <span className="text-xs text-neutral-500">· {x.note}</span>}</li>)}</ul></Card>)}
      {dash.isError ? <ErrorBox message={errMsg(dash.error)} /> : (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-7">
          {dash.isLoading ? Array.from({ length: 7 }).map((_, i) => <Skeleton key={i} className="h-20" />) : <>
            <Tile label="Total applications" value={d.total} /><Tile label="Under review" value={d.under_review} /><Tile label="Assessments pending" value={d.assessments_pending} />
            <Tile label="Interviews" value={d.interviews} /><Tile label="Shortlisted" value={d.shortlisted} tone="text-emerald-600" /><Tile label="Rejected" value={d.rejected} tone="text-red-600" /><Tile label="Saved jobs" value={d.saved_jobs} /></>}
        </div>)}
      <div role="tablist" className="flex gap-2">{[["applications", "Applications"], ["saved", "Saved jobs"]].map(([k, t]) => (
        <button key={k} role="tab" aria-selected={tab === k} onClick={() => setSp({ tab: k })} className={cn("rounded-full px-5 py-2.5 text-sm font-medium", tab === k ? "bg-black text-white" : "bg-white/60 hover:bg-white")}>{t}</button>))}</div>
      {tab === "applications" ? (
        apps.isLoading ? <Skeleton className="h-48" /> : apps.data?.length ? <div className="space-y-4">{apps.data.map((a) => <ApplicationCard key={a.id} a={a} />)}</div>
          : <Empty title="No applications yet" hint="Find a role you like and apply. Your progress will show up here." action={<Link to="/jobs"><Button>Browse jobs</Button></Link>} />
      ) : saved.data?.length ? <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">{saved.data.map((j) => <JobCard key={j.id} job={j} />)}</div>
        : <Empty title="No saved jobs" hint="Tap the bookmark on any job to save it for later." />}
    </div>
  );
}
