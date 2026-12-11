import clsx from "clsx";
import { Inbox, Loader2, X } from "lucide-react";
import { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode, SelectHTMLAttributes, forwardRef, useEffect } from "react";
import { createPortal } from "react-dom";
import { twMerge } from "tailwind-merge";
import { assetUrl } from "@/lib/api";

export const cn = (...a: Parameters<typeof clsx>) => twMerge(clsx(...a));

type BtnProps = ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "black" | "white" | "ghost" | "outline" | "danger" | "brand"; size?: "sm" | "md"; loading?: boolean };
export function Button({ variant = "black", size = "md", loading, className, children, disabled, ...p }: BtnProps) {
  const v = {
    black: "bg-black text-white hover:bg-neutral-800",
    white: "bg-white text-black hover:bg-neutral-100",
    ghost: "bg-transparent text-neutral-700 hover:bg-black/5",
    outline: "border border-neutral-300 bg-white text-neutral-900 hover:bg-neutral-50",
    danger: "bg-red-600 text-white hover:bg-red-700",
    brand: "bg-brand text-white hover:bg-blue-700",
  }[variant];
  return (
    <button {...p} disabled={disabled || loading}
      className={cn("inline-flex items-center justify-center gap-2 rounded-full font-medium transition disabled:opacity-50 disabled:cursor-not-allowed",
        size === "sm" ? "px-4 py-1.5 text-xs" : "px-5 py-2.5 text-sm", v, className)}>
      {loading && <Loader2 className="h-4 w-4 animate-spin" aria-hidden />}
      {children}
    </button>
  );
}

export const Card = ({ className, children, ...p }: { className?: string; children: ReactNode } & React.HTMLAttributes<HTMLDivElement>) => (
  <div {...p} className={cn("rounded-3xl bg-white p-5 shadow-card", className)}>{children}</div>
);

export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement> & { label?: string }>(({ label, className, id, ...p }, ref) => {
  const _id = id || p.name || label;
  return (
    <label className="block text-left" htmlFor={_id}>
      {label && <span className="mb-1.5 block text-xs font-semibold text-neutral-800">{label}</span>}
      <input ref={ref} id={_id} {...p} className={cn("w-full rounded-xl border border-transparent bg-neutral-100 px-3.5 py-2.5 text-sm placeholder:text-neutral-400 focus:border-neutral-300 focus:bg-white", className)} />
    </label>
  );
});

export const Select = ({ label, className, children, ...p }: SelectHTMLAttributes<HTMLSelectElement> & { label?: string }) => (
  <label className="block text-left">
    {label && <span className="mb-1.5 block text-xs font-semibold text-neutral-800">{label}</span>}
    <select {...p} className={cn("w-full appearance-none rounded-xl border border-transparent bg-neutral-100 px-3.5 py-2.5 text-sm text-neutral-700 focus:border-neutral-300 focus:bg-white", className)}>{children}</select>
  </label>
);

export const Badge = ({ children, tone = "gray", className }: { children: ReactNode; tone?: "gray" | "green" | "blue" | "red" | "amber" | "dark"; className?: string }) => (
  <span className={cn("inline-flex items-center rounded-full px-2.5 py-0.5 text-[11px] font-medium",
    { gray: "bg-neutral-100 text-neutral-700", green: "bg-emerald-100 text-emerald-700", blue: "bg-blue-100 text-blue-700",
      red: "bg-red-100 text-red-700", amber: "bg-amber-100 text-amber-800", dark: "bg-white/15 text-white" }[tone], className)}>{children}</span>
);

export const Skeleton = ({ className }: { className?: string }) => <div className={cn("skeleton", className)} aria-hidden />;

export function Empty({ title, hint, action }: { title: string; hint?: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 rounded-3xl bg-white/70 px-6 py-14 text-center">
      <Inbox className="h-8 w-8 text-neutral-400" aria-hidden />
      <p className="font-semibold">{title}</p>
      {hint && <p className="max-w-sm text-sm text-neutral-500">{hint}</p>}
      {action}
    </div>
  );
}

export function ErrorBox({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="rounded-2xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
      {message} {onRetry && <button onClick={onRetry} className="ml-2 font-semibold underline">Retry</button>}
    </div>
  );
}

export function Modal({ open, onClose, title, children, wide }: { open: boolean; onClose: () => void; title: string; children: ReactNode; wide?: boolean }) {
  useEffect(() => {
    if (!open) return;
    const h = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [open, onClose]);
  useEffect(() => {
    if (!open) return;
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => { document.body.style.overflow = prev; };
  }, [open]);
  if (!open) return null;
  // portal to <body> so the dialog is never trapped under a transformed/animated ancestor
  return createPortal(
    <div className="fixed inset-0 z-[100] flex items-center justify-center bg-black/40 p-4 backdrop-blur-sm" onMouseDown={onClose}>
      <div role="dialog" aria-modal="true" aria-label={title} onMouseDown={(e) => e.stopPropagation()}
        className={cn("max-h-[90vh] w-full animate-fadeIn overflow-y-auto rounded-3xl bg-white p-6 shadow-2xl", wide ? "max-w-2xl" : "max-w-lg")}>
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-lg font-semibold">{title}</h2>
          <button onClick={onClose} aria-label="Close" className="rounded-full p-1.5 hover:bg-neutral-100"><X className="h-4 w-4" /></button>
        </div>
        {children}
      </div>
    </div>,
    document.body,
  );
}

export function Meter({ label, value }: { label: string; value: number }) {
  return (
    <div>
      <div className="mb-1 flex justify-between text-xs"><span className="text-neutral-600">{label}</span><span className="font-semibold">{value}%</span></div>
      <div className="h-2 rounded-full bg-neutral-100" role="progressbar" aria-valuenow={value} aria-valuemin={0} aria-valuemax={100} aria-label={label}>
        <div className={cn("h-2 rounded-full transition-all", value >= 75 ? "bg-emerald-500" : value >= 50 ? "bg-amber-500" : "bg-red-500")} style={{ width: `${value}%` }} />
      </div>
    </div>
  );
}

export const fmtSalary = (min?: number, max?: number, cur = "INR") => {
  if (!min && !max) return "Not disclosed";
  const f = (n: number) => (cur === "INR" ? `₹${(n / 100000).toFixed(n % 100000 ? 1 : 0)}L` : `$${Math.round(n / 1000)}K`);
  return `${min ? f(min) : ""}${min && max ? " – " : ""}${max ? f(max) : ""}`;
};
export const fmtDate = (s: string) => new Date(s).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
export const label = (s: string) => s.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());

export function Avatar({ name, url, size = 40 }: { name: string; url?: string | null; size?: number }) {
  const src = assetUrl(url);
  return src ? (
    <img src={src} alt="" width={size} height={size} style={{ width: size, height: size }} className="shrink-0 rounded-full object-cover" loading="lazy" />
  ) : (
    <div aria-hidden style={{ width: size, height: size, fontSize: Math.max(10, size / 3.2) }} className="flex shrink-0 items-center justify-center rounded-full bg-neutral-800 font-semibold text-white">
      {name.split(" ").map((w) => w[0]).slice(0, 2).join("")}
    </div>
  );
}

export const MODE_LABEL: Record<string, string> = { ai: "AI interview", video: "Video call", onsite: "Onsite" };
