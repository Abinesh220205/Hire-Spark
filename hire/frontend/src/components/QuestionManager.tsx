import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Sparkles, Trash2 } from "lucide-react";
import { useState } from "react";
import { Badge, Button, ErrorBox, Input, Modal, Select, label } from "@/components/ui";
import { api, errMsg } from "@/lib/api";

interface Qn { id: number; kind: string; qtype: string; difficulty: string; prompt: string; marks: number; options?: string[]; correct_index?: number; language: string }
const blank = {
  kind: "technical", qtype: "program", difficulty: "medium", prompt: "", explanation: "", options: "", correct_index: 0,
  language: "python", function_name: "", test_cases: '[{"args": [2], "expected": 4}]', reference_solution: "",
  accepted: "", program_tests: '[{"input": "4\\n", "expected": "8"}, {"input": "7\\n", "expected": "14"}]',
  sql_schema: "CREATE TABLE t(a INTEGER); INSERT INTO t VALUES (1),(2);", expected_rows: "[[3]]",
};

/** Recruiter-written AI-interview questions: each is answered within 2 minutes. */
function InterviewQuestions({ job }: { job: { id: number } }) {
  const qc = useQueryClient();
  const key = ["iq", job.id];
  const list = useQuery({ queryKey: key, queryFn: async () => (await api.get<{ seconds_per_question: number; max: number; questions: { id: number; prompt: string }[] }>(`/recruiter/jobs/${job.id}/interview-questions`)).data });
  const [text, setText] = useState(""); const [err, setErr] = useState("");
  const refresh = () => qc.invalidateQueries({ queryKey: key });
  const add = useMutation({ mutationFn: () => api.post(`/recruiter/jobs/${job.id}/interview-questions`, { prompt: text }), onSuccess: () => { setText(""); setErr(""); refresh(); }, onError: (e) => setErr(errMsg(e)) });
  const del = useMutation({ mutationFn: (id: number) => api.delete(`/recruiter/interview-questions/${id}`), onSuccess: refresh });
  return (
    <div className="mt-4 space-y-3 border-t border-neutral-200 pt-4">
      <p className="text-xs text-neutral-600">Write each AI-interview question yourself. The candidate sees them in this order and gets <b>exactly 2 minutes per question</b>; nothing is generated automatically. {list.data && <>({list.data.questions.length}/{list.data.max} added)</>}</p>
      <ol className="space-y-2" aria-label="Interview questions">
        {list.data?.questions.map((q, i) => (<li key={q.id} className="flex items-start gap-2 rounded-xl bg-neutral-50 p-3 text-sm"><span className="font-semibold text-neutral-500">{i + 1}.</span><p className="flex-1">{q.prompt}</p><Badge tone="blue">2 min</Badge>
          <button aria-label="Delete question" onClick={() => confirm("Delete this question?") && del.mutate(q.id)} className="rounded-full p-1.5 text-red-600 hover:bg-red-50"><Trash2 className="h-4 w-4" /></button></li>))}
        {list.data && !list.data.questions.length && <li className="text-xs text-neutral-500">No questions yet. Candidates cannot start the AI interview until you add some.</li>}
      </ol>
      <form onSubmit={(e) => { e.preventDefault(); add.mutate(); }} className="space-y-2">
        <label className="block text-xs font-semibold">New interview question<textarea required minLength={10} rows={3} value={text} onChange={(e) => setText(e.target.value)} className="mt-1.5 w-full rounded-xl bg-neutral-100 p-3 text-sm font-normal" /></label>
        {err && <ErrorBox message={err} />}
        <Button type="submit" loading={add.isPending}>Add interview question</Button>
      </form>
    </div>
  );
}

/** Recruiter tool: write your own aptitude, technical and AI-interview questions for one job. Nothing is generated at random. */
export function QuestionManager({ job, onClose }: { job: { id: number; title: string }; onClose: () => void }) {
  const qc = useQueryClient();
  const key = ["job-questions", job.id];
  const list = useQuery({ queryKey: key, queryFn: async () => (await api.get<{ questions: Qn[]; summary: any }>(`/jobs/${job.id}/questions`)).data });
  const [f, setF] = useState<any>(blank);
  const [err, setErr] = useState(""); const [note, setNote] = useState("");
  const set = (k: string, v: any) => setF((p: any) => ({ ...p, [k]: v }));
  const refresh = () => qc.invalidateQueries({ queryKey: key });

  const build = () => {
    const base: any = { kind: f.kind, qtype: f.qtype, difficulty: f.difficulty, prompt: f.prompt, explanation: f.explanation || undefined };
    if (f.qtype === "mcq") return { ...base, options: f.options.split("\n").map((s: string) => s.trim()).filter(Boolean), correct_index: Number(f.correct_index) };
    if (f.qtype === "blank") return { ...base, accepted_answers: f.accepted.split("\n").map((x: string) => x.trim()).filter(Boolean) };
    if (f.qtype === "program") return { ...base, program_tests: JSON.parse(f.program_tests) };
    if (f.qtype === "sql") return { ...base, sql_schema: f.sql_schema, expected_rows: JSON.parse(f.expected_rows) };
    return { ...base, language: f.language, function_name: f.function_name, test_cases: JSON.parse(f.test_cases), reference_solution: f.reference_solution || undefined };
  };
  const add = useMutation({
    mutationFn: async () => { let body; try { body = build(); } catch { throw new Error("Test cases / expected rows must be valid JSON"); } return api.post(`/jobs/${job.id}/questions`, body); },
    onSuccess: () => { setF({ ...blank, kind: f.kind, qtype: f.qtype, difficulty: f.difficulty, language: f.language }); setErr(""); setNote("Question added."); refresh(); },
    onError: (e) => { setNote(""); setErr(e instanceof Error && !("response" in e) ? e.message : errMsg(e)); },
  });
  const del = useMutation({ mutationFn: (id: number) => api.delete(`/questions/${id}`), onSuccess: refresh });
  const draft = useMutation({
    mutationFn: async () => (await api.post(`/jobs/${job.id}/questions/draft`, { kind: f.kind, difficulty: f.difficulty, topic: job.title, count: 1 })).data.drafts[0],
    onSuccess: (d) => { if (d) { setF((p: any) => ({ ...p, qtype: "mcq", prompt: d.prompt, options: d.options.join("\n"), correct_index: d.correct_index, explanation: d.explanation ?? "" })); setNote("AI draft loaded. Check it carefully before adding."); setErr(""); } },
    onError: (e) => { setNote(""); setErr(errMsg(e)); },
  });
  const s = list.data?.summary;
  return (
    <Modal open onClose={onClose} title={`Assessment questions · ${job.title}`} wide>
      <p className="text-xs text-neutral-600">Candidates get <b>only the questions you write here</b> - nothing is picked at random or generated. A round stays closed until it has questions. Technical rounds have no multiple-choice or fill-in-the-blank. Marks: technical 5/10/15 by difficulty, aptitude 1; the pass mark is 50% of your paper.</p>
      <div className="mt-2 flex gap-1 rounded-full bg-neutral-100 p-1 text-xs font-medium" role="tablist">{[["aptitude", "Aptitude"], ["technical", "Technical"], ["ai_interview", "AI interview"]].map(([k, l]) => <button key={k} role="tab" aria-selected={f.kind === k} onClick={() => { set("kind", k); if (k === "aptitude" && !["mcq", "blank"].includes(f.qtype)) set("qtype", "mcq"); if (k === "technical" && ["mcq", "blank"].includes(f.qtype)) set("qtype", "program"); }} className={`flex-1 rounded-full px-3 py-1.5 ${f.kind === k ? "bg-white shadow" : "text-neutral-600"}`}>{l}</button>)}</div>
      {f.kind === "ai_interview" ? <InterviewQuestions job={job} /> : <>
      {s && <p className="mt-2 text-xs text-neutral-500">Aptitude: <b>{s.aptitude}</b> · Technical — easy <b>{s.technical_by_tier.easy}</b>, medium <b>{s.technical_by_tier.medium}</b>, hard <b>{s.technical_by_tier.hard}</b></p>}
      <ul className="mt-3 max-h-48 space-y-2 overflow-auto" aria-label="Your questions">
        {list.data?.questions.map((q) => (
          <li key={q.id} className="flex items-start gap-2 rounded-xl bg-neutral-50 p-3 text-xs">
            <div className="min-w-0 flex-1"><div className="mb-1 flex flex-wrap gap-1"><Badge>{q.kind}</Badge><Badge tone="amber">{q.qtype === "mcq" ? "MCQ" : q.qtype === "sql" ? "SQL" : label(q.qtype)}</Badge><Badge>{q.difficulty}</Badge>{q.qtype !== "mcq" && q.qtype !== "sql" && <Badge tone="blue">{q.language}</Badge>}</div><p className="line-clamp-2">{q.prompt}</p></div>
            <button aria-label="Delete question" onClick={() => confirm("Delete this question?") && del.mutate(q.id)} className="rounded-full p-2 text-red-600 hover:bg-red-50"><Trash2 className="h-4 w-4" /></button></li>))}
        {list.data && !list.data.questions.length && <li className="text-xs text-neutral-500">No questions yet. Candidates cannot start this round until you add some.</li>}
      </ul>
      <form onSubmit={(e) => { e.preventDefault(); add.mutate(); }} className="mt-4 grid gap-3 border-t border-neutral-200 pt-4 sm:grid-cols-3">
        <Select label="Round" value={f.kind} disabled><option value="technical">Technical</option><option value="aptitude">Aptitude</option></Select>
        <Select label="Type" value={f.qtype} onChange={(e) => set("qtype", e.target.value)}>{f.kind === "aptitude" && <><option value="mcq">Multiple choice</option><option value="blank">Fill in the blank</option></>}{f.kind === "technical" && <><option value="program">Program (Python/Java/JS/C/C++)</option><option value="coding">Coding (function)</option><option value="debug">Debugging</option><option value="sql">SQL</option></>}</Select>
        <Select label="Difficulty" value={f.difficulty} onChange={(e) => set("difficulty", e.target.value)}><option>easy</option><option>medium</option><option>hard</option></Select>
        <label className="block text-xs font-semibold sm:col-span-3">Question<textarea required minLength={10} rows={3} value={f.prompt} onChange={(e) => set("prompt", e.target.value)} className="mt-1.5 w-full rounded-xl bg-neutral-100 p-3 text-sm font-normal" /></label>
        {f.qtype === "mcq" && <>
          <label className="block text-xs font-semibold sm:col-span-2">Options (one per line, 2–6)<textarea required rows={4} value={f.options} onChange={(e) => set("options", e.target.value)} className="mt-1.5 w-full rounded-xl bg-neutral-100 p-3 text-sm font-normal" /></label>
          <Input label="Correct option number" type="number" min={1} max={6} value={Number(f.correct_index) + 1} onChange={(e) => set("correct_index", Math.max(0, Number(e.target.value) - 1))} /></>}
        {f.qtype === "blank" && <>
          <p className="text-xs text-neutral-500 sm:col-span-3">Write the blank as <code>____</code> in the question, e.g. "The capital of France is ____". Numbers match by value.</p>
          <label className="block text-xs font-semibold sm:col-span-3">Accepted answers (one per line)<textarea required rows={3} value={f.accepted} onChange={(e) => set("accepted", e.target.value)} className="mt-1.5 w-full rounded-xl bg-neutral-100 p-3 text-sm font-normal" /></label></>}
        {f.qtype === "program" && <>
          <p className="text-xs text-neutral-500 sm:col-span-3">Candidates pick any language and read standard input / print standard output. Describe the exact input and output format in the question.</p>
          <label className="block text-xs font-semibold sm:col-span-3">Tests (JSON list of input + expected output; 2–10, the first two are shown as samples)<textarea rows={4} value={f.program_tests} onChange={(e) => set("program_tests", e.target.value)} className="mt-1.5 w-full rounded-xl bg-neutral-100 p-3 font-mono text-xs font-normal" /></label></>}
        {(f.qtype === "coding" || f.qtype === "debug") && <>
          <Select label="Language" value={f.language} onChange={(e) => set("language", e.target.value)}><option value="python">Python 3</option><option value="javascript">JavaScript (Node)</option></Select>
          <Input label="Function name" required value={f.function_name} onChange={(e) => set("function_name", e.target.value)} />
          <label className="block text-xs font-semibold sm:col-span-3">Test cases (JSON: args + expected)<textarea rows={3} value={f.test_cases} onChange={(e) => set("test_cases", e.target.value)} className="mt-1.5 w-full rounded-xl bg-neutral-100 p-3 font-mono text-xs font-normal" /></label>
          <label className="block text-xs font-semibold sm:col-span-3">Reference solution (recommended — verified against your tests before saving)<textarea rows={3} value={f.reference_solution} onChange={(e) => set("reference_solution", e.target.value)} className="mt-1.5 w-full rounded-xl bg-neutral-100 p-3 font-mono text-xs font-normal" /></label></>}
        {f.qtype === "sql" && <>
          <label className="block text-xs font-semibold sm:col-span-3">Schema (CREATE TABLE / INSERT only)<textarea rows={3} value={f.sql_schema} onChange={(e) => set("sql_schema", e.target.value)} className="mt-1.5 w-full rounded-xl bg-neutral-100 p-3 font-mono text-xs font-normal" /></label>
          <label className="block text-xs font-semibold sm:col-span-3">Expected rows (JSON)<textarea rows={2} value={f.expected_rows} onChange={(e) => set("expected_rows", e.target.value)} className="mt-1.5 w-full rounded-xl bg-neutral-100 p-3 font-mono text-xs font-normal" /></label></>}
        <label className="block text-xs font-semibold sm:col-span-3">Explanation shown after the test (optional)<input value={f.explanation} onChange={(e) => set("explanation", e.target.value)} className="mt-1.5 w-full rounded-xl bg-neutral-100 px-3 py-2 text-sm font-normal" /></label>
        {err && <div className="sm:col-span-3"><ErrorBox message={err} /></div>}
        {note && <p role="status" className="text-xs text-emerald-700 sm:col-span-3">{note}</p>}
        <div className="flex flex-wrap gap-2 sm:col-span-3">
          <Button type="submit" loading={add.isPending}>Add question</Button>
          {f.kind === "aptitude" && <Button type="button" variant="outline" loading={draft.isPending} onClick={() => draft.mutate()}><Sparkles className="h-4 w-4" /> Draft with AI</Button>}</div>
      </form></>}
    </Modal>
  );
}
