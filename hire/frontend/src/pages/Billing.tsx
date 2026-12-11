import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BadgeCheck, Check, CreditCard, Download, FlaskConical, Lock, ShieldCheck } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Badge, Button, Card, Empty, ErrorBox, Modal, Skeleton, cn, fmtDate } from "@/components/ui";
import { api, errMsg } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { download, rupees } from "@/lib/format";

declare global { interface Window { Razorpay?: any } }
const loadRazorpay = () => new Promise<boolean>((res) => {
  if (window.Razorpay) return res(true);
  const s = document.createElement("script"); s.src = "https://checkout.razorpay.com/v1/checkout.js"; s.onload = () => res(true); s.onerror = () => res(false); document.body.appendChild(s);
});

/** Starts checkout for any product code (or "course:<id>"). Shared by Billing, Courses, Career and Resume pages. */
export function usePurchase(onPaid?: () => void) {
  const qc = useQueryClient();
  const [order, setOrder] = useState<any>(null);
  const [err, setErr] = useState("");
  const [congrats, setCongrats] = useState<{ title: string; headline: string; message: string } | null>(null);
  const finish = (paid?: any) => { setOrder(null); if (paid?.congrats) setCongrats(paid.congrats); ["billing", "entitlements", "orders", "courses", "career", "resumes", "profile-views", "me"].forEach((k) => qc.invalidateQueries({ queryKey: [k] })); onPaid?.(); };
  const start = useMutation({
    mutationFn: async (code: string) => (await api.post("/billing/checkout", { product_code: code })).data,
    onSuccess: async (o) => {
      setErr("");
      if (o.free) return finish(o);
      if (o.test_mode) return setOrder(o);
      if (!(await loadRazorpay())) return setErr("Could not load the payment window. Check your connection.");
      new window.Razorpay({ key: o.key_id, amount: o.amount_paise, currency: o.currency, name: "Hire Spark", description: o.title, order_id: o.gateway_order_id, prefill: { name: o.buyer.name, email: o.buyer.email },
        theme: { color: "#111827" }, handler: async (r: any) => { try { finish((await api.post(`/billing/orders/${o.id}/verify`, r)).data); } catch (e) { setErr(errMsg(e)); } } }).open();
    },
    onError: (e) => setErr(errMsg(e)),
  });
  const pay = useMutation({ mutationFn: (success: boolean) => api.post(`/billing/orders/${order.id}/test-pay`, { success }), onSuccess: (r) => (r.data.status === "paid" ? finish(r.data) : setErr("Payment declined (test)")), onError: (e) => setErr(errMsg(e)) });
  const modal = (<>
    <Modal open={!!congrats} onClose={() => setCongrats(null)} title="Purchase complete">
      {congrats && <div className="space-y-3 py-2 text-center"><div className="text-5xl" aria-hidden>🎉</div><h2 className="text-2xl font-semibold">{congrats.title}</h2><p className="font-medium">{congrats.headline}</p><p className="text-sm text-neutral-600">{congrats.message}</p>
        <p className="text-xs text-neutral-500">A receipt is available in Plans &amp; purchases.</p><Button className="w-full" onClick={() => setCongrats(null)}>Continue</Button></div>}
    </Modal>
    <Modal open={!!order} onClose={() => setOrder(null)} title="Complete payment">
      {order && <div className="space-y-4">
        <div className="flex items-start gap-2 rounded-2xl bg-amber-50 p-3 text-xs text-amber-900"><FlaskConical className="mt-0.5 h-4 w-4 shrink-0" /><span><b>Test mode.</b> No real money is charged. Add Razorpay keys on the server to accept live payments.</span></div>
        <div className="rounded-2xl bg-neutral-50 p-4"><p className="text-sm text-neutral-600">{order.title}</p><p className="mt-1 text-3xl font-semibold">{rupees(order.amount_paise)}</p><p className="text-xs text-neutral-500">Includes 18% GST</p></div>
        <Button className="w-full" loading={pay.isPending} onClick={() => pay.mutate(true)}><CreditCard className="h-4 w-4" /> Pay {rupees(order.amount_paise)}</Button>
        <Button className="w-full" variant="outline" onClick={() => pay.mutate(false)}>Simulate a failed payment</Button></div>}
    </Modal></>
  );
  return { buy: (code: string) => start.mutate(code), busy: start.isPending, err, modal };
}

export default function Billing() {
  const { me } = useAuth();
  const cat = useQuery({ queryKey: ["billing", "catalog"], queryFn: async () => (await api.get("/billing/catalog")).data });
  const ent = useQuery({ queryKey: ["entitlements"], queryFn: async () => (await api.get("/billing/entitlements")).data });
  const orders = useQuery({ queryKey: ["orders"], queryFn: async () => (await api.get<any[]>("/billing/orders")).data });
  const { buy, busy, err, modal } = usePurchase();
  const recruiter = me?.role === "recruiter";
  const jobs = ent.data?.company_jobs;
  return (
    <div className="mx-auto max-w-5xl space-y-6 pt-6">
      <div><h1 className="text-2xl font-semibold">{recruiter ? "Hiring plans" : "Plans & purchases"}</h1><p className="text-sm text-neutral-600">{recruiter ? "Pay monthly or yearly for your company to hire without limits." : "Boost your reach, see who viewed you and unlock career tools."}</p></div>
      {cat.data?.test_mode && <div className="flex items-center gap-2 rounded-2xl bg-amber-50 px-4 py-2.5 text-xs text-amber-900"><FlaskConical className="h-4 w-4" />Payments are in test mode: checkout is simulated and no money moves.</div>}
      {err && <ErrorBox message={err} />}
      {recruiter && jobs && <Card className="flex flex-wrap items-center gap-4 p-5"><ShieldCheck className="h-8 w-8 text-emerald-600" /><div className="flex-1"><p className="font-semibold">{jobs.has_plan ? "Your company has an active hiring plan" : "Free plan"}</p>
        <p className="text-sm text-neutral-600">{jobs.has_plan ? "Unlimited active jobs and full talent search." : `${jobs.active_jobs} of ${jobs.limit} free active jobs used. Talent search shows the first 5 results.`}</p></div></Card>}
      {cat.isLoading ? <Skeleton className="h-64" /> : cat.isError ? <ErrorBox message={errMsg(cat.error)} /> : (
        <div className={cn("grid gap-4", recruiter ? "md:grid-cols-2" : "sm:grid-cols-2 lg:grid-cols-3")}>
          {cat.data.products.map((p: any) => {
            const best = p.code === "hiring_yearly";
            return (
              <Card key={p.code} className={cn("flex flex-col p-6", best && "ring-2 ring-neutral-900")}>
                <div className="flex items-start justify-between gap-2"><h2 className="font-semibold">{p.name}</h2>{best && <Badge tone="dark" className="!bg-neutral-900">Best value</Badge>}{p.owned && <Badge tone="green"><BadgeCheck className="mr-1 h-3 w-3" />Active</Badge>}</div>
                <p className="mt-3"><span className="text-3xl font-semibold">{rupees(p.price_paise)}</span><span className="text-xs text-neutral-500">{p.interval === "month" ? " / month" : p.interval === "year" ? " / year" : p.price_paise ? " one-time" : ""}</span></p>
                <p className="mt-2 text-sm text-neutral-600">{p.description}</p>
                <ul className="my-4 flex-1 space-y-1.5 text-sm">{p.features.map((f: string) => <li key={f} className="flex gap-2"><Check className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />{f}</li>)}</ul>
                {p.owned && p.expires_at && <p className="mb-2 text-xs text-neutral-500">Active until {fmtDate(p.expires_at)}</p>}
                {p.owned && !p.expires_at && <p className="mb-2 text-xs text-neutral-500">Yours for life</p>}
                <Button variant={best ? "black" : "outline"} loading={busy} disabled={p.owned && !p.expires_at} onClick={() => buy(p.code)}>{p.owned ? (p.expires_at ? "Extend" : "Owned") : "Buy now"}</Button>
              </Card>);
          })}
        </div>)}
      {!recruiter && <p className="flex items-center gap-1.5 text-xs text-neutral-500"><Lock className="h-3 w-3" />Courses are priced individually in <Link to="/courses" className="underline">Courses</Link>.</p>}
      <Card className="p-6"><h2 className="mb-3 font-semibold">Payment history</h2>
        {orders.data?.length ? <div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead className="text-xs text-neutral-500"><tr><th className="py-2">Date</th><th>Item</th><th>Amount</th><th>Status</th><th /></tr></thead>
          <tbody>{orders.data.map((o) => (<tr key={o.id} className="border-t border-neutral-100"><td className="py-2.5">{fmtDate(o.paid_at ?? o.created_at)}</td><td>{o.title}</td><td>{rupees(o.amount_paise)}</td>
            <td><Badge tone={o.status === "paid" ? "green" : o.status === "failed" ? "red" : "gray"}>{o.status}</Badge></td>
            <td className="text-right">{o.status === "paid" && <button aria-label={`Receipt ${o.invoice_no}`} onClick={() => download(api, `/billing/orders/${o.id}/receipt.pdf`, `${o.invoice_no}.pdf`)} className="inline-flex items-center gap-1 rounded-full px-3 py-1 text-xs font-medium hover:bg-neutral-100"><Download className="h-3.5 w-3.5" />Receipt</button>}</td></tr>))}</tbody></table></div>
          : <Empty title="No payments yet" />}</Card>
      {modal}
    </div>
  );
}
