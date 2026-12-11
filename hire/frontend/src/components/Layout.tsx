import { Bookmark, Briefcase, Calendar, Compass, CreditCard, FileText, GraduationCap, LayoutDashboard, LogOut, Mail, Settings, ShieldCheck, User, Zap } from "lucide-react";
import { ReactNode, useEffect, useRef, useState } from "react";
import { Link, NavLink, useNavigate } from "react-router-dom";
import { NotificationBell, useUnread } from "@/components/Notifications";
import { useAuth } from "@/lib/auth";
import { Avatar, cn } from "./ui";

/** Hire Spark wordmark. `pill` = dark nav pill, `plain` = large mark for the sign-in screens. Never stretches to fill its parent. */
export function Logo({ variant = "pill" }: { variant?: "pill" | "plain" }) {
  const mark = (size: string) => (
    <span className={cn("flex shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-amber-300 to-orange-500 text-neutral-900 shadow-sm", size)} aria-hidden>
      <Zap className="h-[55%] w-[55%] fill-current" strokeWidth={2.2} />
    </span>
  );
  if (variant === "plain")
    return (
      <Link to="/" aria-label="Hire Spark home" className="inline-flex w-fit items-center gap-3">
        {mark("h-11 w-11")}<span className="text-2xl font-semibold tracking-tight text-neutral-900">Hire <span className="text-orange-600">Spark</span></span>
      </Link>
    );
  return (
    <Link to="/" aria-label="Hire Spark home" className="inline-flex h-12 w-fit items-center gap-2.5 rounded-full bg-neutral-900 pl-2 pr-5 text-[17px] font-semibold tracking-tight text-white shadow-md">
      {mark("h-8 w-8")}<span>Hire <span className="text-amber-300">Spark</span></span>
    </Link>
  );
}

const NAV = {
  job_seeker: [["/jobs", "Find Jobs"], ["/network", "Network"], ["/companies", "Companies"], ["/courses", "Learn"], ["/applications", "My Applications"], ["/assessments", "Assessments"]],
  recruiter: [["/recruiter", "Dashboard"], ["/jobs", "Jobs"], ["/network", "Network"], ["/companies", "Companies"], ["/billing", "Plans"]],
  admin: [["/admin", "Admin"], ["/jobs", "Jobs"], ["/companies", "Companies"], ["/network", "Network"]],
} as const;

function UserMenu() {
  const { me, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const h = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false); };
    const k = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", h); document.addEventListener("keydown", k);
    return () => { document.removeEventListener("mousedown", h); document.removeEventListener("keydown", k); };
  }, [open]);
  if (!me) return null;
  const items: [any, string, string][] = [[User, "/profile", "My profile"], [Settings, "/settings", "Settings"], [CreditCard, "/billing", me.role === "recruiter" ? "Hiring plans" : "Plans & billing"],
    ...(me.role === "job_seeker" ? ([[Compass, "/career", "Career guidance"], [FileText, "/resume-maker", "Resume maker"], [GraduationCap, "/courses", "Courses"]] as [any, string, string][]) : [])];
  return (
    <div className="relative" ref={ref}>
      <button aria-label="Account menu" aria-expanded={open} onClick={() => setOpen(!open)} className="flex h-11 w-11 items-center justify-center overflow-hidden rounded-full bg-neutral-800 shadow-card"><Avatar name={me.full_name} url={me.avatar_url} size={44} /></button>
      {open && <div className="absolute right-0 z-40 mt-2 w-64 animate-fadeIn rounded-2xl bg-white p-2 shadow-2xl">
        <div className="border-b border-neutral-100 px-3 pb-2 pt-1"><p className="truncate text-sm font-semibold">{me.full_name}</p><p className="truncate text-xs text-neutral-500">{me.email}</p></div>
        {items.map(([I, to, t]) => <Link key={to} to={to} onClick={() => setOpen(false)} className="flex items-center gap-2.5 rounded-xl px-3 py-2 text-sm hover:bg-neutral-50"><I className="h-4 w-4 text-neutral-500" />{t}</Link>)}
        <button onClick={() => { logout(); }} className="mt-1 flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-sm text-red-600 hover:bg-red-50"><LogOut className="h-4 w-4" />Log out</button></div>}
    </div>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  const { me } = useAuth();
  const nav = useNavigate();
  const unread = useUnread();
  if (!me) return null;
  const links = NAV[me.role];
  const rail = [
    [User, "/profile", "Profile"], [Bookmark, "/applications?tab=saved", "Saved jobs"], [FileText, "/applications", "Applications"],
    [Calendar, "/assessments", "Assessments"], [Compass, "/career", "Career guidance"], [Settings, "/settings", "Settings"],
  ] as const;
  return (
    <div className="mx-auto min-h-screen max-w-[1320px] p-3 sm:p-5">
      <header className="relative z-30 flex flex-wrap items-center justify-between gap-3 px-1 py-2">
        <Logo />
        <nav aria-label="Primary" className="order-3 flex w-full gap-1 overflow-x-auto md:order-none md:w-auto">
          {links.map(([to, text]) => (
            <NavLink key={to + text} to={to} className={({ isActive }) =>
              cn("whitespace-nowrap rounded-full px-5 py-3 text-[13px] font-medium transition", isActive ? "bg-black text-white shadow-md" : "text-neutral-800 hover:bg-white/60")}>{text}</NavLink>))}
        </nav>
        <div className="flex items-center gap-2.5">
          <button aria-label={`Messages${unread.data?.messages ? `, ${unread.data.messages} unread` : ""}`} onClick={() => nav("/messages")} className="relative flex h-11 w-11 items-center justify-center rounded-full bg-white shadow-card hover:bg-neutral-50"><Mail className="h-[18px] w-[18px] text-red-500" />
            {!!unread.data?.messages && <span className="absolute -right-0.5 -top-0.5 flex h-5 min-w-5 items-center justify-center rounded-full bg-red-500 px-1 text-[10px] font-bold text-white">{unread.data.messages}</span>}</button>
          <NotificationBell />
          <UserMenu />
        </div>
      </header>
      <div className="relative mt-2">
        {me.role === "job_seeker" && (
          <aside aria-label="Quick links" className="fixed left-4 top-1/2 z-20 hidden -translate-y-1/2 flex-col gap-3 2xl:flex">
            {rail.map(([Icon, to, t], i) => (
              <Link key={i} to={to} title={t} aria-label={t} className="flex h-11 w-11 items-center justify-center rounded-full bg-white shadow-card hover:bg-neutral-50"><Icon className="h-[18px] w-[18px]" /></Link>))}
          </aside>)}
        <main className="animate-fadeIn">{children}</main>
      </div>
      <footer className="mt-10 pb-6 text-center text-xs text-neutral-500">
        Hire Spark · {me.role === "admin" && <ShieldCheck className="inline h-3 w-3" />}
        {me.role === "recruiter" && <Briefcase className="inline h-3 w-3" />}{me.role === "job_seeker" && <LayoutDashboard className="inline h-3 w-3" />}
      </footer>
    </div>
  );
}
