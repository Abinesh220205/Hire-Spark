import { BadgeCheck, Eye, EyeOff, ScanFace, Sparkles, Video } from "lucide-react";
import { FormEvent, ReactNode, useState } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { GoogleButton } from "@/components/GoogleButton";
import { Logo } from "@/components/Layout";
import { Button, Input, Select } from "@/components/ui";
import { Me, errMsg } from "@/lib/api";
import { useAuth } from "@/lib/auth";

const home = (me: Me) => (me.role === "recruiter" ? "/recruiter" : me.role === "admin" ? "/admin" : "/jobs");
const safe = (n: string | null) => (n && n.startsWith("/") && !n.startsWith("//") ? n : null);

const POINTS = [
  [BadgeCheck, "Transparent ATS scoring", "See exactly which skills matched and which are missing."],
  [ScanFace, "Fair, proctored assessments", "Camera, mic and focus checks with a clear audit trail."],
  [Video, "AI interviews, human decisions", "Every AI report is reviewed by a recruiter before any outcome."],
] as const;

function Frame({ title, subtitle, children }: { title: string; subtitle: string; children: ReactNode }) {
  return (
    <div className="mx-auto grid min-h-screen max-w-6xl items-center gap-10 px-5 py-10 lg:grid-cols-[1.1fr_1fr] lg:gap-16">
      <section className="hidden lg:block">
        <Logo variant="plain" />
        <h1 className="mt-10 text-5xl font-light leading-[1.1] tracking-tight text-neutral-900">Where careers<br />and connections <span className="font-semibold">spark.</span></h1>
        <p className="mt-5 max-w-md text-[15px] leading-relaxed text-neutral-700">Find roles that fit, prove your skills in fair assessments, and get hired by recruiters who can see how you did.</p>
        <ul className="mt-9 space-y-5">
          {POINTS.map(([Icon, head, body]) => (
            <li key={head} className="flex items-start gap-4">
              <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-white shadow-card"><Icon className="h-5 w-5 text-neutral-900" aria-hidden /></span>
              <span><b className="block text-sm text-neutral-900">{head}</b><span className="text-sm text-neutral-600">{body}</span></span>
            </li>))}
        </ul>
      </section>
      <section className="mx-auto w-full max-w-md">
        <div className="mb-6 lg:hidden"><Logo variant="plain" /></div>
        <div className="rounded-[28px] bg-white p-7 shadow-card sm:p-9">
          <h2 className="flex items-center gap-2 text-2xl font-semibold tracking-tight">{title}<Sparkles className="h-5 w-5 text-orange-500" aria-hidden /></h2>
          <p className="mb-6 mt-1 text-sm text-neutral-600">{subtitle}</p>
          {children}
        </div>
      </section>
    </div>
  );
}

function Divider() {
  return <div className="my-5 flex items-center gap-3 text-xs text-neutral-500" role="separator"><span className="h-px flex-1 bg-neutral-200" />or continue with email<span className="h-px flex-1 bg-neutral-200" /></div>;
}

function PasswordField({ label, value, onChange, autoComplete, minLength }: { label: string; value: string; onChange: (v: string) => void; autoComplete: string; minLength?: number }) {
  const [show, setShow] = useState(false);
  return (
    <div className="relative">
      <Input label={label} type={show ? "text" : "password"} autoComplete={autoComplete} required minLength={minLength} maxLength={72} value={value} onChange={(e) => onChange(e.target.value)} />
      <button type="button" onClick={() => setShow(!show)} aria-label={show ? "Hide password" : "Show password"} className="absolute bottom-2 right-2 rounded-full p-2 text-neutral-500 hover:bg-neutral-200">
        {show ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
      </button>
    </div>
  );
}

export function Login() {
  const { me, login, loginWithGoogle } = useAuth();
  const nav = useNavigate();
  const next = safe(useSearchParams()[0].get("next"));
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  if (me) return <Navigate to={next ?? home(me)} replace />;
  const done = (p: Me) => nav(next ?? home(p), { replace: true });
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setErr(""); setBusy(true);
    try { done(await login(email, password)); } catch (x) { setErr(errMsg(x, "Could not sign in")); } finally { setBusy(false); }
  };
  return (
    <Frame title="Welcome back" subtitle="Sign in to continue to Hire Spark.">
      <GoogleButton onError={setErr} onCredential={async (c) => { setErr(""); try { done(await loginWithGoogle(c)); } catch (x) { setErr(errMsg(x, "Google sign-in failed")); } }} />
      <Divider />
      <form onSubmit={submit} className="space-y-4">
        <Input label="Email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        <PasswordField label="Password" autoComplete="current-password" value={password} onChange={setPassword} />
        {err && <p role="alert" className="rounded-xl bg-red-50 px-3 py-2 text-sm text-red-700">{err}</p>}
        <Button type="submit" loading={busy} className="w-full">Sign in</Button>
      </form>
      <p className="mt-6 text-center text-sm text-neutral-600">New to Hire Spark? <Link to="/register" className="font-semibold text-neutral-900 underline">Create an account</Link></p>
    </Frame>
  );
}

export function Register() {
  const { me, register, loginWithGoogle } = useAuth();
  const nav = useNavigate();
  const [f, setF] = useState({ full_name: "", email: "", password: "", role: "job_seeker", company_name: "" });
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  if (me) return <Navigate to={home(me)} replace />;
  const done = (p: Me) => nav(home(p), { replace: true });
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setErr(""); setBusy(true);
    try { done(await register({ ...f, company_name: f.role === "recruiter" ? f.company_name : undefined })); } catch (x) { setErr(errMsg(x, "Could not register")); } finally { setBusy(false); }
  };
  return (
    <Frame title="Create your account" subtitle="Join as a job seeker or a recruiter.">
      <GoogleButton onError={setErr} onCredential={async (c) => { setErr(""); try { done(await loginWithGoogle(c)); } catch (x) { setErr(errMsg(x, "Google sign-in failed")); } }} />
      <p className="mt-2 text-center text-[11px] text-neutral-500">Google sign-up creates a job seeker account. Recruiters register with email below.</p>
      <Divider />
      <form onSubmit={submit} className="space-y-4">
        <Input label="Full name" required minLength={2} value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} />
        <Input label="Email" type="email" required autoComplete="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} />
        <PasswordField label="Password (min 8 characters)" autoComplete="new-password" minLength={8} value={f.password} onChange={(v) => setF({ ...f, password: v })} />
        <Select label="I am a" value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })}>
          <option value="job_seeker">Job seeker</option><option value="recruiter">Recruiter</option></Select>
        {f.role === "recruiter" && <Input label="Company name" required value={f.company_name} onChange={(e) => setF({ ...f, company_name: e.target.value })} />}
        {err && <p role="alert" className="rounded-xl bg-red-50 px-3 py-2 text-sm text-red-700">{err}</p>}
        <Button type="submit" loading={busy} className="w-full">Create account</Button>
      </form>
      <p className="mt-6 text-center text-sm text-neutral-600">Already registered? <Link to="/login" className="font-semibold text-neutral-900 underline">Sign in</Link></p>
    </Frame>
  );
}
