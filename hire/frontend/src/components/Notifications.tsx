import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, BellRing, Briefcase, CalendarClock, CreditCard, Heart, Mail, Megaphone, ShieldCheck, Trash2, UserPlus } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Button, Empty, cn } from "@/components/ui";
import { api } from "@/lib/api";
import { ago } from "@/lib/format";

export const KIND_ICON: Record<string, any> = { message: Mail, connection: UserPlus, follow: UserPlus, job_alert: Briefcase, application: Briefcase, status: Briefcase, interview: CalendarClock,
  assessment: CalendarClock, reminder: BellRing, like: Heart, comment: Heart, payment: CreditCard, company: ShieldCheck, ad: Megaphone, marketing: Megaphone };
export const FILTERS: [string, string][] = [["", "All"], ["message", "Messages"], ["connection", "Network"], ["job_alert", "Jobs"], ["application", "Applications"], ["payment", "Payments"]];

export function useUnread() {
  return useQuery({ queryKey: ["unread"], refetchInterval: 45000, queryFn: async () => (await api.get<{ notifications: number; messages: number }>("/notifications/unread-count")).data });
}

/** Marks the notification read, then opens its deep link (e.g. a message notification opens that chat). */
export function useOpenNotification(after?: () => void) {
  const qc = useQueryClient();
  const nav = useNavigate();
  return (n: any) => {
    const go = () => { qc.invalidateQueries({ queryKey: ["notifications"] }); qc.invalidateQueries({ queryKey: ["unread"] }); after?.(); if (n.link) nav(n.link); };
    (n.is_read ? Promise.resolve() : api.post(`/notifications/${n.id}/read`)).catch(() => undefined).finally(go);
  };
}

export function NotificationItem({ n, onOpen, onDelete }: { n: any; onOpen: (n: any) => void; onDelete?: (id: number) => void }) {
  const Icon = KIND_ICON[n.kind] ?? Bell;
  return (
    <li className="group relative">
      <button onClick={() => onOpen(n)} className={cn("flex w-full items-start gap-3 rounded-xl px-3 py-2.5 text-left hover:bg-neutral-50", !n.is_read && "bg-blue-50/70")}>
        <span className={cn("mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full", n.is_read ? "bg-neutral-100 text-neutral-500" : "bg-blue-100 text-blue-700")}><Icon className="h-4 w-4" /></span>
        <span className="min-w-0 flex-1"><span className={cn("block text-sm", !n.is_read && "font-semibold")}>{n.title}</span>{n.body && <span className="block truncate text-xs text-neutral-500">{n.body}</span>}</span>
        <span className="shrink-0 text-[10px] text-neutral-400">{ago(n.created_at)}</span>
      </button>
      {onDelete && <button aria-label="Delete notification" onClick={() => onDelete(n.id)} className="absolute right-2 top-1/2 hidden -translate-y-1/2 rounded-full bg-white p-1.5 text-red-600 shadow group-hover:block"><Trash2 className="h-3.5 w-3.5" /></button>}
    </li>
  );
}

export function NotificationBell() {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const qc = useQueryClient();
  const unread = useUnread();
  const { data = [] } = useQuery({ queryKey: ["notifications", "", false], enabled: open, queryFn: async () => (await api.get<any[]>("/notifications")).data });
  const readAll = useMutation({ mutationFn: () => api.post("/notifications/read-all"), onSuccess: () => { qc.invalidateQueries({ queryKey: ["notifications"] }); qc.invalidateQueries({ queryKey: ["unread"] }); } });
  const openN = useOpenNotification(() => setOpen(false));
  useEffect(() => {
    if (!open) return;
    const h = (e: MouseEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    const k = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", h); document.addEventListener("keydown", k);
    return () => { document.removeEventListener("mousedown", h); document.removeEventListener("keydown", k); };
  }, [open]);
  const n = unread.data?.notifications ?? 0;
  return (
    <div className="relative" ref={box}>
      <button aria-label={`Notifications${n ? `, ${n} unread` : ""}`} aria-expanded={open} onClick={() => setOpen(!open)} className="relative flex h-11 w-11 items-center justify-center rounded-full bg-white shadow-card hover:bg-neutral-50">
        <Bell className="h-[18px] w-[18px]" />{n > 0 && <span className="absolute -right-0.5 -top-0.5 flex h-5 min-w-5 items-center justify-center rounded-full bg-red-500 px-1 text-[10px] font-bold text-white">{n > 99 ? "99+" : n}</span>}
      </button>
      {open && (
        <div className="absolute right-0 z-40 mt-2 w-[22rem] max-w-[92vw] animate-fadeIn rounded-2xl bg-white p-2 shadow-2xl">
          <div className="mb-1 flex items-center justify-between px-3 py-2"><span className="text-sm font-semibold">Notifications</span>
            <button onClick={() => readAll.mutate()} disabled={!n} className="text-xs text-neutral-500 hover:underline disabled:opacity-40">Mark all read</button></div>
          <ul className="max-h-96 space-y-0.5 overflow-y-auto">{data.length === 0 ? <li className="p-6 text-center text-sm text-neutral-500">You're all caught up.</li> : data.slice(0, 12).map((x) => <NotificationItem key={x.id} n={x} onOpen={openN} />)}</ul>
          <Link to="/notifications" onClick={() => setOpen(false)} className="mt-1 block rounded-xl py-2.5 text-center text-xs font-semibold text-blue-700 hover:bg-neutral-50">See all notifications</Link>
        </div>)}
    </div>
  );
}

export default function NotificationsPage() {
  const [kind, setKind] = useState("");
  const [onlyUnread, setOnlyUnread] = useState(false);
  const [page, setPage] = useState(1);
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["notifications", kind, onlyUnread, page], queryFn: async () => (await api.get<any[]>("/notifications", { params: { kind: kind || undefined, unread: onlyUnread || undefined, page } })).data });
  const inv = () => { qc.invalidateQueries({ queryKey: ["notifications"] }); qc.invalidateQueries({ queryKey: ["unread"] }); };
  const readAll = useMutation({ mutationFn: () => api.post("/notifications/read-all"), onSuccess: inv });
  const del = useMutation({ mutationFn: (id: number) => api.delete(`/notifications/${id}`), onSuccess: inv });
  const open = useOpenNotification();
  return (
    <div className="mx-auto max-w-2xl pt-6">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2"><h1 className="text-2xl font-semibold">Notifications</h1>
        <div className="flex gap-2"><Link to="/settings"><Button size="sm" variant="outline">Preferences</Button></Link><Button size="sm" onClick={() => readAll.mutate()}>Mark all read</Button></div></div>
      <div className="mb-3 flex flex-wrap items-center gap-1.5">{FILTERS.map(([k, l]) => <button key={k} onClick={() => { setKind(k); setPage(1); }} className={cn("rounded-full px-4 py-1.5 text-sm font-medium", kind === k ? "bg-black text-white" : "bg-white text-neutral-700 hover:bg-neutral-100")}>{l}</button>)}
        <label className="ml-auto flex items-center gap-1.5 text-xs"><input type="checkbox" checked={onlyUnread} onChange={(e) => { setOnlyUnread(e.target.checked); setPage(1); }} />Unread only</label></div>
      <div className="rounded-3xl bg-white p-2 shadow-card">{q.data?.length ? <ul className="space-y-0.5">{q.data.map((n) => <NotificationItem key={n.id} n={n} onOpen={open} onDelete={(id) => del.mutate(id)} />)}</ul> : <Empty title="No notifications" hint="New messages, requests, job alerts and payments will show up here." />}</div>
      <div className="mt-3 flex justify-center gap-2"><Button size="sm" variant="outline" disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</Button><Button size="sm" variant="outline" disabled={(q.data?.length ?? 0) < 30} onClick={() => setPage(page + 1)}>Next</Button></div>
    </div>
  );
}
