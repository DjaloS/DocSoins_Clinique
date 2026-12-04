import { useEffect } from "react";
import { toast } from "sonner";
import api, { formatApiErrorDetail, isNetworkError } from "@/lib/api";
import { enqueue } from "@/lib/offlineQueue";
import { formatGNF, METHOD_LABELS } from "@/lib/format";
import { pill, inp, Lbl } from "@/components/consult/ConsultLayout";

export const EMPTY_PAY = { method: "CASH", mode: "full", received: "", active: ["CASH"] };
const QUICK = [30000, 50000, 100000];
const digits = (s) => String(s || "").replace(/\D/g, "");
const big = (on, wide) => `min-h-[48px] px-3 rounded-xl border-[1.5px] text-[14px] font-semibold transition-colors ${wide ? "col-span-2 md:col-span-1" : ""} ${on ? "bg-[#E8EEF9] border-[#1F5FD1] text-[#0B3A5C]" : "bg-white border-[#DCE4EE] text-[#0B3A5C] hover:border-[#7FA6F0]"}`;
const grouped = (s) => (digits(s) ? new Intl.NumberFormat("fr-FR").format(Number(digits(s))).replace(/\u202f|\u00a0/g, " ") : "");

export const payCheck = (pay, amount) => {
  if (pay.mode === "later") return null;
  const received = Number(digits(pay.received));
  if (pay.mode === "partial" && !(received > 0 && received < amount)) return "Indiquez le montant reçu, inférieur au montant de la consultation";
  if (pay.mode === "full" && pay.method === "CASH" && received < amount) return "Le montant reçu est inférieur au montant de la consultation";
  return null;
};

// Encaissement en fin de consultation. Renvoie la facture (ou { offline }) si payé, null si refusé.
export const payConsult = async ({ pay, amount, doctorId, userId, appt, patientId, patientName }) => {
  const err = payCheck(pay, amount);
  if (err) { toast.error(err); return null; }
  const received = Number(digits(pay.received));
  const cash = pay.method === "CASH";
  const payload = { doctor_id: doctorId, amount_gnf: amount, amount_received_gnf: pay.mode === "partial" || cash ? received : amount, method: pay.method,
    partial: pay.mode === "partial", patient_name: patientName || "Patient", patient_id: patientId, appointment_id: appt?.id || null, client_ref: crypto.randomUUID() };
  try {
    if (!navigator.onLine) throw Object.assign(new Error("offline"), { offline: true });
    const { data } = await api.post("/billing/cash", payload);
    return data;
  } catch (e) {
    if (e.offline || isNetworkError(e)) { await enqueue("cash", userId, payload); toast.success("Hors ligne : encaissement en attente d'envoi"); return { ...payload, offline: true, change_gnf: Math.max(payload.amount_received_gnf - amount, 0) }; }
    toast.error(formatApiErrorDetail(e.response?.data?.detail)); return null;
  }
};

export const ConsultPay = ({ pay, setPay, amount, paid, doctorId, children }) => {
  useEffect(() => { if (doctorId) api.get(`/billing/methods/${doctorId}`).then(({ data }) => setPay((p) => ({ ...p, active: data.active, method: data.active.includes(p.method) ? p.method : data.active[0] }))).catch(() => {}); }, [doctorId]); // eslint-disable-line react-hooks/exhaustive-deps
  const set = (p) => setPay((x) => ({ ...x, ...p }));
  const received = Number(digits(pay.received));
  const showReceived = pay.mode === "partial" || (pay.mode === "full" && pay.method === "CASH");
  const diff = received - amount;
  return (
    <div className="flex flex-col gap-4" data-testid="consult-pay">
      <div className="flex flex-wrap items-center gap-3">
        <p className="text-[30px] font-bold leading-tight" data-testid="consult-pay-amount">{formatGNF(amount)}</p>
        <span className={`inline-flex rounded-full text-[12.5px] font-semibold px-2.5 py-1 ${paid ? "bg-[#E8EEF9] text-[#1A52B8]" : "bg-[#FFF4DC] text-[#6E5110]"}`} data-testid="consult-pay-state">{paid ? "Réglé" : "À encaisser"}</span>
      </div>
      {!paid && <>
        <div><Lbl>Moyen de paiement</Lbl>
          <div className="grid grid-cols-2 md:grid-cols-3 gap-2">{pay.active.map((m, i) => <button key={m} type="button" onClick={() => set({ method: m })} className={big(pay.method === m, i === 2 && pay.active.length === 3)} data-testid={`consult-pay-method-${m}`}>{METHOD_LABELS[m] || m}</button>)}</div></div>
        <div><Lbl>Règlement</Lbl>
          <div className="grid grid-cols-2 md:grid-cols-3 gap-2">{[["full", "Payé en totalité"], ["partial", "Paiement partiel"], ["later", "Paiera plus tard"]].map(([k, l], i) => <button key={k} type="button" onClick={() => set({ mode: k })} className={big(pay.mode === k, i === 2)} data-testid={`consult-pay-mode-${k}`}>{l}</button>)}</div></div>
        {showReceived && <>
          <div className="flex flex-col gap-2">
            <label className="text-[13px] font-semibold max-w-[260px]">Montant reçu<input className={`${inp} mt-1.5 font-semibold`} inputMode="numeric" placeholder="Ex. 50 000" value={grouped(pay.received)} onChange={(e) => set({ received: digits(e.target.value) })} data-testid="consult-pay-received" /></label>
            <div className="flex flex-wrap gap-1.5">{QUICK.map((q) => <button key={q} type="button" onClick={() => set({ received: String(q) })} className={`${pill(received === q)} !min-h-[34px] !px-3 !text-[12.5px]`} data-testid={`consult-pay-quick-${q}`}>{grouped(q)}</button>)}</div>
          </div>
          {received > 0 && pay.mode === "full" && diff < 0 && <div className="rounded-xl px-4 py-3 bg-[#FFF4DC] text-[#6E5110] text-sm" role="alert" data-testid="consult-pay-short">Le montant reçu est inférieur au montant de la consultation.{" "}
            <button type="button" onClick={() => set({ mode: "partial" })} className="font-semibold text-[#1F5FD1] underline" data-testid="consult-pay-to-partial">Passer en paiement partiel</button></div>}
          {received > 0 && (pay.mode === "partial" || diff >= 0) && <div className={`rounded-xl px-4 py-3 text-sm font-semibold ${diff >= 0 ? "bg-[#F4F8FF]" : "bg-[#FFF4DC]"}`} data-testid="consult-pay-change">
            {diff >= 0 ? "Monnaie à rendre : " : "Reste à payer : "}<span className={diff >= 0 ? "text-[#1F5FD1]" : ""}>{formatGNF(Math.abs(diff))}</span></div>}
        </>}
      </>}
      {children}
    </div>
  );
};
