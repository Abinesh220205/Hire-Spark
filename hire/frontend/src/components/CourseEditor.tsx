import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, Plus, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { MediaField } from "@/components/media";
import { Badge, Button, Card, ErrorBox, Input, Modal, Select, Skeleton } from "@/components/ui";
import { api, errMsg } from "@/lib/api";
import { fmtDate } from "@/components/ui";

interface Lesson { title: string; content: string; minutes: number; video_url: string | null }
interface Module { title: string; video_url: string | null; exercise: { title: string; instructions: string } | null; lessons: Lesson[] }
const emptyLesson = (): Lesson => ({ title: "", content: "", minutes: 5, video_url: null });
const emptyModule = (): Module => ({ title: "", video_url: null, exercise: null, lessons: [emptyLesson()] });
const move = <T,>(a: T[], i: number, d: number) => { const b = [...a]; const j = i + d; if (j < 0 || j >= b.length) return b; [b[i], b[j]] = [b[j], b[i]]; return b; };

/** Admin course editor: details, then for every module a video, lessons (each with its own video) and an exercise for students. */
export function CourseEditor({ id, onClose }: { id?: number; onClose: () => void }) {
  const qc = useQueryClient();
  const existing = useQuery({ queryKey: ["admin-course", id], enabled: !!id, queryFn: async () => (await api.get(`/admin/courses/${id}`)).data });
  const [d, setD] = useState<any>(id ? null : { title: "", category: "Engineering", level: "beginner", duration_hours: 2, price: 0, summary: "", description: "", instructor: "Hire Spark Academy", is_published: true, modules: [emptyModule()] });
  const [err, setErr] = useState("");
  useEffect(() => { if (existing.data && !d) setD({ ...existing.data, price: existing.data.price_paise / 100, modules: existing.data.modules.length ? existing.data.modules : [emptyModule()] }); }, [existing.data]); // eslint-disable-line react-hooks/exhaustive-deps
  const save = useMutation({
    mutationFn: () => {
      const body = { title: d.title, summary: d.summary || null, description: d.description || null, category: d.category, level: d.level, instructor: d.instructor || null, duration_hours: Number(d.duration_hours),
        price_paise: Math.round(Number(d.price) * 100), is_published: d.is_published, modules: d.modules.filter((m: Module) => m.title.trim()) };
      return id ? api.put(`/admin/courses/${id}`, body) : api.post("/admin/courses", body);
    },
    onSuccess: () => { ["admin-courses", "admin-course", "courses"].forEach((k) => qc.invalidateQueries({ queryKey: [k] })); onClose(); }, onError: (e) => setErr(errMsg(e)),
  });
  if (!d) return <Modal open onClose={onClose} title="Edit course" wide><Skeleton className="h-60" /></Modal>;
  const set = (k: string, v: any) => setD({ ...d, [k]: v });
  const setMod = (i: number, patch: Partial<Module>) => set("modules", d.modules.map((m: Module, j: number) => (j === i ? { ...m, ...patch } : m)));
  const setLes = (i: number, k: number, patch: Partial<Lesson>) => setMod(i, { lessons: d.modules[i].lessons.map((l: Lesson, j: number) => (j === k ? { ...l, ...patch } : l)) });
  return (
    <Modal open onClose={onClose} title={id ? "Edit course" : "New course"} wide>
      <form onSubmit={(e) => { e.preventDefault(); save.mutate(); }} className="space-y-4">
        <div className="grid gap-3 sm:grid-cols-2">
          <div className="sm:col-span-2"><Input label="Title" required minLength={3} value={d.title} onChange={(e) => set("title", e.target.value)} /></div>
          <Input label="Category" required value={d.category} onChange={(e) => set("category", e.target.value)} />
          <Select label="Level" value={d.level} onChange={(e) => set("level", e.target.value)}><option>beginner</option><option>intermediate</option><option>advanced</option></Select>
          <Input label="Price (₹, 0 = free)" type="number" min={0} step="0.01" value={d.price} onChange={(e) => set("price", e.target.value)} />
          <Input label="Duration (hours)" type="number" min={0} step="0.5" value={d.duration_hours} onChange={(e) => set("duration_hours", e.target.value)} />
          <Input label="Instructor" value={d.instructor ?? ""} onChange={(e) => set("instructor", e.target.value)} />
          <Input label="Summary" value={d.summary ?? ""} onChange={(e) => set("summary", e.target.value)} />
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={d.is_published} onChange={(e) => set("is_published", e.target.checked)} />Published</label>
        </div>
        <div className="space-y-3">
          <div className="flex items-center justify-between"><h3 className="text-sm font-semibold">Modules</h3><Button type="button" size="sm" variant="outline" onClick={() => set("modules", [...d.modules, emptyModule()])}><Plus className="h-3.5 w-3.5" />Add module</Button></div>
          {d.modules.map((m: Module, i: number) => (
            <Card key={i} className="space-y-3 border border-neutral-200 p-4 shadow-none">
              <div className="flex items-end gap-2"><div className="flex-1"><Input label={`Module ${i + 1} title`} value={m.title} onChange={(e) => setMod(i, { title: e.target.value })} /></div>
                <button type="button" aria-label="Move module up" onClick={() => set("modules", move(d.modules, i, -1))} className="rounded-full p-2 hover:bg-neutral-100"><ArrowUp className="h-4 w-4" /></button>
                <button type="button" aria-label="Move module down" onClick={() => set("modules", move(d.modules, i, 1))} className="rounded-full p-2 hover:bg-neutral-100"><ArrowDown className="h-4 w-4" /></button>
                <button type="button" aria-label="Delete module" onClick={() => confirm("Delete this module?") && set("modules", d.modules.filter((_: unknown, j: number) => j !== i))} className="rounded-full p-2 text-red-600 hover:bg-red-50"><Trash2 className="h-4 w-4" /></button></div>
              <MediaField admin kind="video" label="Module video (intro / overview)" value={m.video_url} onChange={(u) => setMod(i, { video_url: u })} />
              <div className="space-y-2 rounded-2xl bg-neutral-50 p-3"><p className="text-xs font-semibold">Student exercise <span className="font-normal text-neutral-500">(answers go to you for review)</span></p>
                <Input label="Exercise title" value={m.exercise?.title ?? ""} onChange={(e) => setMod(i, { exercise: { title: e.target.value, instructions: m.exercise?.instructions ?? "" } })} placeholder="e.g. Build a health-check endpoint" />
                <label className="block text-xs font-semibold">Instructions<textarea rows={3} value={m.exercise?.instructions ?? ""} onChange={(e) => setMod(i, { exercise: { title: m.exercise?.title ?? "Exercise", instructions: e.target.value } })} placeholder="What should the student do and submit? Leave empty for no exercise." className="mt-1.5 w-full rounded-xl bg-white p-3 text-sm font-normal" /></label></div>
              <div className="space-y-2">{m.lessons.map((l, k) => (
                <div key={k} className="space-y-2 rounded-2xl border border-neutral-200 p-3">
                  <div className="flex items-end gap-2"><div className="flex-1"><Input label={`Lesson ${k + 1}`} value={l.title} onChange={(e) => setLes(i, k, { title: e.target.value })} /></div><div className="w-20"><Input label="Min" type="number" min={1} value={l.minutes} onChange={(e) => setLes(i, k, { minutes: Number(e.target.value) })} /></div>
                    <button type="button" aria-label="Delete lesson" onClick={() => setMod(i, { lessons: m.lessons.filter((_, j) => j !== k) })} className="rounded-full p-2 text-red-600 hover:bg-red-50"><Trash2 className="h-4 w-4" /></button></div>
                  <label className="block text-xs font-semibold">Lesson notes<textarea rows={3} value={l.content} onChange={(e) => setLes(i, k, { content: e.target.value })} className="mt-1.5 w-full rounded-xl bg-neutral-100 p-3 text-sm font-normal" /></label>
                  <MediaField admin kind="video" label="Lesson video" value={l.video_url} onChange={(u) => setLes(i, k, { video_url: u })} /></div>))}
                <Button type="button" size="sm" variant="ghost" onClick={() => setMod(i, { lessons: [...m.lessons, emptyLesson()] })}><Plus className="h-3.5 w-3.5" />Add lesson</Button></div>
            </Card>))}
        </div>
        {err && <ErrorBox message={err} />}
        <Button type="submit" loading={save.isPending} className="w-full">Save course</Button>
      </form>
    </Modal>
  );
}

/** Admin: review exercise answers submitted by students. */
export function SubmissionsReview() {
  const qc = useQueryClient();
  const [status, setStatus] = useState("submitted");
  const list = useQuery({ queryKey: ["admin-submissions", status], queryFn: async () => (await api.get<any[]>("/admin/submissions", { params: { status: status || undefined } })).data });
  const [open, setOpen] = useState<any>(null); const [score, setScore] = useState(80); const [fb, setFb] = useState(""); const [err, setErr] = useState("");
  const review = useMutation({ mutationFn: () => api.put(`/admin/submissions/${open.id}`, { score, feedback: fb }), onSuccess: () => { setOpen(null); setFb(""); qc.invalidateQueries({ queryKey: ["admin-submissions"] }); }, onError: (e) => setErr(errMsg(e)) });
  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between"><p className="text-sm text-neutral-600">Exercises students submit from course modules.</p>
        <Select value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Filter submissions"><option value="submitted">Waiting for review</option><option value="reviewed">Reviewed</option><option value="">All</option></Select></div>
      {list.data?.map((x) => (
        <Card key={x.id} className="flex flex-wrap items-center gap-3 p-4"><div className="min-w-0 flex-1"><p className="font-medium">{x.student} <span className="font-normal text-neutral-500">· {x.course} › {x.module}</span></p><p className="line-clamp-2 text-xs text-neutral-600">{x.answer}</p><p className="text-xs text-neutral-400">{fmtDate(x.submitted_at)}</p></div>
          {x.status === "reviewed" ? <Badge tone="green">{x.score}/100</Badge> : <Badge tone="amber">New</Badge>}<Button size="sm" variant="outline" onClick={() => { setOpen(x); setScore(x.score ?? 80); setFb(x.feedback ?? ""); setErr(""); }}>{x.status === "reviewed" ? "Edit review" : "Review"}</Button></Card>))}
      {list.data && !list.data.length && <Card className="p-8 text-center text-sm text-neutral-500">Nothing here.</Card>}
      {open && <Modal open onClose={() => setOpen(null)} title={`${open.student} · ${open.module}`} wide>
        <div className="space-y-3"><div className="rounded-2xl bg-neutral-50 p-3 text-sm"><p className="text-xs font-semibold text-neutral-500">Exercise</p><p className="whitespace-pre-line">{open.exercise}</p></div>
          <div className="rounded-2xl bg-neutral-50 p-3 text-sm"><p className="text-xs font-semibold text-neutral-500">Student's answer</p><p className="whitespace-pre-wrap">{open.answer}</p>{open.file_url && <a href={open.file_url} target="_blank" rel="noreferrer" className="mt-1 block text-xs text-blue-600 underline">{open.file_url}</a>}</div>
          <Input label="Score (0-100)" type="number" min={0} max={100} value={score} onChange={(e) => setScore(Number(e.target.value))} />
          <label className="block text-xs font-semibold">Feedback to the student<textarea required minLength={2} rows={4} value={fb} onChange={(e) => setFb(e.target.value)} className="mt-1.5 w-full rounded-xl bg-neutral-100 p-3 text-sm font-normal" /></label>
          {err && <ErrorBox message={err} />}<Button loading={review.isPending} disabled={fb.trim().length < 2} onClick={() => review.mutate()} className="w-full">Send review</Button></div></Modal>}
    </div>
  );
}
