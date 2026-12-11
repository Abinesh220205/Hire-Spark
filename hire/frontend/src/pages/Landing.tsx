import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Briefcase, Building2, Search, ShieldCheck, Sparkles, Users } from "lucide-react";
import { FormEvent, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { CompanyLogo } from "@/components/JobCard";
import { Logo } from "@/components/Layout";
import { Badge, Button, Card, ErrorBox, Skeleton, fmtSalary, label } from "@/components/ui";
import { Company, Job, api, errMsg } from "@/lib/api";

interface Landing {
  stats: { jobs: number; companies: number; professionals: number; applications: number };
  featured_companies: (Company & { open_jobs: number })[];
  trending_categories: { name: string; jobs: number }[];
  latest_jobs: Job[];
  sample_data_notice: string;
}

export default function LandingPage() {
  const nav = useNavigate();
  const [q, setQ] = useState("");
  const d = useQuery({ queryKey: ["landing"], queryFn: async () => (await api.get<Landing>("/public/landing")).data });
  const go = (e: FormEvent) => { e.preventDefault(); nav(`/login?next=${encodeURIComponent("/jobs?q=" + q)}`); };
  return (
    <div className="mx-auto max-w-[1180px] p-4 sm:p-6">
      <header className="flex items-center justify-between">
        <Logo />
        <nav aria-label="Account" className="flex items-center gap-2">
          <Link to="/login"><Button variant="white">Sign in</Button></Link>
          <Link to="/register"><Button>Join now</Button></Link>
        </nav>
      </header>

      <section className="px-1 pb-10 pt-16 text-center sm:pt-24">
        <Badge tone="dark" className="bg-black/80 px-3 py-1 text-[11px]"><Sparkles className="mr-1 h-3 w-3" /> AI-powered hiring, reviewed by humans</Badge>
        <h1 className="mx-auto mt-5 max-w-3xl text-4xl font-light leading-tight tracking-tight sm:text-6xl">Find work you love. Get hired fairly.</h1>
        <p className="mx-auto mt-4 max-w-xl text-sm text-neutral-700">Network with professionals, discover roles, see exactly how your resume matches, and take proctored assessments and AI interviews, all in one place.</p>
        <form onSubmit={go} role="search" className="mx-auto mt-8 flex max-w-2xl items-center gap-2 rounded-full bg-white p-2 shadow-card">
          <Search className="ml-3 h-4 w-4 shrink-0 text-neutral-400" aria-hidden />
          <input value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search jobs" placeholder="Job title, skill or keyword" className="min-w-0 flex-1 bg-transparent px-2 py-2 text-sm placeholder:text-neutral-400 focus:outline-none" />
          <Button type="submit">Search jobs</Button>
        </form>
      </section>

      {d.isError && <ErrorBox message={errMsg(d.error, "Could not load platform data")} onRetry={() => d.refetch()} />}

      <section aria-label="Platform statistics" className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {d.isLoading ? Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-24" />) : ([
          [Briefcase, "Open jobs", d.data?.stats.jobs], [Building2, "Companies", d.data?.stats.companies],
          [Users, "Professionals", d.data?.stats.professionals], [ShieldCheck, "Applications", d.data?.stats.applications]] as const).map(([Icon, l, v]) => (
          <Card key={l} className="flex items-center gap-4 p-5"><span className="flex h-11 w-11 items-center justify-center rounded-full bg-neutral-100"><Icon className="h-5 w-5" /></span>
            <div><p className="text-3xl font-light">{v}</p><p className="text-xs text-neutral-500">{l}</p></div></Card>))}
      </section>

      <section className="mt-12" aria-labelledby="trend"><h2 id="trend" className="mb-4 px-1 text-xl font-semibold">Trending job categories</h2>
        <div className="flex flex-wrap gap-2">{d.data?.trending_categories.map((c) => (
          <Link key={c.name} to={`/login?next=${encodeURIComponent("/jobs?q=" + c.name)}`} className="rounded-full bg-white px-5 py-2.5 text-sm shadow-card transition hover:bg-black hover:text-white">{c.name} <span className="ml-1 text-xs opacity-60">{c.jobs}</span></Link>))}</div></section>

      <section className="mt-12" aria-labelledby="feat"><h2 id="feat" className="mb-4 px-1 text-xl font-semibold">Featured companies</h2>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">{d.isLoading ? Array.from({ length: 8 }).map((_, i) => <Skeleton key={i} className="h-28" />) : d.data?.featured_companies.map((c) => (
          <Link key={c.id} to="/login"><Card className="h-full p-4 transition hover:-translate-y-0.5 hover:shadow-lg"><div className="flex items-center gap-3"><CompanyLogo name={c.name} color={c.logo_color} />
            <div className="min-w-0"><p className="truncate text-sm font-semibold">{c.name}</p><p className="text-[11px] text-neutral-500">{c.industry}</p></div></div>
            <div className="mt-3 flex items-center justify-between text-[11px] text-neutral-600"><span>{c.open_jobs} open roles</span>{c.is_sample && <Badge tone="amber">Sample</Badge>}</div></Card></Link>))}</div></section>

      <section className="mt-12" aria-labelledby="latest"><div className="mb-4 flex items-end justify-between px-1"><h2 id="latest" className="text-xl font-semibold">Latest job postings</h2>
        <Link to="/login" className="flex items-center gap-1 text-sm font-medium hover:underline">Browse all <ArrowRight className="h-4 w-4" /></Link></div>
        <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">{d.isLoading ? Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-32" />) : d.data?.latest_jobs.map((j) => (
          <Link key={j.id} to="/login"><Card className="h-full p-4 transition hover:-translate-y-0.5 hover:shadow-lg"><div className="flex items-center gap-3"><CompanyLogo name={j.company.name} color={j.company.logo_color} size={38} />
            <div className="min-w-0"><p className="truncate font-semibold">{j.title}</p><p className="truncate text-xs text-neutral-500">{j.company.name} · {j.location}</p></div></div>
            <div className="mt-3 flex flex-wrap items-center gap-2"><Badge>{label(j.work_mode)}</Badge><Badge>{label(j.employment_type)}</Badge><span className="text-xs font-semibold">{fmtSalary(j.salary_min, j.salary_max, j.salary_currency)}</span></div></Card></Link>))}</div></section>

      <section className="mt-12 rounded-3xl bg-neutral-900 p-8 text-center text-white"><h2 className="text-2xl font-light">Ready to take the next step?</h2>
        <p className="mx-auto mt-2 max-w-md text-sm text-white/70">Candidates build a profile and apply in minutes. Recruiters publish roles and review explainable ATS scores.</p>
        <div className="mt-5 flex justify-center gap-3"><Link to="/register"><Button variant="white">Create free account</Button></Link><Link to="/login"><Button variant="ghost" className="text-white hover:bg-white/10">Sign in</Button></Link></div></section>
      <p className="mt-8 pb-6 text-center text-xs text-neutral-600">{d.data?.sample_data_notice ?? "Demo companies and jobs are sample data, not real vacancies."}</p>
    </div>
  );
}
