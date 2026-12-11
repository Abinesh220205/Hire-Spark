import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, FileUp, Search } from "lucide-react";
import { FormEvent, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { JobCard, JobCardSkeleton } from "@/components/JobCard";
import { Button, Card, Empty, ErrorBox, Select, cn } from "@/components/ui";
import { Application, Job, api, errMsg } from "@/lib/api";
import { useAuth } from "@/lib/auth";

const MAX_SALARY = 4000000;
const INDUSTRIES = ["SaaS", "FinTech", "HealthTech", "E-Commerce", "EdTech", "Cybersecurity", "AI / ML", "Data Analytics", "IT Services", "Cloud Infrastructure"];

interface Filters { q: string; location: string; experience_level: string; employment_type: string; industry: string; work_mode: string; salary_min: number; salary_max: number; sort: string }
const EMPTY: Filters = { q: "", location: "", experience_level: "", employment_type: "", industry: "", work_mode: "", salary_min: 0, salary_max: MAX_SALARY, sort: "newest" };

export default function FindJobs() {
  const { me } = useAuth();
  const qc = useQueryClient();
  const initialQ = useSearchParams()[0].get("q") ?? "";
  const [draft, setDraft] = useState<Filters>({ ...EMPTY, q: initialQ });
  const [applied, setApplied] = useState<Filters>({ ...EMPTY, q: initialQ });
  const [page, setPage] = useState(1);
  const [hover, setHover] = useState<number | null>(null);
  const [matches, setMatches] = useState<(Job & { match_pct: number })[] | null>(null);
  const [upMsg, setUpMsg] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);

  const params = useMemo(() => {
    const p: Record<string, string | number> = { page, page_size: 9, sort: applied.sort };
    (["q", "location", "experience_level", "employment_type", "industry", "work_mode"] as const).forEach((k) => applied[k] && (p[k] = applied[k]));
    if (applied.salary_min > 0) p.salary_min = applied.salary_min;
    if (applied.salary_max < MAX_SALARY) p.salary_max = applied.salary_max;
    return p;
  }, [applied, page]);

  const jobs = useQuery({ queryKey: ["jobs", params], queryFn: async () => (await api.get("/jobs", { params })).data, placeholderData: (prev) => prev });
  const apps = useQuery({ queryKey: ["my-applications"], enabled: me?.role === "job_seeker", queryFn: async () => (await api.get<Application[]>("/applications/me")).data });

  const match = useMutation({
    mutationFn: async () => {
      if (file) {
        const fd = new FormData();
        fd.append("file", file);
        await api.post("/users/me/resume", fd);
        qc.invalidateQueries({ queryKey: ["me"] });
      }
      return (await api.get("/jobs/recommended/me", { params: { limit: 9 } })).data;
    },
    onSuccess: (d) => { setMatches(d); setUpMsg(file ? "Resume analysed. Showing your best matches." : "Showing matches for your profile skills."); },
    onError: (e) => setUpMsg(errMsg(e, "Could not analyse resume")),
  });

  const submit = (e: FormEvent) => { e.preventDefault(); setMatches(null); setPage(1); setApplied(draft); };
  const set = <K extends keyof Filters>(k: K, v: Filters[K]) => setDraft((d) => ({ ...d, [k]: v }));
  const first = me?.full_name.split(" ")[0] ?? "";

  const scores = (apps.data ?? []).map((a) => a.ats_score).filter((x): x is number => x != null);
  const cv = scores.length ? `${Math.round(scores.reduce((a, b) => a + b, 0) / scores.length)}/100` : me?.resumes.length ? "Analysed" : "Upload CV";
  const stageIdx = (apps.data ?? []).reduce((m, a) => Math.max(m, ["submitted", "resume_screening", "aptitude", "technical", "ai_interview", "offer", "selected"].indexOf(a.stage)), -1);
  const prep = stageIdx < 0 ? "—" : `${Math.round(((stageIdx + 1) / 7) * 100)}%`;
  const list: (Job & { match_pct?: number })[] = matches ?? jobs.data?.items ?? [];
  const total = jobs.data?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / 9));

  return (
    <div>
      <section className="px-2 pb-6 pt-8">
        <h1 className="text-4xl font-light tracking-tight sm:text-5xl">Welcome back, {first}</h1>
        <p className="mt-3 text-[11px] text-neutral-500">
          {total} job matches found for you today
          {me?.role === "job_seeker" && <><span className="mx-1.5">·</span> CV Score: {cv} <span className="mx-1.5">·</span> Interview Preparedness: {prep}</>}
        </p>
      </section>

      <form onSubmit={submit} role="search" aria-label="Job search" className="mb-5 grid gap-3 rounded-3xl bg-white p-5 shadow-card md:grid-cols-[1.2fr_1.2fr_1fr_1fr_auto] md:items-end">
        <label className="text-xs font-semibold">Job Title / Keywords
          <input value={draft.q} onChange={(e) => set("q", e.target.value)} placeholder="e.g. UI Designer, Backend Developer" className="mt-2 w-full rounded-xl bg-neutral-100 px-3.5 py-2.5 text-xs font-normal placeholder:text-neutral-400" /></label>
        <label className="text-xs font-semibold">Location
          <input value={draft.location} onChange={(e) => set("location", e.target.value)} placeholder="e.g. Remote, Chennai, Bengaluru" className="mt-2 w-full rounded-xl bg-neutral-100 px-3.5 py-2.5 text-xs font-normal placeholder:text-neutral-400" /></label>
        <Select label="Experience Level" value={draft.experience_level} onChange={(e) => set("experience_level", e.target.value)} className="text-xs">
          <option value="">Select Experience Level</option><option value="fresher">Fresher</option><option value="junior">Junior</option><option value="mid">Mid</option><option value="senior">Senior</option></Select>
        <Select label="Job Type" value={draft.employment_type} onChange={(e) => set("employment_type", e.target.value)} className="text-xs">
          <option value="">Select Job Type</option><option value="full_time">Full time</option><option value="part_time">Part time</option><option value="contract">Contract</option><option value="internship">Internship</option><option value="freelance">Freelance</option></Select>
        <Button type="submit" className="h-10 min-w-[140px]"><Search className="h-4 w-4" /> Search</Button>
      </form>

      <div className="grid gap-5 lg:grid-cols-[minmax(230px,22%)_1fr]">
        <div className="space-y-5">
          <Card>
            <h2 className="text-center text-sm font-semibold">Let AI find your ideal job</h2>
            <p className="mt-1 text-center text-[10px] text-neutral-600">Upload your CV and get matched instantly</p>
            <button type="button" onClick={() => fileRef.current?.click()} aria-label="Choose resume file"
              className="mt-4 flex h-28 w-full flex-col items-center justify-center gap-2 rounded-2xl bg-neutral-100 text-[11px] text-neutral-700 transition hover:bg-neutral-200/70">
              <FileUp className="h-5 w-5" />{file ? <span className="max-w-[90%] truncate font-medium text-neutral-800">{file.name}</span> : "Click to upload PDF or DOCX"}
            </button>
            <input ref={fileRef} type="file" hidden accept=".pdf,.docx" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
            <Button className="mt-4 w-full rounded-xl" loading={match.isPending} onClick={() => match.mutate()} disabled={me?.role !== "job_seeker"}>Get Matched</Button>
            {upMsg && <p role="status" className="mt-3 text-center text-[11px] text-neutral-600">{upMsg}</p>}
            {matches && <button className="mt-2 w-full text-center text-[11px] text-neutral-500 underline" onClick={() => setMatches(null)}>Back to all jobs</button>}
          </Card>

          <Card className="space-y-4">
            <Select label="Company / Industry" value={draft.industry} onChange={(e) => { set("industry", e.target.value); }} className="text-xs">
              <option value="">All industries</option>{INDUSTRIES.map((i) => <option key={i}>{i}</option>)}</Select>
            <Select label="Work Schedule" value={draft.work_mode} onChange={(e) => set("work_mode", e.target.value)} className="text-xs">
              <option value="">Flexible Hours</option><option value="remote">Remote</option><option value="hybrid">Hybrid</option><option value="onsite">Onsite</option></Select>
            <div>
              <div className="mb-2 flex items-center justify-between"><span className="text-xs font-semibold">Salary Range</span><span className="rounded-lg bg-neutral-100 px-2 py-1 text-[10px]">Yearly</span></div>
              <div className="relative h-5">
                <div className="absolute left-0 right-0 top-2 h-0.5 rounded bg-neutral-200" />
                <div className="absolute top-2 h-0.5 rounded bg-black" style={{ left: `${(draft.salary_min / MAX_SALARY) * 100}%`, right: `${100 - (draft.salary_max / MAX_SALARY) * 100}%` }} />
                {(["salary_min", "salary_max"] as const).map((k) => (
                  <input key={k} type="range" min={0} max={MAX_SALARY} step={100000} value={draft[k]} aria-label={k === "salary_min" ? "Minimum salary" : "Maximum salary"}
                    onChange={(e) => { const v = Number(e.target.value); set(k, k === "salary_min" ? Math.min(v, draft.salary_max - 100000) : Math.max(v, draft.salary_min + 100000)); }}
                    className="pointer-events-none absolute inset-0 h-5 w-full appearance-none bg-transparent [&::-webkit-slider-thumb]:pointer-events-auto [&::-webkit-slider-thumb]:h-3 [&::-webkit-slider-thumb]:w-3 [&::-webkit-slider-thumb]:appearance-none [&::-webkit-slider-thumb]:rounded-full [&::-webkit-slider-thumb]:bg-black [&::-moz-range-thumb]:pointer-events-auto [&::-moz-range-thumb]:h-3 [&::-moz-range-thumb]:w-3 [&::-moz-range-thumb]:rounded-full [&::-moz-range-thumb]:border-0 [&::-moz-range-thumb]:bg-black" />))}
              </div>
              <div className="mt-1 flex justify-between text-[10px] text-neutral-500"><span>₹{(draft.salary_min / 100000).toFixed(0)}L</span><span>₹{(draft.salary_max / 100000).toFixed(0)}L</span></div>
            </div>
            <Select label="Sort by" value={draft.sort} onChange={(e) => set("sort", e.target.value)} className="text-xs">
              <option value="newest">Newest</option><option value="salary_high">Salary: high to low</option><option value="salary_low">Salary: low to high</option></Select>
            <div className="flex gap-2">
              <Button type="button" className="flex-1" onClick={submit as any}>Apply</Button>
              <Button type="button" variant="outline" className="flex-1" onClick={() => { setDraft(EMPTY); setApplied(EMPTY); setPage(1); setMatches(null); }}>Reset</Button>
            </div>
          </Card>
        </div>

        <div>
          {jobs.isError && !matches && <ErrorBox message={errMsg(jobs.error, "Could not load jobs")} onRetry={() => jobs.refetch()} />}
          <div className={cn("grid gap-4 sm:grid-cols-2 xl:grid-cols-3", jobs.isFetching && !matches && "opacity-80 transition-opacity")}>
            {jobs.isLoading && !matches && Array.from({ length: 9 }).map((_, i) => <JobCardSkeleton key={i} />)}
            {list.map((j) => <JobCard key={j.id} job={j} active={hover === j.id} onHover={setHover} match={(j as any).match_pct} />)}
          </div>
          {!jobs.isLoading && list.length === 0 && <Empty title="No jobs match your filters" hint="Try removing a filter or searching a broader keyword." />}
          {!matches && total > 0 && (
            <nav aria-label="Pagination" className="mt-6 flex items-center justify-center gap-3">
              <Button variant="white" size="sm" disabled={page <= 1} onClick={() => setPage(page - 1)} aria-label="Previous page"><ChevronLeft className="h-4 w-4" /></Button>
              <span className="text-xs text-neutral-700">Page {page} of {pages} · {total} jobs</span>
              <Button variant="white" size="sm" disabled={page >= pages} onClick={() => setPage(page + 1)} aria-label="Next page"><ChevronRight className="h-4 w-4" /></Button>
            </nav>)}
        </div>
      </div>
    </div>
  );
}
