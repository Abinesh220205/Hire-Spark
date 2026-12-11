import { useMutation, useQuery } from "@tanstack/react-query";
import { Clock, Mic, MicOff, Volume2 } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ProctorPanel, useProctor, ViolationKind } from "@/components/Proctor";
import { Badge, Button, Card, ErrorBox, Meter } from "@/components/ui";
import { api, errMsg } from "@/lib/api";

export default function Interview() {
  const { applicationId } = useParams();
  const [iv, setIv] = useState<any>(null);
  const [text, setText] = useState("");
  const [mode, setMode] = useState<"text" | "voice">("text");
  const [listening, setListening] = useState(false);
  const [feedback, setFeedback] = useState<any>(null);
  const [count, setCount] = useState(0);
  const [begun, setBegun] = useState(false);
  const [err, setErr] = useState("");
  const rec = useRef<any>(null);
  const [left, setLeft] = useState(120);
  const textRef = useRef(""); textRef.current = text;
  const SR = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;

  const onViolation = useCallback(async (kind: ViolationKind, detail?: string) => {
    if (!iv?.id) return;
    try { const { data } = await api.post(`/interviews/${iv.id}/violation`, { kind, detail }); setCount(data.count); } catch { /* logged client side */ }
  }, [iv?.id]);
  const listeningRef = useRef(false);
  listeningRef.current = listening;
  const proctor = useProctor(begun && iv?.status === "in_progress", onViolation, {
    recordingUrl: iv?.id ? `/interviews/${iv.id}/recording` : null,
    allowSound: () => listeningRef.current || (typeof speechSynthesis !== "undefined" && speechSynthesis.speaking),
  });

  const start = useMutation({
    mutationFn: async () => (await api.post(`/interviews/start/${applicationId}`)).data,
    onSuccess: (d) => setIv(d), onError: (e) => setErr(errMsg(e)),
  });
  const answer = useMutation({
    mutationFn: async () => (await api.post(`/interviews/${iv.id}/answer`, { answer: textRef.current, mode })).data,
    onSuccess: (d) => { setFeedback({ feedback: d.feedback, scores: d.scores }); setIv(d); setText(""); }, onError: (e) => setErr(errMsg(e)),
  });
  const finish = useMutation({
    mutationFn: async () => (await api.post(`/interviews/${iv.id}/finish`)).data,
    onSuccess: (d) => { setIv(d); proctor.stop(); }, onError: (e) => setErr(errMsg(e)),
  });

  // 2 minutes per question: the server owns the clock (seconds_left), the browser just counts down and auto-submits at 0:00
  useEffect(() => { if (iv?.status === "in_progress" && iv.current_question) setLeft(iv.seconds_left ?? 120); }, [iv?.answered, iv?.id]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!begun || !iv?.current_question) return;
    const t = setInterval(() => setLeft((l) => Math.max(0, l - 1)), 1000);
    return () => clearInterval(t);
  }, [begun, iv?.current_question]);
  useEffect(() => { if (begun && iv?.current_question && left === 0 && !answer.isPending) { rec.current?.stop?.(); answer.mutate(); } }, [left]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (begun) proctor.attach(); }, [begun]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (iv?.current_question && "speechSynthesis" in window && begun) { speechSynthesis.cancel(); speechSynthesis.speak(new SpeechSynthesisUtterance(iv.current_question)); } }, [iv?.current_question, begun]);
  useEffect(() => () => { speechSynthesis?.cancel(); rec.current?.stop?.(); }, []);

  const toggleMic = () => {
    if (!SR) return setErr("Voice input isn't supported in this browser. Please type your answer.");
    if (listening) { rec.current?.stop(); return; }
    const r = new SR(); r.continuous = true; r.interimResults = false; r.lang = "en-IN";
    r.onresult = (e: any) => { let t = ""; for (let i = e.resultIndex; i < e.results.length; i++) t += e.results[i][0].transcript + " "; setText((p) => (p + " " + t).trim()); setMode("voice"); };
    r.onend = () => setListening(false);
    rec.current = r; r.start(); setListening(true);
  };

  if (!iv) return (
    <Card className="mx-auto mt-10 max-w-xl p-7"><h1 className="text-xl font-semibold">AI technical interview</h1>
      <p className="my-3 text-sm text-neutral-600">An AI interviewer asks questions based on the job description. Answer by typing or speaking. Your camera and microphone must stay on, and tab switching, copy/paste and objects such as phones or books are flagged. A recruiter reviews your report before any hiring decision.</p>
      {err && <ErrorBox message={err} />}
      <Button className="mt-3 w-full" loading={start.isPending} onClick={() => start.mutate()}>Continue</Button></Card>);

  if (iv.status === "completed") {
    const r = iv.report;
    return (
      <div className="mx-auto max-w-3xl space-y-4 pt-8"><Card className="p-6"><h1 className="text-2xl font-semibold">Interview complete</h1>
        <p className="mt-1 text-sm text-neutral-500">{r.summary}</p>
        <div className="mt-4 grid gap-3 sm:grid-cols-3"><Meter label="Technical accuracy" value={r.technical * 10} /><Meter label="Communication" value={r.communication * 10} /><Meter label="Problem solving" value={r.problem_solving * 10} /></div>
        <p className="mt-4 text-xs text-neutral-500">Overall indication: <b>{r.overall}%</b> ({r.recommendation}). Your report is now with the recruiter.</p>
        <Link to="/applications"><Button className="mt-4">Back to my applications</Button></Link></Card>
        {iv.transcript.map((t: any, i: number) => (
          <Card key={i} className="p-4 text-sm"><p className="font-medium">Q{i + 1}. {t.q}</p><p className="mt-2 text-neutral-600">{t.a}</p><p className="mt-2 rounded-xl bg-neutral-50 p-2.5 text-xs">💬 {t.feedback}</p></Card>))}
      </div>);
  }

  if (!begun) return (
    <Card className="mx-auto mt-10 max-w-xl p-7"><h1 className="text-xl font-semibold">Ready to begin?</h1>
      <p className="my-3 text-sm text-neutral-600">{iv.total_questions} questions · {iv.answered} answered so far. Each question has a strict <b>2-minute</b> limit; when the timer reaches 0:00 your answer is submitted automatically.</p>
      {proctor.error && <ErrorBox message={proctor.error} />}
      <video ref={proctor.videoRef} muted playsInline className="hidden" />
      <Button className="w-full" onClick={async () => { if (await proctor.start()) setBegun(true); }}>Enable camera & mic, then start</Button></Card>);

  return (
    <div className="grid gap-4 pt-6 lg:grid-cols-[1fr_200px]">
      <div className="space-y-4">
        <Card className="p-6">
          <div className="mb-2 flex items-center gap-2"><Badge tone="blue">Question {iv.answered + 1} of {iv.total_questions}</Badge>
            {iv.current_question && <span role="timer" aria-label="Time left for this question" className={`ml-auto flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold tabular-nums ${left <= 30 ? "bg-red-600 text-white" : "bg-neutral-900 text-white"}`}><Clock className="h-3.5 w-3.5" />{Math.floor(left / 60)}:{String(left % 60).padStart(2, "0")}</span>}
            <button aria-label="Read question aloud" onClick={() => { speechSynthesis.cancel(); speechSynthesis.speak(new SpeechSynthesisUtterance(iv.current_question)); }} className="rounded-full p-1.5 hover:bg-neutral-100"><Volume2 className="h-4 w-4" /></button></div>
          {iv.current_question ? <>
            <p className="text-lg font-medium leading-snug">{iv.current_question}</p>
            <textarea value={text} onChange={(e) => { setText(e.target.value); }} rows={8} aria-label="Your answer" placeholder="Type or dictate your answer…" className="mt-4 w-full rounded-2xl bg-neutral-100 p-4 text-sm" />
            {err && <div className="mt-2"><ErrorBox message={err} /></div>}
            <div className="mt-3 flex items-center justify-between">
              <Button variant={listening ? "danger" : "outline"} onClick={toggleMic}>{listening ? <><MicOff className="h-4 w-4" /> Stop dictation</> : <><Mic className="h-4 w-4" /> Answer by voice</>}</Button>
              <Button loading={answer.isPending} onClick={() => { setErr(""); rec.current?.stop?.(); answer.mutate(); }}>Submit answer</Button>
            </div></> : <><p className="text-sm text-neutral-600">All questions answered. Submit your interview for recruiter review.</p>
            <Button className="mt-4" loading={finish.isPending} onClick={() => finish.mutate()}>Finish interview</Button></>}
        </Card>
        {feedback && <Card className="p-4 text-sm"><p className="mb-2 font-semibold">Feedback on your last answer</p><p className="text-neutral-600">{feedback.feedback}</p>
          <p className="mt-2 text-xs text-neutral-500">Technical {feedback.scores.technical}/10 · Communication {feedback.scores.communication}/10 · Problem solving {feedback.scores.problem_solving}/10</p></Card>}
      </div>
      <div className="lg:sticky lg:top-4 lg:self-start"><ProctorPanel videoRef={proctor.videoRef} count={count} max={3} model={proctor.model} warning={proctor.warning} eyes={proctor.eyes} recording={proctor.recording} /></div>
    </div>
  );
}
