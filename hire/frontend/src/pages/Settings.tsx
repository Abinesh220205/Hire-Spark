import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, CreditCard, KeyRound, Lock, ShieldAlert } from "lucide-react";
import { ReactNode, useState } from "react";
import { Link } from "react-router-dom";
import { Button, Card, ErrorBox, Input, Select, Skeleton, cn } from "@/components/ui";
import { api, errMsg } from "@/lib/api";
import { useAuth } from "@/lib/auth";

function Toggle({ label, hint, on, onChange, locked }: { label: string; hint?: string; on: boolean; onChange: (v: boolean) => void; locked?: boolean }) {
  return (
    <div className="flex items-center justify-between gap-4 py-3">
      <div><p className="text-sm font-medium">{label}</p>{hint && <p className="text-xs text-neutral-500">{hint}</p>}</div>
      <button role="switch" aria-checked={on} aria-label={label} disabled={locked} onClick={() => onChange(!on)} className={cn("relative h-6 w-11 shrink-0 rounded-full transition", on ? "bg-emerald-500" : "bg-neutral-300", locked && "opacity-50")}>
        <span className={cn("absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition-all", on ? "left-[22px]" : "left-0.5")} /></button>
    </div>
  );
}
const Group = ({ icon: I, title, children }: { icon: any; title: string; children: ReactNode }) => (
  <Card className="p-6"><h2 className="mb-1 flex items-center gap-2 font-semibold"><I className="h-4 w-4 text-neutral-500" />{title}</h2><div className="divide-y divide-neutral-100">{children}</div></Card>
);

export default function Settings() {
  const { me, logout } = useAuth();
  const qc = useQueryClient();
  const s = useQuery({ queryKey: ["settings"], queryFn: async () => (await api.get("/settings")).data });
  const [note, setNote] = useState("");
  const save = useMutation({ mutationFn: (b: object) => api.put("/settings", b), onSuccess: (r) => { qc.setQueryData(["settings"], (o: any) => ({ ...o, ...r.data })); setNote("Saved"); setTimeout(() => setNote(""), 1500); }, onError: (e) => setNote(errMsg(e)) });
  const [pw, setPw] = useState({ current_password: "", new_password: "" }); const [pwMsg, setPwMsg] = useState<{ ok: boolean; t: string } | null>(null);
  const change = useMutation({ mutationFn: () => api.post("/settings/password", pw), onSuccess: () => { setPwMsg({ ok: true, t: "Password updated." }); setPw({ current_password: "", new_password: "" }); }, onError: (e) => setPwMsg({ ok: false, t: errMsg(e) }) });
  const [del, setDel] = useState(""); const [delErr, setDelErr] = useState("");
  const deactivate = useMutation({ mutationFn: () => api.post("/settings/deactivate", { password: del }), onSuccess: () => logout(), onError: (e) => setDelErr(errMsg(e)) });
  if (s.isLoading || !s.data) return <div className="mx-auto max-w-2xl space-y-4 pt-6"><Skeleton className="h-60" /><Skeleton className="h-60" /></div>;
  const n = s.data.notifications, pr = s.data.privacy;
  const setN = (k: string, v: boolean) => save.mutate({ notifications: { [k]: v } });
  const setP = (k: string, v: unknown) => save.mutate({ privacy: { [k]: v } });
  return (
    <div className="mx-auto max-w-2xl space-y-4 pt-6">
      <div className="flex items-center justify-between"><h1 className="text-2xl font-semibold">Settings</h1><span role="status" className="text-xs text-neutral-500">{note}</span></div>
      <Group icon={Bell} title="Notifications">
        <Toggle label="Email notifications" hint="Receipts and security alerts are always emailed." on={n.email} onChange={(v) => setN("email", v)} />
        <Toggle label="Messages" hint="Private and group chat" on={n.messages} onChange={(v) => setN("messages", v)} />
        <Toggle label="Network" hint="Connection requests and new followers" on={n.network} onChange={(v) => setN("network", v)} />
        <Toggle label="Job alerts" hint="New jobs that match your profile" on={n.jobs} onChange={(v) => setN("jobs", v)} />
        <Toggle label="Applications" on={n.applications} hint="Status changes, assessments and interviews are always delivered" onChange={(v) => setN("applications", v)} />
        <Toggle label="Likes and comments" on={n.social} onChange={(v) => setN("social", v)} />
        <Toggle label="Offers and announcements" on={n.marketing} onChange={(v) => setN("marketing", v)} />
      </Group>
      <Group icon={Lock} title="Privacy">
        <div className="py-3"><Select label="Who can see your full profile" value={pr.profile_visibility} onChange={(e) => setP("profile_visibility", e.target.value)}>
          <option value="public">Everyone on Hire Spark</option><option value="connections">Only my connections (others see name and headline)</option></Select></div>
        <div className="py-3"><Select label="Who can message you" value={pr.allow_messages_from} onChange={(e) => setP("allow_messages_from", e.target.value)}>
          <option value="everyone">Everyone</option><option value="connections">Only my connections</option></Select></div>
        <Toggle label="Show my name when I view profiles" hint="Turn off to browse privately. You also won't see who viewed you by name." on={pr.show_viewer_identity} onChange={(v) => setP("show_viewer_identity", v)} />
        <Toggle label="Appear in search" on={pr.show_in_search} onChange={(v) => setP("show_in_search", v)} />
        <Toggle label="Show my followers and connections list" on={pr.show_followers} onChange={(v) => setP("show_followers", v)} />
      </Group>
      <Card className="flex items-center justify-between p-6"><div><h2 className="flex items-center gap-2 font-semibold"><CreditCard className="h-4 w-4 text-neutral-500" />Billing</h2><p className="text-xs text-neutral-500">Plans, receipts and what you have unlocked.</p></div><Link to="/billing"><Button variant="outline" size="sm">Open billing</Button></Link></Card>
      <Card className="p-6"><h2 className="mb-3 flex items-center gap-2 font-semibold"><KeyRound className="h-4 w-4 text-neutral-500" />Account</h2>
        <p className="mb-3 text-sm text-neutral-600">Signed in as <b>{s.data.email}</b>{s.data.has_google && " (Google linked)"}</p>
        <form onSubmit={(e) => { e.preventDefault(); setPwMsg(null); change.mutate(); }} className="grid gap-3 sm:grid-cols-2">
          <Input label="Current password" type="password" autoComplete="current-password" required value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} />
          <Input label="New password (8+ characters)" type="password" autoComplete="new-password" minLength={8} required value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} />
          <div className="sm:col-span-2 flex items-center gap-3"><Button type="submit" loading={change.isPending}>Change password</Button>{pwMsg && <span role="status" className={cn("text-xs", pwMsg.ok ? "text-emerald-700" : "text-red-600")}>{pwMsg.t}</span>}</div></form></Card>
      <Card className="border border-red-100 p-6"><h2 className="mb-1 flex items-center gap-2 font-semibold text-red-700"><ShieldAlert className="h-4 w-4" />Deactivate account</h2>
        <p className="mb-3 text-xs text-neutral-500">You will be signed out and hidden from everyone. {me?.role === "recruiter" ? "Your company page and jobs stay up." : ""}</p>
        <div className="flex flex-wrap items-end gap-3"><Input label="Confirm with your password" type="password" value={del} onChange={(e) => setDel(e.target.value)} className="min-w-56" />
          <Button variant="danger" disabled={!del} loading={deactivate.isPending} onClick={() => confirm("Deactivate your account?") && deactivate.mutate()}>Deactivate</Button></div>{delErr && <ErrorBox message={delErr} />}</Card>
    </div>
  );
}
