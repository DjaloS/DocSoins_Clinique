import { useMemo, useState } from "react";
import { Loader2, X } from "lucide-react";
import { toast } from "sonner";
import { useAuth } from "@/context/AuthContext";
import { formatGNF, METHOD_LABELS, titleName } from "@/lib/format";
import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet";
import { ReceiptDialog, toCashRow } from "@/components/CashDesk";
import { ConsultPay, payConsult, EMPTY_PAY } from "@/components/consult/ConsultPay";

const initials = (n) => titleName(n || "?").split(/\s+/).slice(0, 2).map((w) => w[0]?.toUpperCase()).join("");
const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const dayLabel = (d) => { const t = new Date(); const y = new Date(); y.setDate(t.getDate() - 1); return d === iso(t) ? "Aujourd'hui" : d === iso(y) ? "Hier" : `${d.slice(8, 10)}/${d.slice(5, 7)}`; };
const yellow = "bg-[#FFF4DC] text-[#6E5110]";
const lastMethod = (r, invoices) => invoices.filter((i) => i.appointment_id === r.id && i.status === "SUCCESSFUL").map((i) => i.method).pop();

const PayPanel = ({ row, doctorId, onClose, onPaid }) => {
  const { user } = useAuth();
  const [pay, setPay] = useState(EMPTY_PAY);
  const [busy, setBusy] = useState(false);
  const save = async () => {
    if (pay.mode === "later") { toast.info(`Paiement de ${titleName(row.name)} reporté`); onClose(); return; }
    setBusy(true);
    const res = await payConsult({ pay, amount: row.due, doctorId, userId: user.id, appt: { id: row.id }, patientId: row.patient_id, patientName: row.name });
    setBusy(false);
    if (res) { toast.success(`Paiement enregistré, reçu créé pour ${titleName(row.name)}`); onPaid(); }
  };
  return (
    <Sheet open onOpenChange={(o) => !o && onClose()}>
      <SheetContent side="right" className="w-full sm:max-w-[480px] p-0 flex flex-col [&>button]:hidden text-[#0B3A5C]" data-testid="cash-pay-panel">
        <div className="flex items-center justify-between px-5 py-4 border-b border-[#E3E9F0]"><SheetTitle className="text-[#0B3A5C]">Encaisser {titleName(row.name)}</SheetTitle>
          <button type="button" onClick={onClose} aria-label="Fermer" className="w-10 h-10 rounded-lg flex items-center justify-center" data-testid="cash-pay-close"><X className="w-5 h-5" /></button></div>
        <div className="flex-1 overflow-y-auto p-5"><ConsultPay pay={pay} setPay={setPay} amount={row.due} paid={false} doctorId={doctorId} /></div>
        <div className="p-5 border-t border-[#E3E9F0]">
          <button type="button" onClick={save} disabled={busy} className="w-full min-h-[48px] rounded-xl bg-[#1F5FD1] text-white font-semibold inline-flex items-center justify-center gap-2" data-testid="cash-pay-save">{busy && <Loader2 className="w-4 h-4 animate-spin" />}Enregistrer le paiement</button>
        </div>
      </SheetContent>
    </Sheet>
  );
};

const Kpi = ({ label, value, sub, color, testId }) => (
  <div className="p-5 min-w-0" data-testid={testId}>
    <p className="text-[13px] text-[#5B6E85]">{label}</p>
    <p className={`text-[26px] font-semibold leading-tight mt-1 ${color}`}>{formatGNF(value)}</p>
    <p className="text-[12.5px] text-[#5B6E85] mt-0.5">{sub}</p>
  </div>
);

const Row = ({ r, label, onPay, onReceipt, onView }) => (
  <div className="grid grid-cols-[36px_1fr_auto] sm:grid-cols-[36px_1fr_auto_auto_auto] items-center gap-x-3 gap-y-2 px-5 py-3.5 text-[#0B3A5C]" data-testid={`cash-row-${r.id}`}>
    <span className="w-9 h-9 rounded-full bg-[#E8EEF9] text-[#1F5FD1] text-xs font-semibold flex items-center justify-center">{initials(r.name)}</span>
    <span className="min-w-0"><b className="text-sm font-semibold">{titleName(r.name)}</b><br /><span className="text-[12.5px] text-[#5B6E85]">{r.sub}</span></span>
    <b className="text-sm font-semibold col-start-2 row-start-2 sm:col-start-auto sm:row-start-auto justify-self-start sm:justify-self-end" data-testid={`cash-amount-${r.id}`}>{r.st === "PARTIAL" ? `Reste ${formatGNF(r.due)}` : formatGNF(r.fee)}</b>
    <span className={`justify-self-end text-[12px] font-semibold rounded-full px-2.5 py-1 row-start-2 col-start-3 sm:row-start-auto sm:col-start-auto ${r.st === "PAID" ? "bg-[#E8EEF9] text-[#1A52B8]" : yellow}`} data-testid={`cash-status-${r.id}`}>{label}</span>
    {r.st === "PAID"
      ? <span className="col-span-3 sm:col-span-1 justify-self-end flex gap-3">{onView && <button type="button" onClick={onView} className="text-sm font-semibold text-[#1F5FD1] min-h-[40px]" data-testid={`cash-view-consult-${r.id}`}>Voir la consultation</button>}
        <button type="button" onClick={onReceipt} className="text-sm font-semibold text-[#1F5FD1] min-h-[40px]" data-testid={`cash-receipt-${r.id}`}>Voir le reçu</button></span>
      : <button type="button" onClick={onPay} className="col-span-3 sm:col-span-1 w-full sm:w-auto min-h-[44px] px-4 rounded-xl bg-[#1F5FD1] text-white text-sm font-semibold" data-testid={`cash-pay-${r.id}`}>Encaisser</button>}
  </div>
);

// Caisse (lot 6) : 3 chiffres, filtres, une ligne par consultation ; aucun contenu médical.
export const CashBoard = ({ appts, invoices, doctorId, onChanged, inConsult = [], onConsult }) => {
  const today = iso(new Date());
  const [filter, setFilter] = useState("ALL");
  const [row, setRow] = useState(null);
  const [receipt, setReceipt] = useState(null);
  const rows = useMemo(() => appts.filter((a) => a.status !== "CANCELLED" && a.payment_status !== "FREE" && (a.fee_gnf || 0) > 0 && (a.status === "COMPLETED" || a.date === today))
    .map((a) => { const r = { ...toCashRow(a, invoices), date: a.date, appt: a }; const cons = r.st !== "PAID" && a.status !== "COMPLETED" && inConsult.includes(a.patient_id);
      return { ...r, cons, sub: `${dayLabel(a.date)}, ${r.time}${cons ? ", en consultation" : r.st === "PARTIAL" ? ", paiement partiel" : ""}` }; })
    .sort((x, y) => (y.date + (y.appt.start_time || "")).localeCompare(x.date + (x.appt.start_time || ""))), [appts, invoices, inConsult, today]);
  const ids = new Set(rows.map((r) => r.id));
  const paidToday = invoices.filter((i) => i.status === "SUCCESSFUL" && i.date === today && ids.has(i.appointment_id));
  const cashed = rows.reduce((t, r) => t + (r.date === today ? r.fee - r.due : Math.min(r.fee, paidToday.filter((i) => i.appointment_id === r.id).reduce((s, i) => s + i.amount_gnf, 0))), 0);
  const due = rows.filter((r) => r.due > 0);
  const billed = rows.filter((r) => r.date === today);
  const shown = rows.filter((r) => filter === "ALL" || (filter === "DUE" ? r.st !== "PAID" : r.st === "PAID"));
  const label = (r) => { if (r.st !== "PAID") return r.st === "PARTIAL" ? "Partiel" : "À encaisser"; const m = lastMethod(r, invoices); return m ? `Réglé, ${m === "CASH" ? "espèces" : METHOD_LABELS[m] || m}` : "Réglé"; };
  const s = (n, w) => `${n} ${w}${n > 1 ? "s" : ""}`;
  return (
    <div data-testid="cash-desk">
      <div className="grid sm:grid-cols-3 divide-y sm:divide-y-0 sm:divide-x divide-[#EEF2F6] bg-white rounded-2xl border border-[#E3E9F0] mb-4" data-testid="cash-kpis">
        <Kpi label="Encaissé aujourd'hui" value={cashed} sub={s(paidToday.length, "paiement")} color="text-[#1F5FD1]" testId="kpi-cashed" />
        <Kpi label="Reste à encaisser" value={due.reduce((t, r) => t + r.due, 0)} sub={s(due.length, "consultation")} color="text-[#8A5A00]" testId="kpi-due" />
        <Kpi label="Facturé aujourd'hui" value={billed.reduce((t, r) => t + r.fee, 0)} sub={`${s(billed.length, "consultation")} aujourd'hui`} color="text-[#0B3A5C]" testId="kpi-billed" />
      </div>
      <div className="flex gap-2 mb-3" data-testid="cash-filters">{[["ALL", "Tous"], ["DUE", "À encaisser"], ["PAID", "Réglés"]].map(([k, l]) => (
        <button key={k} type="button" onClick={() => setFilter(k)} className={`min-h-[40px] px-4 rounded-full text-sm font-semibold ${filter === k ? "bg-[#0B3A5C] text-white" : "bg-white border border-[#E3E9F0] text-[#0B3A5C]"}`} data-testid={`cash-filter-${k}`}>{l}</button>))}</div>
      <div className="bg-white rounded-2xl border border-[#E3E9F0] divide-y divide-[#EEF2F6]" data-testid="cash-list">
        {shown.length === 0 && <p className="p-5 text-sm text-[#5B6E85]" data-testid="cash-empty">Aucun paiement pour le moment. Les consultations terminées apparaissent ici.</p>}
        {shown.map((r) => <Row key={r.id} r={r} label={label(r)} onReceipt={() => setReceipt(r)} onView={onConsult && r.appt.status === "COMPLETED" ? () => onConsult(r.appt) : null} onPay={() => (r.cons && onConsult ? onConsult(r.appt) : setRow(r))} />)}
      </div>
      {row && <PayPanel row={row} doctorId={doctorId} onClose={() => setRow(null)} onPaid={() => { setRow(null); onChanged(); }} />}
      {receipt && <ReceiptDialog row={receipt} invoices={invoices} onClose={() => setReceipt(null)} />}
    </div>
  );
};
