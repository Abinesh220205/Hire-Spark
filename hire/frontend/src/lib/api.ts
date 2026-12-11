import axios, { AxiosError, InternalAxiosRequestConfig } from "axios";

export const API_URL = import.meta.env.VITE_API_URL || "/api";
export const api = axios.create({ baseURL: API_URL });

const store = {
  get access() { try { return localStorage.getItem("hc_access"); } catch { return null; } },
  get refresh() { try { return localStorage.getItem("hc_refresh"); } catch { return null; } },
  set(a: string, r: string) { try { localStorage.setItem("hc_access", a); localStorage.setItem("hc_refresh", r); } catch { /* private mode */ } },
  clear() { try { localStorage.removeItem("hc_access"); localStorage.removeItem("hc_refresh"); } catch { /* ignore */ } },
};
export const tokens = store;

/** Image paths from the API are relative (/files/images/..); make them loadable from the browser. */
export const assetUrl = (p?: string | null) => (!p ? undefined : p.startsWith("http") ? p : `${API_URL}${p}`);

api.interceptors.request.use((cfg) => {
  if (store.access) cfg.headers.Authorization = `Bearer ${store.access}`;
  return cfg;
});

let refreshing: Promise<string | null> | null = null;
async function doRefresh(): Promise<string | null> {
  if (!store.refresh) return null;
  try {
    const { data } = await axios.post(`${API_URL}/auth/refresh`, { refresh_token: store.refresh });
    store.set(data.access_token, data.refresh_token);
    return data.access_token;
  } catch {
    store.clear();
    return null;
  }
}

api.interceptors.response.use(
  (r) => r,
  async (err: AxiosError) => {
    const cfg = err.config as (InternalAxiosRequestConfig & { _retried?: boolean }) | undefined;
    if (err.response?.status === 401 && cfg && !cfg._retried && !cfg.url?.startsWith("/auth/")) {
      cfg._retried = true;
      refreshing = refreshing ?? doRefresh().finally(() => { refreshing = null; });
      const token = await refreshing;
      if (token) { cfg.headers.Authorization = `Bearer ${token}`; return api(cfg); }
      window.dispatchEvent(new Event("hc-logout"));
    }
    return Promise.reject(err);
  },
);

export function errMsg(e: unknown, fallback = "Something went wrong"): string {
  const d = (e as AxiosError<{ detail?: unknown }>)?.response?.data?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d)) return d.map((x: { msg?: string }) => x.msg).filter(Boolean).join(", ");
  if (d && typeof d === "object" && "message" in d) return String((d as { message: string }).message);
  return fallback;
}

/* ---------- types ---------- */
export type Role = "job_seeker" | "recruiter" | "admin";
export interface Me { avatar_url?: string | null; cover_url?: string | null; id: number; email: string; full_name: string; role: Role; headline?: string; about?: string; location?: string;
  skills: string[]; connections: number; education: any[]; experience: any[]; projects: any[]; certifications: any[]; featured_items?: any[]; services?: any[];
  resumes: { id: number; filename: string; created_at: string; skills: string[] }[]; portfolio_url?: string; github_url?: string; linkedin_url?: string;
  open_to_work?: boolean; accent?: string | null; languages?: string[]; phone?: string | null; followers?: number; following?: number | boolean; featured?: boolean; member_since?: string;
  strength?: { percent: number; todo: string[] }; company?: any; connection_status?: string; is_me?: boolean; limited?: boolean; mutual_connections?: number; show_followers?: boolean }
export interface Company { id: number; name: string; industry?: string; description?: string; website?: string; location?: string;
  employee_count?: string; culture?: string; logo_color?: string; is_verified: boolean; is_sample: boolean }
export interface Job { id: number; title: string; description: string; location: string; work_mode: string; employment_type: string;
  experience_level: string; min_experience_years: number; salary_min?: number; salary_max?: number; salary_currency: string;
  role_track: string; is_sample: boolean; created_at: string; company: Company; skills: string[]; saved: boolean; applicants: number;
  vacancies: number; vacancies_left: number; apply_start?: string; apply_deadline?: string; apply_status: "open" | "upcoming" | "expired"; interview_mode: "online" | "onsite" | "both" }
export interface Ats { overall: number; skills_match: number; experience_match: number; education_match: number;
  matching_skills: string[]; missing_skills: string[]; verdict: string; explanation: string[] }
export interface Application { id: number; job_id: number; stage: string; stage_label: string; ats_score?: number; ats_result?: Ats;
  recruiter_feedback?: string; created_at: string; updated_at: string; job: Job;
  history: { stage: string; label: string; note?: string; at: string }[]; candidate?: { id: number; full_name: string; email: string } }

export const STAGES = ["submitted", "resume_screening", "aptitude", "technical", "ai_interview", "offer", "selected"] as const;
export const STAGE_LABEL: Record<string, string> = {
  submitted: "Application Submitted", resume_screening: "Resume Screening", aptitude: "Aptitude Assessment",
  technical: "Technical Assessment", ai_interview: "AI Technical Interview", offer: "Offer Released", selected: "Selected", rejected: "Rejected",
};

export const INTERVIEW_LABEL: Record<string, string> = { online: "Online interview (AI + video)", onsite: "Onsite interview", both: "Online or onsite interview" };
