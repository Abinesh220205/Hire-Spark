export const rupees = (paise: number) => (paise === 0 ? "Free" : `₹${(paise / 100).toLocaleString("en-IN", { maximumFractionDigits: 2 })}`);
export const ago = (s: string) => {
  const d = (Date.now() - new Date(s.endsWith("Z") || /[+-]\d\d:\d\d$/.test(s) ? s : s + "Z").getTime()) / 1000;
  if (d < 60) return "just now";
  if (d < 3600) return `${Math.floor(d / 60)}m`;
  if (d < 86400) return `${Math.floor(d / 3600)}h`;
  if (d < 604800) return `${Math.floor(d / 86400)}d`;
  return new Date(s).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
};
export async function download(api: { get: (u: string, c: any) => Promise<{ data: Blob }> }, url: string, filename: string, params?: Record<string, unknown>) {
  const r = await api.get(url, { responseType: "blob", params });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(r.data); a.download = filename; a.click(); URL.revokeObjectURL(a.href);
}
