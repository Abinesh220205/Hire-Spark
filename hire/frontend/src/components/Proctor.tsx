import { Camera, Mic, ShieldAlert } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { lookingAway, poseFromLandmarks, speechShare } from "@/lib/gaze";
import { cn } from "./ui";

export type ViolationKind = "tab_switch" | "no_face" | "multiple_faces" | "phone_detected" | "book_detected" | "copy_paste" | "camera_off" | "mic_off" | "fullscreen_exit" | "right_click" | "devtools" | "gaze_away" | "voice_detected" | "noise_detected";

const LABELS: Record<ViolationKind, string> = {
  tab_switch: "You left the test tab", no_face: "No face detected in the camera", multiple_faces: "More than one person detected",
  phone_detected: "A phone was detected", book_detected: "A book or notes were detected", copy_paste: "Copy / paste is not allowed",
  camera_off: "Camera was turned off", mic_off: "Microphone was turned off", fullscreen_exit: "You exited full screen", right_click: "Right-click is disabled", devtools: "Developer tools detected",
  gaze_away: "Please keep your eyes on the screen", voice_detected: "Voice detected: talking is not allowed", noise_detected: "Background sound detected",
};
/** Soft warnings are shown instantly; every 3rd one of a kind is logged as a violation (so a cough does not end your test). */
const SOFT: ViolationKind[] = ["gaze_away", "voice_detected", "noise_detected"];
const SOFT_PER_VIOLATION = 3;

export interface ProctorOptions {
  /** POST endpoint receiving recording chunks (`?seq=n`); omit to disable recording. */
  recordingUrl?: string | null;
  /** Return true while the candidate is allowed to make sound (e.g. dictating an interview answer). */
  allowSound?: () => boolean;
}

function beep() {
  try {
    const ctx = new AudioContext(), o = ctx.createOscillator(), g = ctx.createGain();
    o.frequency.value = 880; g.gain.value = 0.05; o.connect(g); g.connect(ctx.destination); o.start();
    setTimeout(() => { o.stop(); ctx.close(); }, 250);
  } catch { /* audio not available */ }
}

declare global { interface Window { FaceMesh?: any } }
function loadFaceMesh(): Promise<any> {
  if (window.FaceMesh) return Promise.resolve(window.FaceMesh);
  return new Promise((res, rej) => {
    const s = document.createElement("script");
    s.src = `${import.meta.env.BASE_URL}mediapipe/face_mesh/face_mesh.js`;
    s.onload = () => (window.FaceMesh ? res(window.FaceMesh) : rej(new Error("FaceMesh missing")));
    s.onerror = () => rej(new Error("face_mesh.js failed to load"));
    document.head.appendChild(s);
  });
}

/** Camera + mic + tab-switch + clipboard + object detection monitor. A deterrent and an audit log:
 *  browser-side proctoring can be bypassed, so recruiters review the violation log. */
export function useProctor(active: boolean, onViolation: (kind: ViolationKind, detail?: string) => void, opts: ProctorOptions = {}) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState("");
  const [model, setModel] = useState<"loading" | "ready" | "unavailable">("loading");
  const [warning, setWarning] = useState("");
  const last = useRef<Record<string, number>>({});
  const cb = useRef(onViolation);
  cb.current = onViolation;
  const optsRef = useRef(opts);
  optsRef.current = opts;
  const soft = useRef<Record<string, number>>({});
  const [softTotal, setSoftTotal] = useState(0);
  const [eyes, setEyes] = useState<"loading" | "on" | "unavailable">("loading");
  const [recording, setRecording] = useState(false);
  const recorder = useRef<MediaRecorder | null>(null);
  const seq = useRef(0);
  const pending = useRef<{ n: number; blob: Blob }[]>([]);
  const uploading = useRef(false);

  const fire = useCallback((kind: ViolationKind, detail?: string, cooldownMs = 8000) => {
    const now = Date.now();
    if (now - (last.current[kind] ?? 0) < cooldownMs) return;
    last.current[kind] = now;
    if (SOFT.includes(kind)) {
      const n = (soft.current[kind] = (soft.current[kind] ?? 0) + 1);
      setSoftTotal((t) => t + 1);
      setWarning(`⚠ ${LABELS[kind]} (warning ${((n - 1) % SOFT_PER_VIOLATION) + 1}/${SOFT_PER_VIOLATION})`);
      if (kind !== "gaze_away") beep();
      if (n % SOFT_PER_VIOLATION === 0) cb.current(kind, `${SOFT_PER_VIOLATION} warnings: ${detail ?? ""}`.trim());
      return;
    }
    setWarning(`⚠ ${LABELS[kind]}. This has been recorded.`);
    cb.current(kind, detail);
  }, []);

  // ---- recording: 10 s chunks uploaded as they are produced (so a closed tab still leaves evidence for the recruiter)
  const flush = useCallback(async () => {
    const url = optsRef.current.recordingUrl;
    if (uploading.current || !url) return;
    uploading.current = true;
    try {
      while (pending.current.length) {
        const item = pending.current[0];
        try { await api.post(url, item.blob, { params: { seq: item.n }, headers: { "Content-Type": "video/webm" } }); pending.current.shift(); }
        catch (e: any) { if (e?.response?.status && e.response.status < 500 && e.response.status !== 429) pending.current.shift(); else break; }
      }
    } finally { uploading.current = false; }
  }, []);
  const startRecording = useCallback((stream: MediaStream) => {
    if (!optsRef.current.recordingUrl || recorder.current || typeof MediaRecorder === "undefined") return;
    const mime = ["video/webm;codecs=vp8,opus", "video/webm"].find((m) => MediaRecorder.isTypeSupported(m));
    if (!mime) return;
    try {
      const r = new MediaRecorder(stream, { mimeType: mime, videoBitsPerSecond: 250_000, audioBitsPerSecond: 32_000 });
      r.ondataavailable = (e) => { if (e.data.size) { pending.current.push({ n: seq.current++, blob: e.data }); void flush(); } };
      r.start(10_000);
      recorder.current = r; setRecording(true);
    } catch { /* recording unsupported: other checks still run */ }
  }, [flush]);

  const start = useCallback(async () => {
    setError("");
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: { width: 640, height: 480 }, audio: true });
      streamRef.current = stream;
      if (videoRef.current) { videoRef.current.srcObject = stream; await videoRef.current.play().catch(() => {}); }
      stream.getVideoTracks()[0]?.addEventListener("ended", () => fire("camera_off", undefined, 0));
      stream.getAudioTracks()[0]?.addEventListener("ended", () => fire("mic_off", undefined, 0));
      setReady(true);
      startRecording(stream);
      try { await document.documentElement.requestFullscreen?.(); } catch { /* optional */ }
      return true;
    } catch {
      setError("Camera and microphone access is required for this test. Allow access in your browser and try again.");
      return false;
    }
  }, [fire, startRecording]);

  const stop = useCallback(() => {
    if (recorder.current && recorder.current.state !== "inactive") { try { recorder.current.stop(); } catch { /* already stopped */ } }
    recorder.current = null; setRecording(false);
    setTimeout(() => void flush(), 400);
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null; setReady(false);
    if (document.fullscreenElement) document.exitFullscreen?.().catch(() => {});
  }, []);
  useEffect(() => stop, [stop]);
  useEffect(() => { if (recording) void flush(); }, [recording, flush]);

  // tab switch, clipboard, context menu, fullscreen, devtools-ish resize
  useEffect(() => {
    if (!active) return;
    const vis = () => document.hidden && fire("tab_switch", "visibilitychange", 3000);
    const blur = () => fire("tab_switch", "window blur", 3000);
    const clip = (e: Event) => { e.preventDefault(); fire("copy_paste", e.type, 3000); };
    const ctx = (e: Event) => { e.preventDefault(); fire("right_click", undefined, 3000); };
    const fs = () => { if (!document.fullscreenElement) fire("fullscreen_exit", undefined, 3000); };
    const keys = (e: KeyboardEvent) => {
      const k = e.key.toLowerCase();
      if ((e.ctrlKey || e.metaKey) && ["c", "v", "x", "a", "p", "s", "u"].includes(k) && !(e.target as HTMLElement)?.dataset?.allowSelectAll) { e.preventDefault(); if (k === "c" || k === "v" || k === "x") fire("copy_paste", `Ctrl+${k}`, 3000); }
      if (e.key === "F12" || ((e.ctrlKey || e.metaKey) && e.shiftKey && ["i", "j", "c"].includes(k))) { e.preventDefault(); fire("devtools", "shortcut", 3000); }
    };
    document.addEventListener("visibilitychange", vis); window.addEventListener("blur", blur);
    ["copy", "cut", "paste"].forEach((t) => document.addEventListener(t, clip));
    document.addEventListener("contextmenu", ctx); document.addEventListener("fullscreenchange", fs); document.addEventListener("keydown", keys);
    return () => {
      document.removeEventListener("visibilitychange", vis); window.removeEventListener("blur", blur);
      ["copy", "cut", "paste"].forEach((t) => document.removeEventListener(t, clip));
      document.removeEventListener("contextmenu", ctx); document.removeEventListener("fullscreenchange", fs); document.removeEventListener("keydown", keys);
    };
  }, [active, fire]);

  // object detection (COCO-SSD): person count, cell phone, book
  useEffect(() => {
    if (!active || !ready) return;
    let stopped = false;
    let timer: ReturnType<typeof setInterval>;
    (async () => {
      try {
        const [tf, coco] = await Promise.all([import("@tensorflow/tfjs"), import("@tensorflow-models/coco-ssd")]);
        await tf.ready();
        const net = await coco.load({ base: "lite_mobilenet_v2" });
        if (stopped) return;
        setModel("ready");
        timer = setInterval(async () => {
          const v = videoRef.current;
          if (!v || v.readyState < 2) return;
          const found = await net.detect(v, 10, 0.5);
          const persons = found.filter((f) => f.class === "person").length;
          if (persons > 1) fire("multiple_faces", `${persons} people in frame`, 10000);
          if (found.some((f) => f.class === "cell phone")) fire("phone_detected", undefined, 10000);
          if (found.some((f) => f.class === "book")) fire("book_detected", undefined, 10000);
        }, 2500);
      } catch {
        setModel("unavailable"); // model download blocked: camera/mic/tab rules still apply
      }
    })();
    return () => { stopped = true; clearInterval(timer); };
  }, [active, ready, fire]);

  // microphone must stay on, and any voice / sound raises a warning
  useEffect(() => {
    if (!active || !ready || !streamRef.current) return;
    const track = streamRef.current.getAudioTracks()[0];
    if (!track) { fire("mic_off", "no microphone", 0); return; }
    const mic = setInterval(() => { if (!track.enabled || track.muted || track.readyState !== "live") fire("mic_off", "microphone muted", 15000); }, 2000);
    let ctx: AudioContext | null = null, raf: ReturnType<typeof setInterval>;
    try {
      ctx = new AudioContext();
      const an = ctx.createAnalyser(); an.fftSize = 1024; an.smoothingTimeConstant = 0.3;
      ctx.createMediaStreamSource(new MediaStream([track])).connect(an);
      const td = new Float32Array(an.fftSize), fd = new Uint8Array(an.frequencyBinCount);
      const calib: number[] = []; let floor = 0.01, loud = 0;
      raf = setInterval(() => {
        an.getFloatTimeDomainData(td);
        let sum = 0; for (const v of td) sum += v * v;
        const rms = Math.sqrt(sum / td.length);
        if (calib.length < 20) { calib.push(rms); if (calib.length === 20) floor = [...calib].sort((a, b) => a - b)[10]; return; } // 2 s ambient calibration
        const threshold = Math.max(0.03, floor * 3.5);
        if (rms > threshold && !optsRef.current.allowSound?.()) {
          loud++;
          if (loud >= 4) { // ~0.4 s sustained
            an.getByteFrequencyData(fd);
            fire(speechShare(fd, ctx!.sampleRate) > 0.6 ? "voice_detected" : "noise_detected", `level ${rms.toFixed(3)}`, 6000);
            loud = 0;
          }
        } else loud = Math.max(0, loud - 1);
      }, 100);
    } catch { /* Web Audio unavailable: mic on/off checks still run */ }
    return () => { clearInterval(mic); clearInterval(raf); ctx?.close().catch(() => {}); };
  }, [active, ready, fire]);

  // eye tracking + face count (MediaPipe Face Mesh, iris landmarks), runs fully in the browser
  useEffect(() => {
    if (!active || !ready) return;
    let stopped = false, timer: ReturnType<typeof setTimeout>, fm: any;
    let away = 0, noFace = 0;
    (async () => {
      try {
        const FaceMesh = await loadFaceMesh();
        fm = new FaceMesh({ locateFile: (f: string) => `${import.meta.env.BASE_URL}mediapipe/face_mesh/${f}` });
        fm.setOptions({ maxNumFaces: 3, refineLandmarks: true, minDetectionConfidence: 0.5, minTrackingConfidence: 0.5 });
        fm.onResults((res: any) => {
          const faces: any[] = res.multiFaceLandmarks ?? [];
          if (faces.length === 0) { noFace++; if (noFace >= 5) fire("no_face", undefined, 10000); return; }
          noFace = 0;
          if (faces.length > 1) fire("multiple_faces", `${faces.length} faces`, 10000);
          const pose = poseFromLandmarks(faces[0]);
          if (pose && lookingAway(pose)) { away++; if (away >= 5) { fire("gaze_away", `iris ${pose.irisX.toFixed(2)} yaw ${pose.yaw.toFixed(2)} pitch ${pose.pitch.toFixed(2)}`, 6000); away = 0; } }
          else away = Math.max(0, away - 1);
        });
        await fm.initialize();
        if (stopped) return;
        setEyes("on");
        const loop = async () => {
          const v = videoRef.current;
          if (!stopped && v && v.readyState >= 2) { try { await fm.send({ image: v }); } catch { /* frame skipped */ } }
          if (!stopped) timer = setTimeout(loop, 450);
        };
        loop();
      } catch { if (!stopped) setEyes("unavailable"); }
    })();
    return () => { stopped = true; clearTimeout(timer); try { fm?.close(); } catch { /* closed */ } };
  }, [active, ready, fire]);

  // re-attach the stream whenever the <video> element is (re)mounted (setup screen -> test screen)
  const attach = useCallback(() => { if (videoRef.current && streamRef.current && videoRef.current.srcObject !== streamRef.current) { videoRef.current.srcObject = streamRef.current; videoRef.current.play().catch(() => {}); } }, []);
  return { videoRef, ready, error, start, stop, attach, model, eyes, recording, softTotal, warning, clearWarning: () => setWarning("") };
}

export function ProctorPanel({ videoRef, count, max, model, warning, eyes, recording }: { videoRef: React.RefObject<HTMLVideoElement>; count: number; max: number; model: string; warning: string; eyes?: string; recording?: boolean }) {
  return (
    <div className="w-48 overflow-hidden rounded-2xl bg-neutral-900 text-white shadow-xl">
      <video ref={videoRef} muted playsInline className="aspect-[4/3] w-full -scale-x-100 object-cover" aria-label="Your camera preview" />
      <div className="space-y-1 p-2.5 text-[10px]">
        <div className="flex items-center gap-2"><Camera className="h-3 w-3 text-emerald-400" /><Mic className="h-3 w-3 text-emerald-400" /><span className="text-white/70">Live monitoring {model === "ready" ? "· AI on" : model === "loading" ? "· loading AI…" : "· basic"}</span></div>
        <div className="flex items-center gap-2 text-white/70"><span className={cn("h-2 w-2 rounded-full", recording ? "animate-pulse bg-red-500" : "bg-neutral-500")} />{recording ? "Recording" : "Not recording"}<span>· Eyes {eyes === "on" ? "tracked" : eyes === "loading" ? "loading…" : "n/a"}</span></div>
        <div className={cn("flex items-center gap-1.5 font-medium", count ? "text-amber-300" : "text-white/70")}><ShieldAlert className="h-3 w-3" /> Violations {count}/{max}</div>
        {warning && <p role="alert" className="rounded-lg bg-amber-500/20 p-1.5 text-amber-200">{warning}</p>}
      </div>
    </div>
  );
}
