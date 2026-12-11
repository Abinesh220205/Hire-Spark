import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BookOpen, CheckCircle2, Circle, ClipboardCheck, Clock, GraduationCap, Lock, PlayCircle, Search, Video } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { usePurchase } from "@/pages/Billing";
import { Badge, Button, Card, Empty, ErrorBox, Meter, Skeleton, cn } from "@/components/ui";
import { VideoPlayer } from "@/components/media";
import { api, errMsg } from "@/lib/api";
import { rupees } from "@/lib/format";

export function Courses() {
  const [q, setQ] = useState(""); const [cat, setCat] = useState(""); const [mine, setMine] = useState(false);
  const list = useQuery({ queryKey: ["courses", q, cat], queryFn: async () => (await api.get("/courses", { params: { q: q || undefined, category: cat || undefined } })).data });
  const items = (list.data?.courses ?? []).filter((c: any) => !mine || c.enrolled);
  return (
    <div className="space-y-5 pt-6">
      <div className="flex flex-wrap items-end justify-between gap-3"><div><h1 className="text-2xl font-semibold">Courses</h1><p className="text-sm text-neutral-600">Practical, bite-sized learning to get you interview-ready.</p></div>
        <Link to="/career"><Button variant="outline"><GraduationCap className="h-4 w-4" />Career guidance</Button></Link></div>
      <div className="flex flex-wrap items-center gap-2"><div className="relative min-w-60 flex-1"><Search className="pointer-events-none absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-neutral-400" /><input value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search courses" placeholder="Search courses" className="w-full rounded-full bg-white py-2.5 pl-11 pr-4 text-sm shadow-card" /></div>
        {["", ...(list.data?.categories ?? [])].map((c: string) => <button key={c} onClick={() => setCat(c)} className={cn("rounded-full px-4 py-2 text-sm font-medium", cat === c ? "bg-black text-white" : "bg-white hover:bg-neutral-100")}>{c || "All"}</button>)}
        <label className="flex items-center gap-1.5 text-xs"><input type="checkbox" checked={mine} onChange={(e) => setMine(e.target.checked)} />My courses</label></div>
      {list.isLoading ? <Skeleton className="h-60" /> : list.isError ? <ErrorBox message={errMsg(list.error)} /> : !items.length ? <Empty title="No courses found" /> : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{items.map((c: any) => (
          <Link key={c.id} to={`/courses/${c.id}`} className="group overflow-hidden rounded-3xl bg-white shadow-card transition hover:-translate-y-0.5 hover:shadow-xl">
            <div className="flex h-28 items-end p-4" style={{ background: `linear-gradient(135deg, ${c.accent ?? "#2563eb"}, #0f172a)` }}><Badge tone="dark">{c.category}</Badge></div>
            <div className="p-5"><h2 className="font-semibold leading-snug group-hover:underline">{c.title}</h2><p className="mt-1 line-clamp-2 text-xs text-neutral-500">{c.summary}</p>
              <p className="mt-3 flex items-center gap-3 text-xs text-neutral-500"><span className="flex items-center gap-1"><Clock className="h-3 w-3" />{c.duration_hours}h</span><span className="flex items-center gap-1"><BookOpen className="h-3 w-3" />{c.lessons} lessons</span><span className="capitalize">{c.level}</span></p>
              <div className="mt-4 flex items-center justify-between">{c.enrolled ? <div className="w-full"><Meter label="Progress" value={c.progress} /></div> : <><span className="text-lg font-semibold">{rupees(c.price_paise)}</span><span className="rounded-full bg-black px-4 py-1.5 text-xs font-medium text-white">View</span></>}</div></div>
          </Link>))}</div>)}
    </div>
  );
}

function ExercisePanel({ courseId, m, enrolled }: { courseId: string; m: any; enrolled: boolean }) {
  const qc = useQueryClient();
  const sub = m.submission;
  const [answer, setAnswer] = useState(sub?.answer ?? ""); const [link, setLink] = useState(sub?.file_url ?? ""); const [err, setErr] = useState("");
  const send = useMutation({
    mutationFn: () => api.post(`/courses/${courseId}/modules/${m.index}/submit`, { answer, link: link || undefined }),
    onSuccess: () => { setErr(""); qc.invalidateQueries({ queryKey: ["courses", "detail", courseId] }); }, onError: (e) => setErr(errMsg(e)),
  });
  const passed = sub?.status === "reviewed" && (sub.score ?? 0) >= 50;
  return (
    <div>
      <p className="flex items-center gap-1.5 text-xs text-neutral-500"><ClipboardCheck className="h-3.5 w-3.5" />Exercise · {m.title}</p>
      <h2 className="mt-1 text-xl font-semibold">{m.exercise.title}</h2>
      <div className="mt-3 whitespace-pre-line rounded-2xl bg-neutral-50 p-4 text-sm leading-relaxed">{m.exercise.instructions}</div>
      {!enrolled ? <p className="mt-4 text-sm text-neutral-500">Enrol in the course to submit your work.</p> : (<>
        {sub?.status === "reviewed" && <div role="status" className={cn("mt-4 rounded-2xl p-4 text-sm", passed ? "bg-emerald-50 text-emerald-900" : "bg-amber-50 text-amber-900")}><p className="font-semibold">Reviewed by the admin · {sub.score}/100</p><p className="mt-1 whitespace-pre-line">{sub.feedback}</p></div>}
        {sub?.status === "submitted" && <p role="status" className="mt-4 rounded-2xl bg-blue-50 p-3 text-xs text-blue-900">Submitted - waiting for the admin to review it. You can still edit and resubmit.</p>}
        <label className="mt-4 block text-xs font-semibold">Your answer / code<textarea value={answer} onChange={(e) => setAnswer(e.target.value)} rows={8} disabled={passed} className="mt-1.5 w-full rounded-2xl bg-neutral-100 p-4 font-mono text-sm font-normal" placeholder="Write your solution or explanation here…" /></label>
        <label className="mt-3 block text-xs font-semibold">Link to your work (optional, https://)<input value={link} onChange={(e) => setLink(e.target.value)} disabled={passed} className="mt-1.5 w-full rounded-xl bg-neutral-100 px-3.5 py-2.5 text-sm font-normal" placeholder="https://github.com/you/project" /></label>
        {err && <div className="mt-2"><ErrorBox message={err} /></div>}
        {!passed && <Button className="mt-4" loading={send.isPending} disabled={answer.trim().length < 3} onClick={() => send.mutate()}>{sub ? "Resubmit to admin" : "Submit to admin"}</Button>}
      </>)}
    </div>
  );
}

export function CourseDetail() {
  const { id } = useParams();
  const qc = useQueryClient();
  const c = useQuery({ queryKey: ["courses", "detail", id], queryFn: async () => (await api.get(`/courses/${id}`)).data });
  const [sel, setSel] = useState<string | null>(null);
  const { buy, busy, err, modal } = usePurchase();
  const enrol = useMutation({ mutationFn: () => api.post(`/courses/${id}/enroll`), onSuccess: () => qc.invalidateQueries({ queryKey: ["courses"] }) });
  const prog = useMutation({ mutationFn: ({ key, done }: { key: string; done: boolean }) => api.post(`/courses/${id}/progress`, { lesson: key, done }), onSuccess: () => qc.invalidateQueries({ queryKey: ["courses"] }) });
  if (c.isLoading) return <Skeleton className="mt-6 h-96" />;
  if (c.isError || !c.data) return <ErrorBox message={errMsg(c.error, "Course not found")} />;
  const d = c.data;
  const all = d.modules.flatMap((m: any) => m.lessons);
  const key = sel ?? all[0]?.key;
  const current = all.find((l: any) => l.key === key);
  const exMod = key?.startsWith("ex:") ? d.modules[Number(key.slice(3))] : null;
  const vidMod = key?.startsWith("mv:") ? d.modules[Number(key.slice(3))] : null;
  const done = new Set<string>(d.completed);
  return (
    <div className="space-y-5 pt-6">
      <Card className="overflow-hidden p-0"><div className="p-6 text-white" style={{ background: `linear-gradient(135deg, ${d.accent ?? "#2563eb"}, #0f172a)` }}>
        <Badge tone="dark">{d.category}</Badge><h1 className="mt-2 text-2xl font-semibold">{d.title}</h1><p className="mt-1 max-w-2xl text-sm text-white/80">{d.description ?? d.summary}</p>
        <p className="mt-3 text-xs text-white/70">{d.instructor} · {d.duration_hours}h · {d.lessons} lessons · <span className="capitalize">{d.level}</span></p></div>
        {!d.enrolled && <div className="flex flex-wrap items-center justify-between gap-3 p-5"><span className="text-2xl font-semibold">{rupees(d.price_paise)}</span>
          {d.price_paise === 0 ? <Button loading={enrol.isPending} onClick={() => enrol.mutate()}>Enrol for free</Button> : <Button loading={busy} onClick={() => buy(`course:${d.id}`)}>Buy course</Button>}</div>}
        {d.enrolled && <div className="p-5"><Meter label="Your progress" value={d.progress} /></div>}</Card>
      {err && <ErrorBox message={err} />}
      <div className="grid gap-4 lg:grid-cols-[320px_1fr]">
        <Card className="p-3"><h2 className="px-3 py-2 text-sm font-semibold">Course content</h2>
          {d.modules.map((m: any, mi: number) => (<div key={mi} className="mb-2"><p className="px-3 py-1.5 text-xs font-semibold uppercase tracking-wide text-neutral-400">{m.title}</p>
            {m.video_url && <button onClick={() => setSel(`mv:${mi}`)} className={cn("flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-left text-sm hover:bg-neutral-50", key === `mv:${mi}` && "bg-neutral-100")}><Video className="h-4 w-4 shrink-0 text-blue-600" /><span className="flex-1">Module video</span></button>}
            {m.lessons.map((l: any) => (<button key={l.key} onClick={() => setSel(l.key)} className={cn("flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-left text-sm hover:bg-neutral-50", key === l.key && "bg-neutral-100")}>
              {l.locked ? <Lock className="h-4 w-4 shrink-0 text-neutral-400" /> : done.has(l.key) ? <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" /> : <Circle className="h-4 w-4 shrink-0 text-neutral-300" />}
              <span className="min-w-0 flex-1 truncate">{l.title}</span>{l.video_url && <Video className="h-3 w-3 text-blue-500" />}<span className="text-[10px] text-neutral-400">{l.minutes}m</span></button>))}
            {m.exercise && <button onClick={() => setSel(`ex:${mi}`)} className={cn("flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-left text-sm hover:bg-neutral-50", key === `ex:${mi}` && "bg-neutral-100")}>
              <ClipboardCheck className="h-4 w-4 shrink-0 text-amber-600" /><span className="flex-1">Exercise: {m.exercise.title}</span>{m.submission && <Badge tone={m.submission.status === "reviewed" ? "green" : "blue"}>{m.submission.status === "reviewed" ? `${m.submission.score}` : "sent"}</Badge>}</button>}</div>))}</Card>
        <Card className="min-h-60 p-6">{exMod?.exercise ? <ExercisePanel key={key} courseId={id!} m={exMod} enrolled={d.enrolled} />
          : vidMod ? <div><p className="flex items-center gap-1.5 text-xs text-neutral-500"><Video className="h-3.5 w-3.5" />Module video</p><h2 className="mb-3 mt-1 text-xl font-semibold">{vidMod.title}</h2><VideoPlayer src={vidMod.video_url} /></div>
          : current ? (current.locked ? <div className="flex h-full flex-col items-center justify-center gap-2 py-10 text-center"><Lock className="h-8 w-8 text-neutral-300" /><p className="font-semibold">This lesson is locked</p><p className="text-sm text-neutral-500">Enrol to unlock every lesson, video and exercise.</p></div> : <>
          <p className="flex items-center gap-1.5 text-xs text-neutral-500"><PlayCircle className="h-3.5 w-3.5" />Lesson · {current.minutes} min</p><h2 className="mt-1 text-xl font-semibold">{current.title}</h2>
          {current.video_url && <div className="mt-3"><VideoPlayer src={current.video_url} /></div>}
          <div className="mt-4 whitespace-pre-line text-sm leading-relaxed text-neutral-700">{current.content}</div>
          {d.enrolled && <Button className="mt-6" variant={done.has(current.key) ? "outline" : "black"} loading={prog.isPending} onClick={() => prog.mutate({ key: current.key, done: !done.has(current.key) })}>{done.has(current.key) ? "Mark as not done" : "Mark as done"}</Button>}</>) : <p className="text-sm text-neutral-500">Nothing here yet.</p>}</Card>
      </div>
      {modal}
    </div>
  );
}
