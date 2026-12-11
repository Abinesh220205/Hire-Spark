import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Plus, Search, Send, UserMinus, UserPlus, Users } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Avatar, Button, Card, Empty, ErrorBox, Modal, cn } from "@/components/ui";
import { api, errMsg } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { ago } from "@/lib/format";

type Active = { kind: "user"; id: number } | { kind: "group"; id: number } | null;

function NewGroup({ open, onClose, onCreated }: { open: boolean; onClose: () => void; onCreated: (id: number) => void }) {
  const [name, setName] = useState(""); const [ids, setIds] = useState<number[]>([]); const [err, setErr] = useState("");
  const net = useQuery({ queryKey: ["network"], enabled: open, queryFn: async () => (await api.get("/network")).data });
  const create = useMutation({ mutationFn: async () => (await api.post("/groups", { name, member_ids: ids })).data, onSuccess: (g) => { setName(""); setIds([]); onCreated(g.id); onClose(); }, onError: (e) => setErr(errMsg(e)) });
  return (
    <Modal open={open} onClose={onClose} title="New group chat">
      <input value={name} onChange={(e) => setName(e.target.value)} maxLength={100} aria-label="Group name" placeholder="Group name" className="mb-3 w-full rounded-xl bg-neutral-100 px-3.5 py-2.5 text-sm" />
      <p className="mb-1.5 text-xs font-semibold">Add people from your connections</p>
      <div className="mb-3 max-h-56 space-y-1 overflow-y-auto">{net.data?.connections.map((c: any) => (
        <label key={c.user_id} className="flex cursor-pointer items-center gap-2 rounded-xl px-2 py-1.5 text-sm hover:bg-neutral-50"><input type="checkbox" checked={ids.includes(c.user_id)} onChange={() => setIds(ids.includes(c.user_id) ? ids.filter((x) => x !== c.user_id) : [...ids, c.user_id])} /><Avatar name={c.full_name} url={c.avatar_url} size={28} />{c.full_name}</label>))}
        {net.data && !net.data.connections.length && <p className="text-xs text-neutral-500">Connect with people first, then you can add them to a group.</p>}</div>
      {err && <ErrorBox message={err} />}
      <Button className="mt-2 w-full" disabled={name.trim().length < 2 || !ids.length} loading={create.isPending} onClick={() => create.mutate()}>Create group</Button>
    </Modal>
  );
}

function GroupInfo({ gid, open, onClose, meId }: { gid: number; open: boolean; onClose: () => void; meId: number }) {
  const qc = useQueryClient();
  const g = useQuery({ queryKey: ["group", gid], enabled: open, queryFn: async () => (await api.get(`/groups/${gid}`)).data });
  const net = useQuery({ queryKey: ["network"], enabled: open, queryFn: async () => (await api.get("/network")).data });
  const [name, setName] = useState(""); const [err, setErr] = useState("");
  const done = () => { qc.invalidateQueries({ queryKey: ["group", gid] }); qc.invalidateQueries({ queryKey: ["groups"] }); qc.invalidateQueries({ queryKey: ["group-thread", gid] }); };
  const rename = useMutation({ mutationFn: () => api.patch(`/groups/${gid}`, { name }), onSuccess: () => { setName(""); done(); }, onError: (e) => setErr(errMsg(e)) });
  const add = useMutation({ mutationFn: (uid: number) => api.post(`/groups/${gid}/members`, { user_ids: [uid] }), onSuccess: done, onError: (e) => setErr(errMsg(e)) });
  const remove = useMutation({ mutationFn: (uid: number) => api.delete(`/groups/${gid}/members/${uid}`), onSuccess: done, onError: (e) => setErr(errMsg(e)) });
  const isAdmin = g.data?.role === "admin";
  const inGroup = new Set(g.data?.members.map((m: any) => m.user_id));
  return (
    <Modal open={open} onClose={onClose} title={g.data?.name ?? "Group"}>
      {isAdmin && <div className="mb-4 flex gap-2"><input value={name} onChange={(e) => setName(e.target.value)} placeholder="Rename group" aria-label="Rename group" className="flex-1 rounded-xl bg-neutral-100 px-3 py-2 text-sm" /><Button size="sm" disabled={name.trim().length < 2} onClick={() => rename.mutate()}>Rename</Button></div>}
      <p className="mb-1.5 text-xs font-semibold">{g.data?.members.length} members</p>
      <ul className="mb-4 space-y-1">{g.data?.members.map((m: any) => (
        <li key={m.user_id} className="flex items-center gap-2 rounded-xl px-2 py-1.5 text-sm"><Avatar name={m.full_name} url={m.avatar_url} size={28} /><span className="flex-1 truncate">{m.full_name}{m.role === "admin" && <span className="ml-1.5 text-[10px] text-neutral-500">admin</span>}</span>
          {(isAdmin || m.user_id === meId) && <button aria-label={m.user_id === meId ? "Leave group" : `Remove ${m.full_name}`} onClick={() => confirm(m.user_id === meId ? "Leave this group?" : `Remove ${m.full_name}?`) && remove.mutate(m.user_id)} className="rounded-full p-1.5 text-red-600 hover:bg-red-50"><UserMinus className="h-3.5 w-3.5" /></button>}</li>))}</ul>
      {isAdmin && <><p className="mb-1.5 text-xs font-semibold">Add from connections</p><div className="max-h-36 space-y-1 overflow-y-auto">{net.data?.connections.filter((c: any) => !inGroup.has(c.user_id)).map((c: any) => (
        <button key={c.user_id} onClick={() => add.mutate(c.user_id)} className="flex w-full items-center gap-2 rounded-xl px-2 py-1.5 text-left text-sm hover:bg-neutral-50"><UserPlus className="h-3.5 w-3.5" />{c.full_name}</button>))}</div></>}
      {err && <ErrorBox message={err} />}
    </Modal>
  );
}

export default function Messages() {
  const { me } = useAuth();
  const qc = useQueryClient();
  const [sp, setSp] = useSearchParams();
  const initial: Active = sp.get("group") ? { kind: "group", id: Number(sp.get("group")) } : sp.get("user") || sp.get("to") ? { kind: "user", id: Number(sp.get("user") ?? sp.get("to")) } : null;
  const [active, setActiveRaw] = useState<Active>(initial);
  const [text, setText] = useState(""); const [err, setErr] = useState(""); const [filter, setFilter] = useState("");
  const [newGroup, setNewGroup] = useState(false); const [info, setInfo] = useState(false);
  const end = useRef<HTMLDivElement>(null);
  const setActive = (a: Active) => { setActiveRaw(a); setErr(""); setSp(a ? { [a.kind]: String(a.id) } : {}, { replace: true }); };
  const convos = useQuery({ queryKey: ["conversations"], queryFn: async () => (await api.get<any[]>("/messages")).data });
  const groups = useQuery({ queryKey: ["groups"], queryFn: async () => (await api.get<any[]>("/groups")).data });
  const net = useQuery({ queryKey: ["network"], queryFn: async () => (await api.get("/network")).data });
  const thread = useQuery({ queryKey: ["thread", active?.id], enabled: active?.kind === "user", queryFn: async () => (await api.get<any[]>("/messages", { params: { with_user: active!.id } })).data });
  const gthread = useQuery({ queryKey: ["group-thread", active?.id], enabled: active?.kind === "group", queryFn: async () => { const d = (await api.get(`/groups/${active!.id}/messages`)).data; return (Array.isArray(d) ? d : d.items) as any[]; } });
  const ginfo = useQuery({ queryKey: ["group", active?.id], enabled: active?.kind === "group", queryFn: async () => (await api.get(`/groups/${active!.id}`)).data });
  const sent = () => { setText(""); setErr(""); ["thread", "group-thread", "conversations", "groups"].forEach((k) => qc.invalidateQueries({ queryKey: [k] })); };
  const send = useMutation({ mutationFn: (): Promise<unknown> => (active!.kind === "user" ? api.post("/messages", { recipient_id: active!.id, body: text }) : api.post(`/groups/${active!.id}/messages`, { body: text })), onSuccess: sent, onError: (e) => setErr(errMsg(e)) });
  const rows = active?.kind === "group" ? gthread.data : thread.data;
  useEffect(() => { end.current?.scrollIntoView({ behavior: "smooth" }); }, [rows?.length, active?.id]);
  // opening a chat clears its unread badges
  useEffect(() => { if (active) { qc.invalidateQueries({ queryKey: ["unread"] }); qc.invalidateQueries({ queryKey: ["notifications"] }); } }, [rows?.length, active?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const people = new Map<number, { name: string; avatar?: string | null; last?: string; at?: string; unread?: number }>();
  net.data?.connections.forEach((c: any) => people.set(c.user_id, { name: c.full_name, avatar: c.avatar_url }));
  convos.data?.forEach((c) => people.set(c.user_id, { name: c.full_name, avatar: c.avatar_url, last: c.last, at: c.at, unread: c.unread }));
  if (active?.kind === "user" && !people.has(active.id)) people.set(active.id, { name: "Conversation" });
  const f = filter.toLowerCase();
  const peopleList = [...people.entries()].filter(([, v]) => v.name.toLowerCase().includes(f)).sort((a, b) => (b[1].at ?? "").localeCompare(a[1].at ?? ""));
  const groupList = (groups.data ?? []).filter((g) => g.name.toLowerCase().includes(f));
  const title = active?.kind === "group" ? ginfo.data?.name ?? "Group" : active ? people.get(active.id)?.name : "";
  const senderName = (id: number | null) => ginfo.data?.members.find((m: any) => m.user_id === id)?.full_name;
  return (
    <div className="grid gap-4 pt-6 md:grid-cols-[320px_1fr]">
      <Card className={cn("flex h-[74vh] flex-col p-3", active && "hidden md:flex")}>
        <div className="mb-2 flex items-center justify-between px-2 pt-1"><h2 className="text-base font-semibold">Messages</h2><Button size="sm" variant="outline" onClick={() => setNewGroup(true)}><Plus className="h-3.5 w-3.5" />Group</Button></div>
        <div className="relative mb-2"><Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-neutral-400" /><input value={filter} onChange={(e) => setFilter(e.target.value)} aria-label="Search conversations" placeholder="Search" className="w-full rounded-full bg-neutral-100 py-2 pl-9 pr-3 text-xs" /></div>
        <div className="flex-1 space-y-0.5 overflow-y-auto">
          {!!groupList.length && <p className="px-3 pb-1 pt-2 text-[11px] font-semibold uppercase tracking-wide text-neutral-400">Groups</p>}
          {groupList.map((g) => (<button key={g.id} onClick={() => setActive({ kind: "group", id: g.id })} className={cn("flex w-full items-center gap-3 rounded-2xl px-3 py-2.5 text-left hover:bg-neutral-100", active?.kind === "group" && active.id === g.id && "bg-neutral-100")}>
            <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-violet-500 to-blue-600 text-white"><Users className="h-4 w-4" /></span>
            <span className="min-w-0 flex-1"><b className="block truncate text-sm">{g.name}</b><span className="block truncate text-xs text-neutral-500">{g.last ?? `${g.members} members`}</span></span>
            {!!g.unread && <span className="rounded-full bg-red-500 px-1.5 text-[10px] font-semibold text-white">{g.unread}</span>}</button>))}
          <p className="px-3 pb-1 pt-3 text-[11px] font-semibold uppercase tracking-wide text-neutral-400">Direct</p>
          {peopleList.map(([id, v]) => (<button key={id} onClick={() => setActive({ kind: "user", id })} className={cn("flex w-full items-center gap-3 rounded-2xl px-3 py-2.5 text-left hover:bg-neutral-100", active?.kind === "user" && active.id === id && "bg-neutral-100")}>
            <Avatar name={v.name} url={v.avatar} size={40} /><span className="min-w-0 flex-1"><b className="block truncate text-sm">{v.name}</b><span className="block truncate text-xs text-neutral-500">{v.last ?? "Start a conversation"}</span></span>
            <span className="flex flex-col items-end gap-1">{v.at && <span className="text-[10px] text-neutral-400">{ago(v.at)}</span>}{!!v.unread && <span className="rounded-full bg-red-500 px-1.5 text-[10px] font-semibold text-white">{v.unread}</span>}</span></button>))}
          {!peopleList.length && !groupList.length && !convos.isLoading && <p className="p-4 text-center text-xs text-neutral-500">Connect with people from the <Link to="/network" className="underline">Network</Link> page to start chatting.</p>}
        </div>
      </Card>
      <Card className={cn("flex h-[74vh] flex-col p-0", !active && "hidden md:flex")}>
        {!active ? <div className="m-auto"><Empty title="Select a conversation" hint="Chat privately with connections or create a group. Messages arrive in real time." /></div> : (<>
          <div className="flex items-center gap-3 border-b border-neutral-100 px-4 py-3"><button className="md:hidden" aria-label="Back" onClick={() => setActive(null)}><ArrowLeft className="h-5 w-5" /></button>
            {active.kind === "user" ? <Link to={`/profile/${active.id}`} className="flex items-center gap-3 text-sm font-semibold hover:underline"><Avatar name={title ?? "?"} url={people.get(active.id)?.avatar} size={36} />{title}</Link>
              : <button onClick={() => setInfo(true)} className="flex items-center gap-3 text-left text-sm font-semibold"><span className="flex h-9 w-9 items-center justify-center rounded-full bg-gradient-to-br from-violet-500 to-blue-600 text-white"><Users className="h-4 w-4" /></span><span>{title}<span className="block text-xs font-normal text-neutral-500">{ginfo.data?.members.length} members · tap for details</span></span></button>}</div>
          <div className="flex-1 space-y-2 overflow-y-auto p-5" aria-live="polite">
            {rows?.map((m: any) => {
              if (active.kind === "group" && m.sender_id == null) return <p key={m.id} className="text-center text-[11px] text-neutral-400">{m.body}</p>;
              const mineMsg = m.sender_id === me?.id;
              return (<div key={m.id} className={cn("max-w-[75%]", mineMsg && "ml-auto")}>
                {active.kind === "group" && !mineMsg && <p className="mb-0.5 ml-3 text-[11px] font-medium text-neutral-500">{m.sender_name ?? senderName(m.sender_id)}</p>}
                <div className={cn("rounded-2xl px-4 py-2 text-sm", mineMsg ? "bg-black text-white" : "bg-neutral-100")}>{m.body}</div>
                <p className={cn("mt-0.5 px-2 text-[10px] text-neutral-400", mineMsg && "text-right")}>{ago(m.created_at)}</p></div>);
            })}
            {rows?.length === 0 && <p className="text-center text-xs text-neutral-600">No messages yet. Say hello 👋</p>}<div ref={end} /></div>
          {err && <div className="px-5"><ErrorBox message={err} /></div>}
          <form onSubmit={(e) => { e.preventDefault(); text.trim() && send.mutate(); }} className="flex gap-2 border-t border-neutral-100 p-3">
            <input value={text} onChange={(e) => setText(e.target.value)} maxLength={2000} aria-label="Message" placeholder="Write a message…" className="flex-1 rounded-full bg-neutral-100 px-5 py-2.5 text-sm" />
            <Button type="submit" loading={send.isPending} aria-label="Send"><Send className="h-4 w-4" /></Button></form></>)}
      </Card>
      <NewGroup open={newGroup} onClose={() => setNewGroup(false)} onCreated={(id) => { qc.invalidateQueries({ queryKey: ["groups"] }); setActive({ kind: "group", id }); }} />
      {active?.kind === "group" && me && <GroupInfo gid={active.id} open={info} onClose={() => setInfo(false)} meId={me.id} />}
    </div>
  );
}
