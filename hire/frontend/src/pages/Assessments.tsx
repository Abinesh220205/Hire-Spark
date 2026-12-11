import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Clock, XCircle } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ProctorPanel, useProctor, ViolationKind } from "@/components/Proctor";
import { Badge, Button, Card, Empty, ErrorBox, Skeleton, cn, label } from "@/components/ui";
import { api, errMsg } from "@/lib/api";

interface Q { id: number; category: string; difficulty: string; qtype: "mcq" | "coding" | "debug" | "sql" | "blank" | "program" | "web"; prompt: string; marks: number; options?: string[]; starter_code?: string; schema_hint?: string; language?: string; samples?: { input: string; expected: string }[]; languages?: Record<string, boolean>; starters?: Record<string, string> }
interface Session { attempt_id: number; deadline: string; questions: Q[]; violations: number; max_violations: number }

function Timer({ deadline, onExpire }: { deadline: string; onExpire: () => void }) {
  const [left, setLeft] = useState(() => Math.max(0, new Date(deadline).getTime() - Date.now()));
  const fired = useRef(false);
  useEffect(() => {
    const t = setInterval(() => {
      const l = Math.max(0, new Date(deadline).getTime() - Date.now());
      setLeft(l);
      if (l === 0 && !fired.current) { fired.current = true; onExpire(); }
    }, 500);
    return () => clearInterval(t);
  }, [deadline, onExpire]);
  const m = Math.floor(left / 60000), s = Math.floor((left % 60000) / 1000);
  return <span role="timer" aria-live="off" className={cn("flex items-center gap-1.5 rounded-full px-4 py-2 text-sm font-semibold tabular-nums", left < 120000 ? "bg-red-600 text-white" : "bg-black text-white")}><Clock className="h-4 w-4" />{String(m).padStart(2, "0")}:{String(s).padStart(2, "0")}</span>;
}

function Result({ r, onDone }: { r: any; onDone: () => void }) {
  return (
    <div className="mx-auto max-w-3xl space-y-4 pt-8">
      <Card className="p-6 text-center">
        {r.passed ? <CheckCircle2 className="mx-auto h-10 w-10 text-emerald-500" /> : <XCircle className="mx-auto h-10 w-10 text-red-500" />}
        <h1 className="mt-2 text-2xl font-semibold">{r.terminated ? "Test ended: proctoring violations" : "Test submitted"}</h1>
        <p className="mt-1 text-4xl font-light">{r.score} <span className="text-lg text-neutral-600">/ {r.total_marks}</span></p>
        <p className="text-sm text-neutral-500">You scored {r.score}/{r.total_marks} (pass mark {r.pass_mark}). {r.passed ? "Well done! " : ""}The recruiter reviews every candidate and will tell you if you move to the next round.</p>
        <div className="mt-4 flex justify-center gap-2"><Button onClick={onDone}>Back to assessments</Button><Link to="/applications"><Button variant="outline">View pipeline</Button></Link></div>
      </Card>
      <h2 className="px-2 text-sm font-semibold">Review & explanations</h2>
      {r.review.map((q: any, i: number) => (
        <Card key={q.question_id} className="p-4 text-sm">
          <div className="flex items-start justify-between gap-3"><p className="font-medium"><span className="mr-2 text-neutral-600">{i + 1}.</span><span className="whitespace-pre-line">{q.prompt}</span></p>
            <Badge tone={q.correct ? "green" : q.marks_awarded ? "amber" : "red"}>{q.marks_awarded}/{q.marks}</Badge></div>
          {q.options && <ul className="mt-2 space-y-1 text-xs">{q.options.map((o: string, k: number) => (
            <li key={k} className={cn("rounded-lg px-2 py-1", k === q.correct_index && "bg-emerald-50 font-medium text-emerald-700", String(k) === q.your_answer && k !== q.correct_index && "bg-red-50 text-red-700")}>{o}{String(k) === q.your_answer && " (your answer)"}</li>))}</ul>}
          {q.detail && <p className="mt-2 text-xs text-neutral-600">Tests passed: {q.detail.passed}/{q.detail.total}{q.detail.error && ` · ${q.detail.error}`}</p>}
          {q.explanation && <p className="mt-2 rounded-xl bg-neutral-50 p-2.5 text-xs text-neutral-600">💡 {q.explanation}</p>}
        </Card>))}
    </div>
  );
}

const LANG_LABEL: Record<string, string> = { python: "Python 3", java: "Java", javascript: "JavaScript (Node)", c: "C", cpp: "C++" };

function CodeBox({ value, onChange, rows = 14, label: aria }: { value: string; onChange: (v: string) => void; rows?: number; label: string }) {
  return (
    <textarea data-allow-select-all spellCheck={false} value={value} onChange={(e) => onChange(e.target.value)}
      onKeyDown={(e) => { if (e.key === "Tab") { e.preventDefault(); const t = e.currentTarget, s = t.selectionStart; t.setRangeText("    ", s, t.selectionEnd, "end"); onChange(t.value); } }}
      aria-label={aria} rows={rows} className="w-full select-text rounded-2xl bg-neutral-900 p-4 font-mono text-xs leading-relaxed text-emerald-200" />
  );
}

function ProgramEditor({ q, assessmentId, value, onChange }: { q: Q; assessmentId: number; value: string; onChange: (v: string) => void }) {
  const parsed = useMemo(() => { try { const j = JSON.parse(value || "{}"); return { language: j.language as string | undefined, code: (j.code as string) ?? "" }; } catch { return { language: undefined, code: "" }; } }, [value]);
  const langs = Object.entries(q.languages ?? {});
  const firstOk = langs.find(([, ok]) => ok)?.[0] ?? "python";
  const lang = parsed.language ?? firstOk;
  const code = parsed.code || (parsed.language || !value ? (q.starters?.[lang] ?? "") : "");
  const [out, setOut] = useState<any>(null);
  const run = useMutation({
    mutationFn: async () => (await api.post(`/assessments/${assessmentId}/run`, { question_id: q.id, language: lang, code })).data,
    onSuccess: setOut,
    onError: (e) => setOut({ error: errMsg(e), results: [], passed: 0, total: 0 }),
  });
  const set = (language: string, c: string) => onChange(JSON.stringify({ language, code: c }));
  return (
    <div className="mt-4 space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <label className="text-xs font-medium" htmlFor={`lang${q.id}`}>Language</label>
        <select id={`lang${q.id}`} value={lang} className="rounded-full border border-neutral-300 bg-white px-3 py-1.5 text-xs"
          onChange={(e) => { const l = e.target.value; const untouched = !parsed.code || parsed.code === (q.starters?.[lang] ?? ""); set(l, untouched ? (q.starters?.[l] ?? "") : parsed.code); setOut(null); }}>
          {langs.map(([k, ok]) => <option key={k} value={k} disabled={!ok}>{LANG_LABEL[k] ?? k}{ok ? "" : " (not installed on server)"}</option>)}
        </select>
        <Button size="sm" variant="outline" className="ml-auto" loading={run.isPending} onClick={() => run.mutate()}>▶ Run sample tests</Button>
      </div>
      <CodeBox value={code} onChange={(c) => set(lang, c)} label="Your program" rows={16} />
      <p className="text-[11px] text-neutral-500">Read from standard input, print to standard output. Hidden tests are used when you submit.</p>
      {!!q.samples?.length && (
        <div className="grid gap-2 sm:grid-cols-2">{q.samples.map((s, i) => (
          <div key={i} className="rounded-xl bg-neutral-50 p-3 text-xs"><p className="font-semibold">Sample {i + 1}</p>
            <p className="mt-1 text-neutral-500">Input</p><pre className="whitespace-pre-wrap font-mono">{s.input}</pre>
            <p className="mt-1 text-neutral-500">Expected output</p><pre className="whitespace-pre-wrap font-mono">{s.expected}</pre></div>))}</div>)}
      {out && (
        <div role="status" className="rounded-xl border border-neutral-200 p-3 text-xs">
          <p className={cn("font-semibold", out.passed === out.total && out.total > 0 ? "text-emerald-700" : "text-red-700")}>{out.passed}/{out.total} sample tests passed</p>
          {out.error && <pre className="mt-1 whitespace-pre-wrap font-mono text-red-700">{out.error}</pre>}
          {(out.results ?? []).map((r: any, i: number) => !r.ok && (
            <pre key={i} className="mt-1 whitespace-pre-wrap font-mono text-neutral-700">Test {i + 1}: got {JSON.stringify(r.actual ?? r.output ?? "")}{r.error ? ` · ${r.error}` : ""}</pre>))}
        </div>)}
    </div>
  );
}

function WebEditor({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  return (
    <div className="mt-4 grid gap-3 lg:grid-cols-2">
      <CodeBox value={value} onChange={onChange} label="HTML and CSS" rows={16} />
      <div>
        <p className="mb-1 text-xs font-medium">Live preview</p>
        <iframe title="Preview" sandbox="" srcDoc={value} className="h-[22rem] w-full rounded-2xl border border-neutral-200 bg-white" />
      </div>
    </div>
  );
}

function Runner({ assessment, session, onFinished }: { assessment: any; session: Session; onFinished: (r: any) => void }) {
  const [idx, setIdx] = useState(0);
  const [answers, setAnswers] = useState<Record<number, string>>(() => Object.fromEntries(session.questions.filter((q) => q.starter_code).map((q) => [q.id, q.starter_code!])));
  const [count, setCount] = useState(session.violations);
  const [done, setDone] = useState(false);
  const answersRef = useRef(answers);
  answersRef.current = answers;
  const payload = () => ({ answers: Object.entries(answersRef.current).map(([k, v]) => ({ question_id: Number(k), answer: v })) });

  const finish = useMutation({
    mutationFn: async (mode: "submit" | "terminate") => (await api.post(mode === "submit" ? `/assessments/${assessment.assessment_id}/submit` : `/assessments/attempts/${session.attempt_id}/terminate`, payload())).data,
    onSuccess: (r) => { setDone(true); proctor.stop(); onFinished(r); },
  });
  const onViolation = useCallback(async (kind: ViolationKind, detail?: string) => {
    try {
      const { data } = await api.post(`/assessments/attempts/${session.attempt_id}/violation`, { kind, detail });
      setCount(data.count);
      if (data.should_terminate) finish.mutate("terminate");
    } catch { /* keep going; server also stores timing */ }
  }, [session.attempt_id]); // eslint-disable-line react-hooks/exhaustive-deps
  const proctor = useProctor(!done, onViolation, { recordingUrl: `/assessments/attempts/${session.attempt_id}/recording` });
  const [started, setStarted] = useState(false);
  useEffect(() => { if (started) proctor.attach(); }, [started]); // eslint-disable-line react-hooks/exhaustive-deps
  const q = session.questions[idx];
  const answered = useMemo(() => Object.entries(answers).filter(([k, v]) => v && v !== session.questions.find((x) => x.id === Number(k))?.starter_code).length, [answers, session.questions]);
  const expire = useCallback(() => finish.mutate("submit"), []); // eslint-disable-line react-hooks/exhaustive-deps

  if (!started) {
    return (
      <Card className="mx-auto mt-10 max-w-xl p-7">
        <h1 className="text-xl font-semibold">Before you begin</h1>
        <ul className="my-4 list-disc space-y-1.5 pl-5 text-sm text-neutral-700">{assessment.rules.map((r: string) => <li key={r}>{r}</li>)}
          <li>The timer ({assessment.duration_minutes} min) keeps running on the server even if you reload.</li></ul>
        {proctor.error && <ErrorBox message={proctor.error} />}
        <video ref={proctor.videoRef} muted playsInline className="my-3 hidden" />
        <Button className="w-full" onClick={async () => { if (await proctor.start()) setStarted(true); }}>Enable camera & mic, then start</Button>
      </Card>);
  }
  return (
    <div className="select-none pt-4" onCopy={(e) => e.preventDefault()}>
      <div className="sticky top-2 z-30 mb-4 flex flex-wrap items-center justify-between gap-3 rounded-full bg-white/90 px-5 py-2.5 shadow-card backdrop-blur">
        <p className="text-sm font-semibold">{label(assessment.kind)} assessment · {assessment.job_title}</p>
        <div className="flex items-center gap-3"><span className="text-xs text-neutral-500">{answered}/{session.questions.length} answered</span><Timer deadline={session.deadline} onExpire={expire} />
          <Button size="sm" loading={finish.isPending} onClick={() => confirm("Submit your answers now?") && finish.mutate("submit")}>Submit</Button></div>
      </div>
      <div className="grid gap-4 lg:grid-cols-[1fr_200px]">
        <div className="space-y-4">
          <Card className="p-6">
            <div className="mb-3 flex items-center gap-2"><Badge tone="blue">Q{idx + 1} of {session.questions.length}</Badge><Badge>{label(q.category)}</Badge>{q.qtype !== "mcq" && <Badge tone="amber">{label(q.qtype)}</Badge>}<Badge>{q.difficulty}</Badge><span className="ml-auto text-xs text-neutral-500">{q.marks} mark{q.marks > 1 ? "s" : ""}</span></div>
            <p className="whitespace-pre-line text-[15px] font-medium leading-relaxed">{q.prompt}</p>
            {q.qtype === "mcq" ? (
              <fieldset className="mt-4 space-y-2"><legend className="sr-only">Options</legend>
                {q.options!.map((o, k) => (
                  <label key={k} className="flex cursor-pointer items-center gap-3 rounded-2xl border border-neutral-200 p-3.5 text-sm transition hover:bg-neutral-50 has-[:checked]:border-black has-[:checked]:bg-neutral-50">
                    <input type="radio" name={`q${q.id}`} checked={answers[q.id] === String(k)} onChange={() => setAnswers({ ...answers, [q.id]: String(k) })} />{o}</label>))}
              </fieldset>
            ) : q.qtype === "blank" ? (
              <div className="mt-4">
                <label className="text-xs font-medium" htmlFor={`b${q.id}`}>Your answer (fills the blank)</label>
                <input id={`b${q.id}`} data-allow-select-all autoComplete="off" spellCheck={false} value={answers[q.id] ?? ""} onChange={(e) => setAnswers({ ...answers, [q.id]: e.target.value })}
                  className="mt-1 w-full select-text rounded-2xl border border-neutral-300 bg-white px-4 py-3 text-sm" placeholder="Type the missing word or value" />
              </div>
            ) : q.qtype === "program" ? (
              <ProgramEditor key={q.id} q={q} assessmentId={assessment.assessment_id} value={answers[q.id] ?? ""} onChange={(v) => setAnswers({ ...answers, [q.id]: v })} />
            ) : q.qtype === "web" ? (
              <WebEditor key={q.id} value={answers[q.id] ?? ""} onChange={(v) => setAnswers({ ...answers, [q.id]: v })} />
            ) : (
              <div className="mt-4">
                {q.schema_hint && <p className="mb-2 text-xs text-neutral-500">{q.schema_hint}</p>}
                <CodeBox value={answers[q.id] ?? ""} onChange={(v) => setAnswers({ ...answers, [q.id]: v })} label="Your code" />
                <p className="mt-1 text-[11px] text-neutral-500">{q.qtype === "sql" ? "Write one SELECT statement." : `${q.language === "javascript" ? "JavaScript (Node)" : "Python 3"}. Your function is judged against hidden test cases.`}</p>
              </div>)}
          </Card>
          <div className="flex items-center justify-between">
            <Button variant="white" disabled={idx === 0} onClick={() => setIdx(idx - 1)}>Previous</Button>
            <div className="flex max-w-[60%] flex-wrap justify-center gap-1.5">{session.questions.map((x, i) => (
              <button key={x.id} aria-label={`Go to question ${i + 1}`} onClick={() => setIdx(i)} className={cn("h-7 w-7 rounded-full text-[11px] font-medium", i === idx ? "bg-black text-white" : answers[x.id] && answers[x.id] !== x.starter_code ? "bg-emerald-200" : "bg-white")}>{i + 1}</button>))}</div>
            <Button variant="white" disabled={idx === session.questions.length - 1} onClick={() => setIdx(idx + 1)}>Next</Button>
          </div>
        </div>
        <div className="lg:sticky lg:top-20 lg:self-start"><ProctorPanel videoRef={proctor.videoRef} count={count} max={session.max_violations} model={proctor.model} warning={proctor.warning} eyes={proctor.eyes} recording={proctor.recording} /></div>
      </div>
    </div>
  );
}

export default function Assessments() {
  const qc = useQueryClient();
  const list = useQuery({ queryKey: ["assessments"], queryFn: async () => (await api.get<any[]>("/assessments")).data });
  const [active, setActive] = useState<{ a: any; s: Session } | null>(null);
  const [result, setResult] = useState<any>(null);
  const [err, setErr] = useState("");
  const start = useMutation({
    mutationFn: async (a: any) => ({ a, s: (await api.post<Session>(`/assessments/${a.assessment_id}/start`)).data }),
    onSuccess: (d) => { setErr(""); setActive(d); }, onError: (e) => setErr(errMsg(e)),
  });
  if (result) return <Result r={result} onDone={() => { setResult(null); setActive(null); ["assessments", "my-applications", "dashboard"].forEach((k) => qc.invalidateQueries({ queryKey: [k] })); }} />;
  if (active) return <Runner assessment={active.a} session={active.s} onFinished={setResult} />;
  return (
    <div className="space-y-4 pt-6">
      <h1 className="px-2 text-4xl font-light tracking-tight">Assessments</h1>
      {err && <ErrorBox message={err} />}
      {list.isLoading ? <Skeleton className="h-40" /> : list.data?.length ? list.data.map((a) => (
        <Card key={a.assessment_id} className="flex flex-wrap items-center gap-4 p-5">
          <div className="min-w-0 flex-1"><p className="font-semibold">{label(a.kind)} assessment</p><p className="text-sm text-neutral-500">{a.job_title} · {a.company}</p>
            {a.due_at && !a.attempt?.submitted && <p className="mt-1 text-xs font-medium text-amber-700">Due {new Date(a.due_at).toLocaleString()}</p>}
            <p className="mt-1 text-xs text-neutral-500">{a.duration_minutes} minutes · questions written by the recruiter{a.attempt?.submitted ? "" : " · 50% is the pass mark"}</p></div>
          {a.attempt?.submitted ? <Badge tone={a.attempt.passed ? "green" : "red"}>{a.attempt.passed ? "Passed" : a.attempt.terminated ? "Ended" : "Not passed"} · {a.attempt.score}/{a.total_marks}</Badge>
            : a.ready ? <Button loading={start.isPending} onClick={() => start.mutate(a)}>{a.attempt ? "Resume test" : "Start test"}</Button>
            : <Badge tone="amber">Recruiter is preparing the questions</Badge>}
        </Card>))
        : <Empty title="No assessments unlocked yet" hint="Assessments unlock after a recruiter completes resume screening for your application." action={<Link to="/applications"><Button>Track applications</Button></Link>} />}
    </div>
  );
}
