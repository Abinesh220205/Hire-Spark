import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Bookmark, CheckCircle2, ListChecks, Users } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { api, INTERVIEW_LABEL, Job } from "@/lib/api";
import { Badge, cn, fmtDate, fmtSalary, label } from "./ui";

/** Pick black or white text, whichever has the higher WCAG contrast against the logo colour. */
function readableOn(hex: string): string {
  const m = /^#?([0-9a-f]{6})$/i.exec(hex.trim());
  if (!m) return "#fff";
  const [r, g, b] = [0, 2, 4].map((i) => parseInt(m[1].slice(i, i + 2), 16) / 255).map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  const L = 0.2126 * r + 0.7152 * g + 0.0722 * b;
  return 1.05 / (L + 0.05) >= (L + 0.05) / 0.05 ? "#fff" : "#000";
}

export function CompanyLogo({ name, color, size = 44 }: { name: string; color?: string; size?: number }) {
  return (
    <div aria-hidden style={{ width: size, height: size, background: color || "#111", color: readableOn(color || "#111") }}
      className="flex shrink-0 items-center justify-center rounded-full text-sm font-bold">
      {name.split(" ").map((w) => w[0]).slice(0, 2).join("")}
    </div>
  );
}

export function JobCard({ job, active, onHover, onApply, match }: { job: Job; active?: boolean; onHover?: (id: number | null) => void; onApply?: (j: Job) => void; match?: number }) {
  const qc = useQueryClient();
  const nav = useNavigate();
  const save = useMutation({
    mutationFn: () => api.post(`/jobs/${job.id}/save`),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["jobs"] }); qc.invalidateQueries({ queryKey: ["recommended"] }); qc.invalidateQueries({ queryKey: ["saved"] }); qc.invalidateQueries({ queryKey: ["dashboard"] }); },
  });
  const dark = !!active;
  return (
    <article onMouseEnter={() => onHover?.(job.id)} onMouseLeave={() => onHover?.(null)} onFocus={() => onHover?.(job.id)} onBlur={() => onHover?.(null)}
      className={cn("flex flex-col justify-between rounded-3xl p-4 shadow-card transition-colors duration-300", dark ? "bg-neutral-900 text-white" : "bg-white text-neutral-900")}>
      <div>
        <div className="flex items-center justify-between">
          <CompanyLogo name={job.company.name} color={job.company.logo_color} />
          <div className="flex items-center gap-2">
            <span className={cn("rounded-full px-3 py-1 text-[10px] font-medium", dark ? "bg-white text-black" : "bg-neutral-100 text-neutral-600")}>{fmtDate(job.created_at)}</span>
            <button aria-label={job.saved ? "Remove from saved jobs" : "Save job"} aria-pressed={job.saved} onClick={() => save.mutate()}
              className={cn("flex h-9 w-9 items-center justify-center rounded-xl border transition", dark ? "border-white/20 bg-white text-black" : "border-neutral-200 hover:bg-neutral-50")}>
              <Bookmark className={cn("h-4 w-4", job.saved && "fill-current")} />
            </button>
          </div>
        </div>
        <div className="mt-4 flex items-center gap-1.5 text-xs font-medium">
          <span className="truncate">{job.company.name}</span>
          {job.company.is_verified ? <CheckCircle2 className="h-3.5 w-3.5 shrink-0 fill-emerald-500 text-white" aria-label="Verified company" /> : job.is_sample && <Badge tone={dark ? "dark" : "amber"}>Sample</Badge>}
        </div>
        <h3 className="mt-1 text-[17px] font-semibold leading-snug">{job.title}</h3>
        <p className={cn("mt-2 text-[11px]", dark ? "text-white/60" : "text-neutral-600")}>
          {[label(job.employment_type), label(job.work_mode), label(job.experience_level)].join("  ·  ")}
        </p>
        <p className={cn("mt-1 text-[11px]", dark ? "text-white/60" : "text-neutral-600")}>{job.location}</p>
        <p className="mt-2 text-sm font-semibold">{fmtSalary(job.salary_min, job.salary_max, job.salary_currency)}</p>
        <p className={cn("mt-1 text-[11px]", dark ? "text-white/60" : "text-neutral-600")}>{job.vacancies} vacanc{job.vacancies === 1 ? "y" : "ies"} · {INTERVIEW_LABEL[job.interview_mode]?.replace(" (AI + video)", "")}</p>
        {job.apply_status === "expired" ? <Badge tone={dark ? "dark" : "red"} className="mt-2">Expired{job.apply_deadline ? ` · closed ${fmtDate(job.apply_deadline)}` : ""}</Badge>
          : job.apply_status === "upcoming" ? <Badge tone={dark ? "dark" : "amber"} className="mt-2">Opens {fmtDate(job.apply_start!)}</Badge>
          : job.apply_deadline && <p className={cn("mt-1 text-[11px] font-medium", dark ? "text-white" : "text-neutral-800")}>Apply by {fmtDate(job.apply_deadline)}</p>}
        {match !== undefined && <Badge tone={dark ? "dark" : "green"} className="mt-2">{match}% skill match</Badge>}
      </div>
      <div className="mt-4 flex items-center justify-between">
        <div className={cn("flex items-center gap-4 text-xs", dark ? "text-white/80" : "text-neutral-600")}>
          <span className="flex items-center gap-1.5" title="Applicants"><Users className="h-3.5 w-3.5" />{job.applicants}</span>
          <span className="flex items-center gap-1.5" title="Required skills"><ListChecks className="h-3.5 w-3.5" />{job.skills.length}</span>
        </div>
        <button onClick={() => (onApply ? onApply(job) : nav(`/jobs/${job.id}`))}
          className={cn("rounded-full px-6 py-2 text-xs font-medium transition", dark ? "bg-white text-black hover:bg-neutral-200" : "bg-black text-white hover:bg-neutral-800")}>Details</button>
      </div>
    </article>
  );
}

export function JobCardSkeleton() {
  return <div className="h-[230px] animate-pulse rounded-3xl bg-white/80" aria-hidden />;
}
