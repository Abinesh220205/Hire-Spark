import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Search, Send } from "lucide-react";
import { useMemo, useState } from "react";
import { Badge, Button, ErrorBox, Input, Modal, Skeleton, cn } from "@/components/ui";
import { api, errMsg } from "@/lib/api";

interface Cand { application_id: number; candidate: string; email: string; stage: string; ats_score: number | null; aptitude_score: number | null; aptitude_total: number | null; aptitude_done: boolean; aptitude_passed: boolean | null;
  technical_score: number | null; technical_total: number | null; technical_done: boolean; technical_passed: boolean | null; interview_done: boolean; interview_score: number | null; interview_rating: number | null; violations: number; percentage: number | null }
interface Round { key: "resume" | "aptitude" | "technical" | "ai_interview"; label: string; next_label: string; candidates: Cand[] }
const NEED: Record<string, string> = { resume: "aptitude", aptitude: "aptitude", technical: "technical", ai_interview: "ai_interview" };

/** The score shown for a candidate in a round, as a 0-100 number (null = not taken yet). */
function metric(r: Round["key"], c: Cand): number | null {
  if (r === "resume") return c.ats_score;
  if (r === "aptitude") return c.aptitude_done && c.aptitude_total ? Math.round((100 * (c.aptitude_score ?? 0)) / c.aptitude_total) : null;
  if (r === "technical") return c.technical_done && c.technical_total ? Math.round((100 * (c.technical_score ?? 0)) / c.technical_total) : null;
  return c.interview_done ? c.interview_score : null;
}

/** Recruiter round board: tick the worthy candidates of the (filtered) list and move them to the next round.
 *  Visible candidates you leave unticked receive a polite decline. */
export function RoundBoard({ job, onClose, onQuestions }: { job: { id: number; title: string }; onClose: () => void; onQuestions: () => void }) {
  const qc = useQueryClient();
  const board = useQuery({ queryKey: ["rounds", job.id], queryFn: async () => (await api.get<{ questions: Record<string, number>; rounds: Round[] }>(`/recruiter/jobs/${job.id}/rounds`)).data });
  const [tab, setTab] = useState<Round["key"]>("resume");
  const [ticked, setTicked] = useState<Set<number>>(new Set());
  const [q, setQ] = useState(""); const [min, setMin] = useState(""); const [onlyDone, setOnlyDone] = useState(false);
  const [when, setWhen] = useState(""); const [note, setNote] = useState("");
  const [confirm, setConfirm] = useState(false); const [result, setResult] = useState<any>(null); const [err, setErr] = useState("");
  const round = board.data?.rounds.find((r) => r.key === tab);
  const visible = useMemo(() => (round?.candidates ?? []).filter((c) => {
    if (q && !`${c.candidate} ${c.email}`.toLowerCase().includes(q.toLowerCase())) return false;
    const m = metric(tab, c);
    if (onlyDone && m === null) return false;
    if (min !== "" && (m ?? -1) < Number(min)) return false;
    return true;
  }), [round, q, min, onlyDone, tab]);
  const tickedVisible = visible.filter((c) => ticked.has(c.application_id));
  const unticked = visible.filter((c) => !ticked.has(c.application_id));
  const toggle = (id: number) => setTicked((p) => { const n = new Set(p); n.has(id) ? n.delete(id) : n.add(id); return n; });
  const hasQ = (board.data?.questions[NEED[tab]] ?? 0) > 0;
  const nextHasQ = tab === "ai_interview" ? true : (board.data?.questions[tab === "resume" ? "aptitude" : tab === "aptitude" ? "technical" : "ai_interview"] ?? 0) > 0;
  void hasQ;
  const go = useMutation({
    mutationFn: async () => (await api.post(`/recruiter/jobs/${job.id}/advance`, {
      from_round: tab, advance_ids: tickedVisible.map((c) => c.application_id), decline_ids: unticked.map((c) => c.application_id),
      schedule_at: when ? new Date(when).toISOString() : undefined, decline_note: note || undefined })).data,
    onSuccess: (r) => { setResult(r); setConfirm(false); setTicked(new Set()); setErr(""); qc.invalidateQueries({ queryKey: ["rounds", job.id] }); qc.invalidateQueries({ queryKey: ["recruiter-jobs"] }); },
    onError: (e) => { setConfirm(false); setErr(errMsg(e)); },
  });
  const nextLabel = round?.next_label ?? "";
  const cols = tab === "resume" ? ["ATS"] : tab === "aptitude" ? ["Aptitude"] : tab === "technical" ? ["Technical"] : ["Interview", "Review"];
  return (
    <Modal open onClose={onClose} title={`Round board · ${job.title}`} wide>
      <p className="text-xs text-neutral-600">Filter the list, <b>tick the candidates worth moving on</b> and press the button. Everyone visible but not ticked gets a polite decline message; candidates hidden by your filter are left untouched.</p>
      <div className="mt-3 flex gap-1 overflow-x-auto rounded-full bg-neutral-100 p-1 text-xs font-medium" role="tablist">
        {board.data?.rounds.map((r) => <button key={r.key} role="tab" aria-selected={tab === r.key} onClick={() => { setTab(r.key); setTicked(new Set()); setResult(null); setErr(""); }}
          className={cn("flex-1 whitespace-nowrap rounded-full px-3 py-1.5", tab === r.key ? "bg-white shadow" : "text-neutral-600")}>{r.label} <span className="text-neutral-400">({r.candidates.length})</span></button>)}
      </div>
      {board.isLoading ? <Skeleton className="mt-4 h-40" /> : board.isError ? <ErrorBox message={errMsg(board.error)} /> : round && (<>
        {!nextHasQ && <div className="mt-3 flex flex-wrap items-center gap-2 rounded-2xl bg-amber-50 p-3 text-xs text-amber-900"><span>The <b>{nextLabel}</b> has no questions yet. Write your own before advancing anyone.</span><Button size="sm" variant="outline" onClick={onQuestions}>Add questions</Button></div>}
        <div className="mt-3 grid gap-2 sm:grid-cols-4">
          <label className="relative sm:col-span-2"><Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-neutral-400" /><input aria-label="Search candidates" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search name or email" className="w-full rounded-xl bg-neutral-100 py-2.5 pl-9 pr-3 text-sm" /></label>
          <input aria-label="Minimum score" type="number" min={0} max={100} value={min} onChange={(e) => setMin(e.target.value)} placeholder="Min score %" className="rounded-xl bg-neutral-100 px-3 py-2.5 text-sm" />
          <label className="flex items-center gap-2 rounded-xl bg-neutral-100 px-3 py-2.5 text-xs"><input type="checkbox" checked={onlyDone} onChange={(e) => setOnlyDone(e.target.checked)} />Completed only</label>
        </div>
        <div className="mt-3 overflow-x-auto rounded-2xl border border-neutral-200">
          <table className="w-full text-left text-sm"><thead className="bg-neutral-50 text-xs text-neutral-500"><tr>
            <th className="w-10 px-3 py-2"><input type="checkbox" aria-label="Tick all visible" checked={!!visible.length && tickedVisible.length === visible.length} onChange={(e) => setTicked(e.target.checked ? new Set(visible.map((c) => c.application_id)) : new Set())} /></th>
            <th>Candidate</th>{cols.map((c) => <th key={c}>{c}</th>)}<th>Flags</th></tr></thead>
            <tbody>{visible.map((c) => { const m = metric(tab, c); return (
              <tr key={c.application_id} className={cn("border-t border-neutral-100", ticked.has(c.application_id) && "bg-emerald-50/60")}>
                <td className="px-3 py-2"><input type="checkbox" aria-label={`Tick ${c.candidate}`} checked={ticked.has(c.application_id)} onChange={() => toggle(c.application_id)} /></td>
                <td className="py-2"><p className="font-medium">{c.candidate}</p><p className="text-xs text-neutral-500">{c.email}</p></td>
                <td>{m === null ? <span className="text-xs text-neutral-400">Not taken</span> : <b>{m}%</b>}</td>
                {tab === "ai_interview" && <td>{c.interview_rating ? <Badge tone="green">{c.interview_rating}/5</Badge> : <span className="text-xs text-neutral-400">Not reviewed</span>}</td>}
                <td>{c.violations > 0 && <Badge tone="red">{c.violations} proctor flags</Badge>}</td></tr>); })}
              {!visible.length && <tr><td colSpan={5} className="py-8 text-center text-xs text-neutral-500">No candidates in this round{q || min || onlyDone ? " match your filter" : " yet"}.</td></tr>}</tbody></table>
        </div>
        {tab === "ai_interview" && <p className="mt-2 text-xs text-neutral-500">Selecting needs a completed interview and your review (Applicants → Review). Selected candidates receive a congratulation message from you.</p>}
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          {tab !== "ai_interview" && <Input label={tab === "technical" ? "Interview slot / deadline (optional)" : "Deadline for the next test (optional)"} type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} />}
          <Input label="Extra line for declined candidates (optional)" maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} placeholder="e.g. Please apply again in 6 months" />
        </div>
        {err && <div className="mt-3"><ErrorBox message={err} /></div>}
        {result && <div role="status" className="mt-3 rounded-2xl bg-emerald-50 p-3 text-xs text-emerald-900"><CheckCircle2 className="mr-1 inline h-4 w-4" />Moved <b>{result.advanced.length}</b> to {nextLabel}, politely declined <b>{result.declined.length}</b>.
          {result.skipped.length > 0 && <ul className="mt-1 list-disc pl-5 text-amber-800">{result.skipped.map((s: any) => <li key={s.application_id}>{s.candidate ?? `#${s.application_id}`}: {s.reason}</li>)}</ul>}</div>}
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
          <p className="text-xs text-neutral-600"><b>{tickedVisible.length}</b> ticked · <b>{unticked.length}</b> will be declined · {visible.length} shown</p>
          <Button disabled={!visible.length || !nextHasQ} onClick={() => setConfirm(true)}><Send className="h-4 w-4" /> {tab === "ai_interview" ? "Select ticked" : `Move ticked to ${nextLabel}`}</Button>
        </div>
      </>)}
      <Modal open={confirm} onClose={() => setConfirm(false)} title="Confirm decision">
        <p className="text-sm">Move <b>{tickedVisible.length}</b> candidate(s) to <b>{nextLabel}</b>{tickedVisible.length && tab === "ai_interview" ? " and send them your congratulations" : ""}?</p>
        {unticked.length > 0 && <p className="mt-2 rounded-xl bg-red-50 p-3 text-sm text-red-800"><b>{unticked.length}</b> unticked candidate(s) will be politely declined and notified by email. This cannot be undone.</p>}
        <div className="mt-4 flex justify-end gap-2"><Button variant="outline" onClick={() => setConfirm(false)}>Cancel</Button><Button loading={go.isPending} onClick={() => go.mutate()}>Confirm</Button></div>
      </Modal>
    </Modal>
  );
}
