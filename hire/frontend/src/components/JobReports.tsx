import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, FileSpreadsheet, FileText, Trophy } from "lucide-react";
import { useState } from "react";
import { Badge, Button, Card, ErrorBox, Input, Modal, Select, Skeleton, cn, fmtDate, label } from "@/components/ui";
import { STAGE_LABEL, api, errMsg } from "@/lib/api";
import { download as saveBlob } from "@/lib/format";

const TABS = [["leaderboard", "Top ranking"], ["tests", "Test-wise toppers"], ["candidates", "Filter candidates"], ["completed", "Completed all rounds"], ["interview", "Interview attendees"], ["proctoring", "Proctoring"], ["schedule", "Schedule everyone"], ["next", "Final step message"]] as const;
type Tab = (typeof TABS)[number][0];

export function RecordingPlayer({ kind, refId }: { kind: "assessment" | "interview"; refId: number }) {
  const info = useQuery({ queryKey: ["rec", kind, refId], queryFn: async () => (await api.get(`/recruiter/recordings/${kind}/${refId}`)).data });
  const [src, setSrc] = useState<string | null>(null);
  const [err, setErr] = useState("");
  const load = async () => {
    try { const r = await api.get(`/recruiter/recordings/${kind}/${refId}/video`, { responseType: "blob" }); setSrc(URL.createObjectURL(r.data)); } catch (e) { setErr(errMsg(e)); }
  };
  if (!info.data?.available) return <span className="text-xs text-neutral-500">No recording</span>;
  return (
    <div className="space-y-1">
      {!src ? <Button size="sm" variant="outline" onClick={load}>▶ Watch recording ({(info.data.size_bytes / 1048576).toFixed(1)} MB)</Button>
        : <><video src={src} controls className="w-full max-w-sm rounded-xl bg-black" aria-label="Candidate recording" /><a href={src} download={`${kind}-${refId}.webm`} className="text-xs underline">Download video</a></>}
      {err && <p className="text-xs text-red-600">{err}</p>}
    </div>
  );
}

const pct = (v: number | null | undefined) => (v == null ? "—" : `${v}%`);

function Table({ rows, cols }: { rows: any[]; cols: [string, (r: any) => React.ReactNode][] }) {
  if (!rows.length) return <p className="py-4 text-sm text-neutral-500">Nothing to show yet.</p>;
  return (
    <div className="overflow-x-auto"><table className="w-full text-left text-xs"><thead><tr className="border-b text-neutral-500">{cols.map(([h]) => <th key={h} className="px-2 py-2 font-medium">{h}</th>)}</tr></thead>
      <tbody>{rows.map((r) => <tr key={r.application_id} className="border-b last:border-0">{cols.map(([h, f]) => <td key={h} className="px-2 py-2 align-top">{f(r)}</td>)}</tr>)}</tbody></table></div>
  );
}

const TEST_LABEL: Record<string, string> = { aptitude: "Aptitude", technical: "Technical", interview: "AI interview" };

function Exports({ jobId, title, report, filters }: { jobId: number; title: string; report: string; filters?: Record<string, unknown> }) {
  const [busy, setBusy] = useState(""); const [err, setErr] = useState("");
  const go = async (fmt: "pdf" | "xlsx") => { setBusy(fmt); setErr(""); try { await saveBlob(api, `/recruiter/jobs/${jobId}/export.${fmt}`, `${title}-${report}.${fmt}`, { report, ...filters }); } catch (e) { setErr(errMsg(e)); } finally { setBusy(""); } };
  return <span className="inline-flex items-center gap-2"><Button size="sm" variant="outline" loading={busy === "pdf"} onClick={() => go("pdf")}><FileText className="h-3.5 w-3.5" /> PDF</Button><Button size="sm" variant="outline" loading={busy === "xlsx"} onClick={() => go("xlsx")}><FileSpreadsheet className="h-3.5 w-3.5" /> Excel</Button>{err && <span className="text-xs text-red-600">{err}</span>}</span>;
}

function TestToppers({ job }: { job: { id: number; title: string } }) {
  const [t, setT] = useState<"overall" | "aptitude" | "technical" | "interview">("overall");
  const q = useQuery({ queryKey: ["leaderboards", job.id], queryFn: async () => (await api.get(`/recruiter/jobs/${job.id}/leaderboards`)).data });
  if (q.isLoading) return <Skeleton className="h-40" />;
  if (q.isError) return <ErrorBox message={errMsg(q.error)} />;
  const rows = q.data[t] as any[];
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2"><div className="flex gap-1.5">{(["overall", "aptitude", "technical", "interview"] as const).map((k) => <button key={k} onClick={() => setT(k)} className={cn("rounded-full px-3 py-1.5 text-xs font-medium", t === k ? "bg-black text-white" : "bg-neutral-100 hover:bg-neutral-200")}>{k === "overall" ? "Overall" : TEST_LABEL[k]}</button>)}</div>
        <Exports jobId={job.id} title={job.title} report={t === "overall" ? "leaderboard" : t} /></div>
      {rows.length ? <ol className="space-y-1.5">{rows.slice(0, 10).map((r, i) => (
        <li key={r.application_id} className="flex items-center gap-3 rounded-xl bg-neutral-50 p-2.5 text-sm"><span className={cn("flex h-7 w-7 items-center justify-center rounded-full text-xs font-bold", i === 0 ? "bg-amber-300" : i === 1 ? "bg-neutral-300" : i === 2 ? "bg-orange-300" : "bg-white")}>{i < 3 ? <Trophy className="h-3.5 w-3.5" /> : i + 1}</span>
          <span className="min-w-0 flex-1"><b>{r.candidate}</b><span className="block truncate text-xs text-neutral-500">{r.email}</span></span>
          <span className="text-right"><b>{t === "overall" ? `${r.percentage}%` : `${r.score}/${r.total}`}</b>{t !== "overall" && <span className="block text-xs text-neutral-500">{r.percentage}%</span>}</span></li>))}</ol>
        : <p className="py-4 text-sm text-neutral-500">Nobody has completed this test yet.</p>}
    </div>
  );
}

function FilterCandidates({ job }: { job: { id: number; title: string } }) {
  const [f, setF] = useState({ q: "", stage: "", min_percentage: "", max_percentage: "", test: "", passed: "", flagged: "", sort: "marks" });
  const params = Object.fromEntries(Object.entries(f).filter(([, v]) => v !== ""));
  const q = useQuery({ queryKey: ["cands", job.id, params], queryFn: async () => (await api.get(`/recruiter/jobs/${job.id}/candidates`, { params })).data });
  const set = (k: string, v: string) => setF({ ...f, [k]: v });
  return (
    <div className="space-y-3">
      <div className="grid gap-2 sm:grid-cols-4">
        <Input label="Search name or email" value={f.q} onChange={(e) => set("q", e.target.value)} />
        <Select label="Stage" value={f.stage} onChange={(e) => set("stage", e.target.value)}><option value="">Any stage</option>{Object.entries(STAGE_LABEL).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</Select>
        <Select label="Test" value={f.test} onChange={(e) => set("test", e.target.value)}><option value="">Overall marks</option>{Object.entries(TEST_LABEL).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</Select>
        <Select label="Sort by" value={f.sort} onChange={(e) => set("sort", e.target.value)}><option value="marks">Highest marks</option><option value="name">Name</option><option value="ats">ATS score</option><option value="violations">Most violations</option></Select>
        <Input label="Min %" type="number" min={0} max={100} value={f.min_percentage} onChange={(e) => set("min_percentage", e.target.value)} />
        <Input label="Max %" type="number" min={0} max={100} value={f.max_percentage} onChange={(e) => set("max_percentage", e.target.value)} />
        <Select label="Test result" value={f.passed} onChange={(e) => set("passed", e.target.value)}><option value="">Any</option><option value="true">Passed</option><option value="false">Failed</option></Select>
        <Select label="Proctoring" value={f.flagged} onChange={(e) => set("flagged", e.target.value)}><option value="">Any</option><option value="true">Flagged (3+ violations)</option><option value="false">Clean</option></Select></div>
      <div className="flex items-center justify-between"><p className="text-xs text-neutral-500">{q.data ? `${q.data.count} candidate(s)` : ""}</p>
        <Exports jobId={job.id} title={job.title} report="all" filters={{ q: f.q || undefined, stage: f.stage || undefined, min_percentage: f.min_percentage || undefined, test: f.test || undefined }} /></div>
      {q.isError ? <ErrorBox message={errMsg(q.error)} /> : <Table rows={q.data?.candidates ?? []} cols={[["Candidate", (r) => <>{r.candidate}<br /><span className="text-neutral-500">{r.email}</span></>], ["Aptitude", (r) => r.aptitude_score ?? "—"], ["Technical", (r) => r.technical_score ?? "—"], ["AI interview", (r) => r.interview_score ?? "—"], ["%", (r) => pct(r.percentage)], ["ATS", (r) => r.ats_score ?? "—"], ["Flags", (r) => r.violations], ["Stage", (r) => STAGE_LABEL[r.stage]]]} />}
    </div>
  );
}

function localToIso(v: string) { return new Date(v).toISOString(); }

function ScheduleAll({ jobId }: { jobId: number }) {
  const qc = useQueryClient();
  const wins = useQuery({ queryKey: ["windows", jobId], queryFn: async () => (await api.get<any[]>(`/recruiter/jobs/${jobId}/round-windows`)).data });
  const [kind, setKind] = useState("aptitude"); const [opens, setOpens] = useState(""); const [closes, setCloses] = useState(""); const [msg, setMsg] = useState("");
  const setWin = useMutation({
    mutationFn: async () => (await api.put(`/recruiter/jobs/${jobId}/round-windows`, { kind, opens_at: localToIso(opens), closes_at: closes ? localToIso(closes) : null })).data,
    onSuccess: (d) => { setMsg(`Saved. ${d.notified} of ${d.candidates_at_stage} candidates at this stage were notified by email and in-app.`); qc.invalidateQueries({ queryKey: ["windows", jobId] }); }, onError: (e) => setMsg(errMsg(e)),
  });
  const clear = useMutation({ mutationFn: (k: string) => api.delete(`/recruiter/jobs/${jobId}/round-windows/${k}`), onSuccess: () => qc.invalidateQueries({ queryKey: ["windows", jobId] }) });
  const [when, setWhen] = useState(""); const [mode, setMode] = useState("video"); const [loc, setLoc] = useState(""); const [dur, setDur] = useState(30); const [note, setNote] = useState(""); const [msg2, setMsg2] = useState("");
  const bulk = useMutation({
    mutationFn: async () => (await api.post(`/recruiter/jobs/${jobId}/bulk-interview`, { scheduled_at: localToIso(when), mode, location: loc || undefined, duration_minutes: dur, note: note || undefined })).data,
    onSuccess: (d) => { setMsg2(`Interview added for ${d.created} candidates (${d.skipped_duplicates} already had this slot). Everyone was notified.`); qc.invalidateQueries({ queryKey: ["schedule"] }); }, onError: (e) => setMsg2(errMsg(e)),
  });
  return (
    <div className="grid gap-5 lg:grid-cols-2">
      <section><h3 className="font-semibold">Common test window</h3>
        <p className="mb-2 text-xs text-neutral-500">Everyone at that stage sits the round in the same window, e.g. 100 candidates on one date and time. Candidates cannot start before it opens or after it closes.</p>
        <form onSubmit={(e) => { e.preventDefault(); setWin.mutate(); }} className="grid gap-2 sm:grid-cols-2">
          <Select label="Round" value={kind} onChange={(e) => setKind(e.target.value)}><option value="aptitude">Aptitude test</option><option value="technical">Technical test</option><option value="ai_interview">AI interview</option></Select>
          <span />
          <label className="text-xs font-semibold">Opens<input type="datetime-local" required value={opens} onChange={(e) => setOpens(e.target.value)} className="mt-1 w-full rounded-xl bg-neutral-100 px-3 py-2 text-sm font-normal" /></label>
          <label className="text-xs font-semibold">Closes<input type="datetime-local" value={closes} min={opens} onChange={(e) => setCloses(e.target.value)} className="mt-1 w-full rounded-xl bg-neutral-100 px-3 py-2 text-sm font-normal" /></label>
          <Button type="submit" size="sm" loading={setWin.isPending} className="sm:col-span-2">Set window & notify everyone</Button></form>
        {msg && <p role="status" className="mt-2 text-xs text-neutral-600">{msg}</p>}
        <ul className="mt-3 space-y-1 text-xs">{(wins.data ?? []).map((w) => <li key={w.kind} className="flex items-center gap-2 rounded-xl bg-neutral-50 p-2"><Badge tone="blue">{label(w.kind)}</Badge><span className="flex-1">{fmtDate(w.opens_at)}{w.closes_at ? ` → ${fmtDate(w.closes_at)}` : ""}</span><Button size="sm" variant="ghost" onClick={() => clear.mutate(w.kind)}>Remove</Button></li>)}</ul>
      </section>
      <section><h3 className="font-semibold">Add one interview date for everyone</h3>
        <p className="mb-2 text-xs text-neutral-500">Creates the same interview slot for every open applicant of this job and notifies them.</p>
        <form onSubmit={(e) => { e.preventDefault(); bulk.mutate(); }} className="grid gap-2 sm:grid-cols-2">
          <label className="text-xs font-semibold">Date & time<input type="datetime-local" required value={when} onChange={(e) => setWhen(e.target.value)} className="mt-1 w-full rounded-xl bg-neutral-100 px-3 py-2 text-sm font-normal" /></label>
          <Select label="Type" value={mode} onChange={(e) => setMode(e.target.value)}><option value="ai">AI interview</option><option value="video">Video call</option><option value="onsite">Onsite</option></Select>
          <Input label={mode === "video" ? "Meeting link (https://…)" : mode === "onsite" ? "Address" : "Link (optional)"} required={mode !== "ai"} value={loc} onChange={(e) => setLoc(e.target.value)} />
          <Input label="Duration (min)" type="number" min={10} max={240} value={dur} onChange={(e) => setDur(Number(e.target.value))} />
          <div className="sm:col-span-2"><Input label="Note (optional)" value={note} onChange={(e) => setNote(e.target.value)} /></div>
          <Button type="submit" size="sm" loading={bulk.isPending} className="sm:col-span-2">Schedule for everyone</Button></form>
        {msg2 && <p role="status" className="mt-2 text-xs text-neutral-600">{msg2}</p>}
      </section>
    </div>
  );
}

function NextStep({ rows }: { rows: any[] }) {
  const eligible = rows.filter((r) => r.interview_done && !["selected", "rejected"].includes(r.stage));
  const [sel, setSel] = useState<number[]>([]);
  const [mode, setMode] = useState("video"); const [platform, setPlatform] = useState("zoom"); const [when, setWhen] = useState(""); const [link, setLink] = useState(""); const [addr, setAddr] = useState(""); const [dur, setDur] = useState(45); const [note, setNote] = useState("");
  const [res, setRes] = useState<any>(null); const [err, setErr] = useState("");
  const send = useMutation({
    mutationFn: async () => (await api.post("/recruiter/next-step", { application_ids: sel, mode, platform, scheduled_at: localToIso(when), meeting_link: mode === "video" ? link : undefined, address: mode === "onsite" ? addr : undefined, duration_minutes: dur, note: note || undefined })).data,
    onSuccess: (d) => { setRes(d); setErr(""); setSel([]); }, onError: (e) => setErr(errMsg(e)),
  });
  return (
    <div className="grid gap-5 lg:grid-cols-[1fr_1fr]">
      <section><h3 className="font-semibold">Candidates who finished every round</h3>
        <p className="mb-2 text-xs text-neutral-500">Review each AI interview first. Candidates without a submitted review are skipped.</p>
        {eligible.length ? <><label className="mb-1 flex items-center gap-2 text-xs"><input type="checkbox" checked={sel.length === eligible.length} onChange={(e) => setSel(e.target.checked ? eligible.map((r) => r.application_id) : [])} />Select all ({eligible.length})</label>
          <ul className="max-h-72 space-y-1 overflow-y-auto">{eligible.map((r) => (
            <li key={r.application_id}><label className="flex items-center gap-2 rounded-xl bg-neutral-50 p-2 text-xs"><input type="checkbox" checked={sel.includes(r.application_id)} onChange={(e) => setSel(e.target.checked ? [...sel, r.application_id] : sel.filter((x) => x !== r.application_id))} />
              <span className="flex-1"><b>{r.candidate}</b><br />{pct(r.percentage)} · interview {r.interview_score ?? "—"}</span>{r.interview_rating != null ? <Badge tone="green">Reviewed {r.interview_rating}★</Badge> : <Badge tone="amber">Not reviewed</Badge>}</label></li>))}</ul></>
          : <p className="py-3 text-sm text-neutral-500">Nobody has completed the AI interview yet.</p>}
      </section>
      <section><h3 className="font-semibold">Next step message</h3>
        <form onSubmit={(e) => { e.preventDefault(); setRes(null); send.mutate(); }} className="grid gap-2 sm:grid-cols-2">
          <Select label="Next step" value={mode} onChange={(e) => setMode(e.target.value)}><option value="video">Video call</option><option value="onsite">Onsite meeting</option></Select>
          {mode === "video" ? <Select label="Platform" value={platform} onChange={(e) => setPlatform(e.target.value)}><option value="zoom">Zoom</option><option value="meet">Google Meet</option><option value="teams">Microsoft Teams</option><option value="other">Other</option></Select> : <span />}
          <label className="text-xs font-semibold">Date & time<input type="datetime-local" required value={when} onChange={(e) => setWhen(e.target.value)} className="mt-1 w-full rounded-xl bg-neutral-100 px-3 py-2 text-sm font-normal" /></label>
          <Input label="Duration (min)" type="number" min={10} max={480} value={dur} onChange={(e) => setDur(Number(e.target.value))} />
          {mode === "video" ? <div className="sm:col-span-2"><Input label="Meeting link" required placeholder="https://zoom.us/j/…" value={link} onChange={(e) => setLink(e.target.value)} /></div>
            : <div className="sm:col-span-2"><Input label="Office address" required value={addr} onChange={(e) => setAddr(e.target.value)} /></div>}
          <div className="sm:col-span-2"><Input label="Note (optional)" value={note} onChange={(e) => setNote(e.target.value)} /></div>
          {err && <div className="sm:col-span-2"><ErrorBox message={err} /></div>}
          <Button type="submit" size="sm" disabled={!sel.length} loading={send.isPending} className="sm:col-span-2">Send to {sel.length || "…"} candidate{sel.length === 1 ? "" : "s"}</Button></form>
        {res && <div role="status" className="mt-2 rounded-xl bg-emerald-50 p-3 text-xs text-emerald-800">Sent to {res.sent} candidate(s) as a chat message, notification and email.
          {res.skipped.length > 0 && <ul className="mt-1 list-disc pl-4 text-amber-700">{res.skipped.map((s: any) => <li key={s.application_id}>{s.candidate ?? `#${s.application_id}`}: {s.reason}</li>)}</ul>}</div>}
      </section>
    </div>
  );
}

export function JobReports({ job, onClose }: { job: { id: number; title: string }; onClose: () => void }) {
  const [tab, setTab] = useState<Tab>("leaderboard");
  const q = useQuery({ queryKey: ["reports", job.id], queryFn: async () => (await api.get(`/recruiter/jobs/${job.id}/reports`)).data });
  const d = q.data;
  const csv = async (report: string) => {
    const r = await api.get(`/recruiter/jobs/${job.id}/export.csv`, { params: { report }, responseType: "blob" });
    const a = document.createElement("a"); a.href = URL.createObjectURL(r.data); a.download = `${job.title}-${report}.csv`; a.click(); URL.revokeObjectURL(a.href);
  };
  const S = d?.summary;
  return (
    <Modal open onClose={onClose} title={`Reports · ${job.title}`} wide>
      {q.isLoading ? <Skeleton className="h-48" /> : q.isError ? <ErrorBox message={errMsg(q.error)} /> : (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-5 text-center">
            {([["Applicants", S.applicants], ["Took aptitude", S.took_aptitude], ["Took technical", S.took_technical], ["Finished interview", S.completed_interview], ["Avg marks", pct(S.average_percentage)]] as const).map(([l, v]) => <Card key={l} className="p-3"><p className="text-xl font-light">{v}</p><p className="text-[11px] text-neutral-500">{l}</p></Card>)}</div>
          <div className="space-y-1">{Object.entries<number>(d.funnel).filter(([, n]) => n > 0).map(([s, n]) => (
            <div key={s} className="flex items-center gap-2 text-[11px]"><span className="w-36 shrink-0 text-neutral-600">{STAGE_LABEL[s]}</span><div className="h-2 flex-1 rounded-full bg-neutral-100"><div className={cn("h-2 rounded-full", s === "rejected" ? "bg-red-400" : "bg-black")} style={{ width: `${(100 * n) / S.applicants}%` }} /></div><b>{n}</b></div>))}</div>
          <div role="tablist" className="flex flex-wrap gap-1.5 border-b pb-2">{TABS.map(([k, l]) => <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)} className={cn("rounded-full px-3 py-1.5 text-xs font-medium", tab === k ? "bg-black text-white" : "bg-neutral-100 hover:bg-neutral-200")}>{l}</button>)}</div>
          {tab === "tests" && <TestToppers job={job} />}
          {tab === "candidates" && <FilterCandidates job={job} />}
          {tab === "leaderboard" && <><div className="flex justify-end gap-2"><Exports jobId={job.id} title={job.title} report="leaderboard" /><Button size="sm" variant="outline" onClick={() => csv("leaderboard")}><Download className="h-3.5 w-3.5" /> Leaderboard CSV</Button><Button size="sm" variant="outline" onClick={() => csv("all")}><Download className="h-3.5 w-3.5" /> Full report CSV</Button></div>
            <Table rows={d.leaderboard} cols={[["Rank", (r) => <b>#{r.rank}</b>], ["Candidate", (r) => <>{r.candidate}<br /><span className="text-neutral-500">{r.email}</span></>], ["Aptitude", (r) => r.aptitude_score ?? "—"], ["Technical", (r) => r.technical_score ?? "—"], ["Marks", (r) => `${r.marks}/${r.marks_possible}`], ["%", (r) => pct(r.percentage)], ["AI interview", (r) => r.interview_score ?? "—"], ["Stage", (r) => STAGE_LABEL[r.stage]]]} /></>}
          {tab === "completed" && <><div className="flex items-center justify-between"><p className="text-xs text-neutral-500">{S.completed_all_rounds} candidate(s) finished aptitude, technical and the AI interview.</p><Button size="sm" variant="outline" onClick={() => csv("attended")}><Download className="h-3.5 w-3.5" /> CSV</Button></div>
            <Table rows={d.completed_all_rounds} cols={[["Rank", (r) => `#${r.rank}`], ["Candidate", (r) => r.candidate], ["Marks %", (r) => pct(r.percentage)], ["AI interview", (r) => r.interview_score], ["Recruiter rating", (r) => (r.interview_rating != null ? `${r.interview_rating}★` : "Pending review")]]} />
            <h4 className="pt-2 text-xs font-semibold text-neutral-500">Not yet finished</h4><Table rows={d.not_attended} cols={[["Candidate", (r) => r.candidate], ["Aptitude", (r) => (r.aptitude_done ? "✓" : "—")], ["Technical", (r) => (r.technical_done ? "✓" : "—")], ["Interview", (r) => (r.interview_done ? "✓" : "—")], ["Stage", (r) => STAGE_LABEL[r.stage]]]} /></>}
          {tab === "interview" && <Table rows={d.interview_attendees} cols={[["Candidate", (r) => r.candidate], ["AI score", (r) => r.interview_score], ["Rating", (r) => (r.interview_rating != null ? `${r.interview_rating}★` : "Not reviewed")], ["Flags", (r) => r.violations], ["Recording", (r) => (r.interview_id ? <RecordingPlayer kind="interview" refId={r.interview_id} /> : "—")]]} />}
          {tab === "proctoring" && <><div className="flex justify-end"><Button size="sm" variant="outline" onClick={() => csv("proctoring")}><Download className="h-3.5 w-3.5" /> CSV</Button></div>
            <Table rows={d.proctoring} cols={[["Candidate", (r) => r.candidate], ["Violations", (r) => <Badge tone={r.violations >= 3 ? "red" : r.violations ? "amber" : "green"}>{r.violations}</Badge>], ["Ended early", (r) => (r.aptitude_terminated || r.technical_terminated ? "Yes" : "No")],
              ["Recordings", (r) => <div className="space-y-2">{r.aptitude_attempt_id && <div><p className="text-neutral-500">Aptitude</p><RecordingPlayer kind="assessment" refId={r.aptitude_attempt_id} /></div>}{r.technical_attempt_id && <div><p className="text-neutral-500">Technical</p><RecordingPlayer kind="assessment" refId={r.technical_attempt_id} /></div>}{r.interview_id && <div><p className="text-neutral-500">AI interview</p><RecordingPlayer kind="interview" refId={r.interview_id} /></div>}</div>]]} /></>}
          {tab === "schedule" && <ScheduleAll jobId={job.id} />}
          {tab === "next" && <NextStep rows={d.leaderboard.concat(d.interview_attendees.filter((r: any) => !d.leaderboard.some((l: any) => l.application_id === r.application_id)))} />}
        </div>)}
    </Modal>
  );
}
