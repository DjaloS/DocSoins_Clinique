import { useEffect, useMemo, useState } from "react";
import { Loader2 } from "lucide-react";
import { toast } from "sonner";
import api, { formatApiErrorDetail, isNetworkError } from "@/lib/api";
import { enqueue, pendingFor, decryptRecord } from "@/lib/offlineQueue";
import { subscribe as onSync } from "@/lib/syncManager";
import { useAuth } from "@/context/AuthContext";
import { formatGNF, METHOD_LABELS, titleName, hFmt } from "@/lib/format";
import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { SendToPatientButton } from "@/components/SendToPatient";
import { frError, ErrBox } from "@/components/staff/SidePanel";

const initials = (n) => (n || "?").split(/\s+/).slice(0, 2).map((w) => w[0]?.toUpperCase()).join("");
const digits = (v) => String(v).replace(/\D/g, "");
const STATUS = { PAID: ["Réglé", "bg-[#E8EEF9] text-[#1F5FD1]"], PARTIAL: ["Partiel", "bg-[#FFF4DC] text-[#8A5A00]"], DUE: ["À encaisser", "bg-[#FDECEA] text-[#B42318]"] };

const printReceipt = (r) => {
  const w = window.open("", "_blank", "width=420,height=600");
  if (!w) return;
  w.document.write(`<html><head><title>Reçu ${r.reference}</title></head><body style="font-family:sans-serif;padding:24px;color:#0B3A5C">
    <h2 style="margin:0">Reçu de paiement</h2><p>${r.reference} · ${new Date().toLocaleString("fr-FR")}</p><hr/>
    <p>Patient : <b>${r.patient}</b></p><p>Moyen : ${r.method}</p><p>Montant : <b>${r.amount}</b></p><p>Reçu : ${r.received} · Rendu : ${r.change}</p>${r.note ? `<p>Référence : ${String(r.note).replace(/[<>&]/g, "")}</p>` : ""}
    <hr/><p style="font-size:12px">DocSoins enregistre l'encaissement déclaré ; aucun argent ne transite par DocSoins.</p></body></html>`);
  w.document.close(); w.focus(); w.print();
};

export const toCashRow = (a, invoices) => {
  const paid = invoices.filter((i) => i.appointment_id === a.id && i.status === "SUCCESSFUL").reduce((s, i) => s + i.amount_gnf, 0);
  const fee = a.fee_gnf || 0;
  const paidAll = a.payment_status === "PAID";
  const due = paidAll ? 0 : Math.max(fee - paid, 0);
  return { id: a.id, patient_id: a.patient_id, name: a.patient_name, time: hFmt(a.start_time), completed: a.status === "COMPLETED", fee, paid: paidAll ? Math.max(paid, fee) : paid, due, st: paidAll || due === 0 ? "PAID" : paid > 0 ? "PARTIAL" : "DUE" };
};

// Reçu d'un rendez-vous réglé, affiché dans l'application (imprimable).
export const ReceiptDialog = ({ row, invoices, onClose }) => {
  const invs = invoices.filter((i) => i.appointment_id === row.id && i.status === "SUCCESSFUL").sort((x, y) => String(x.created_at).localeCompare(String(y.created_at)));
  const inv = invs[invs.length - 1];
  const r = { reference: inv?.reference || "Aucune", patient: titleName(row.name), method: METHOD_LABELS[inv?.method] || "Non précisé", amount: formatGNF(row.fee), received: formatGNF(inv?.amount_received_gnf ?? row.paid), change: formatGNF(inv?.change_gnf || 0), note: inv?.note || "" };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-sm" data-testid="receipt-dialog">
        <DialogHeader><DialogTitle>Reçu de paiement</DialogTitle></DialogHeader>
        <dl className="text-sm space-y-1.5 text-[#0B3A5C]">
          {[["Référence", r.reference, "ref"], ["Patient", r.patient, "patient"], ["Rendez-vous", row.time, "time"], ["Moyen", r.method, "method"], ["Montant", r.amount, "amount"], ["Reçu", r.received, "received"], ["Rendu", r.change, "change"], ...(r.note ? [["Référence", r.note, "note"]] : [])].map(([l, v, k]) => (
            <div key={k} className="flex justify-between gap-3"><dt className="text-[#5B6B7A]">{l}</dt><dd className="font-semibold text-right" data-testid={`receipt-${k}`}>{v}</dd></div>))}
        </dl>
        {inv?.late_note && <p className="text-xs text-[#8A5A00]" data-testid="receipt-late">{inv.late_note}</p>}
        <button type="button" onClick={() => printReceipt(r)} className="w-full min-h-[48px] rounded-xl bg-[#1F5FD1] text-white font-semibold" data-testid="receipt-print">Imprimer le reçu</button>
        {row.completed && <SendToPatientButton appointmentId={row.id} label="Envoyer le reçu au patient" className="w-full" />}
      </DialogContent>
    </Dialog>
  );
};

// Panneau « Encaisser » (440 px) : reste à payer, moyens actifs, somme donnée, monnaie à rendre en très grand.
const ROUND = [10000, 20000, 50000, 100000, 200000, 500000, 1000000, 2000000];
const radio = (on) => `w-full flex items-center gap-2.5 min-h-[46px] px-3.5 rounded-xl border-[1.5px] text-[14px] font-semibold text-left transition-colors ${on ? "bg-[#E8EEF9] border-[#1F5FD1] text-[#0B3A5C]" : "bg-white border-[#DCE4EE] text-[#0B3A5C]"}`;
const Dot = ({ on }) => <span className={`w-4 h-4 rounded-full border-2 shrink-0 ${on ? "border-[#1F5FD1] bg-[radial-gradient(circle,#1F5FD1_45%,transparent_50%)]" : "border-[#9AA9BA]"}`} />;

// Panneau « Encaisser » commun (Accueil, Caisse, fiche administrative) : total ou partiel, monnaie, reçu.
export const EncaisserPanel = ({ row, doctorId, methods, onClose, onPaid }) => {
  const { user } = useAuth();
  const [method, setMethod] = useState(methods[0] || "CASH");
  const [mode, setMode] = useState("total");
  const [given, setGiven] = useState(String(row.due));
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [fail, setFail] = useState("");
  useEffect(() => { document.body.classList.add("panel-open"); return () => document.body.classList.remove("panel-open"); }, []);
  const recv = Number(given || 0);
  const amount = mode === "total" ? row.due : Math.min(recv, row.due);
  const short = mode === "total" && recv < row.due;
  const rest = Math.max(row.due - amount, 0);
  const change = Math.max(recv - amount, 0);
  const quick = [["Montant exact", row.due], ...ROUND.filter((v) => v > row.due).slice(0, 2).map((v) => [formatGNF(v).replace(" GNF", ""), v])];
  const confirm = async () => {
    if (short || amount <= 0) return;
    setBusy(true);
    const part = mode === "partial" && amount < row.due;
    const payload = { doctor_id: doctorId, amount_gnf: row.due, amount_received_gnf: part ? amount : recv, partial: part, method, patient_name: row.name,
      patient_id: row.patient_id, appointment_id: row.id, client_ref: crypto.randomUUID(), note: note.trim() || undefined };
    const rec = (ref) => ({ reference: ref, patient: titleName(row.name), method: METHOD_LABELS[method], amount: formatGNF(amount), received: formatGNF(recv), change: formatGNF(change), note: note.trim() });
    try {
      if (!navigator.onLine) throw Object.assign(new Error("offline"), { offline: true });
      const { data } = await api.post("/billing/cash", payload);
      printReceipt(rec(data.reference)); toast.success(rest ? `Paiement partiel enregistré. Reste à payer ${formatGNF(rest)}` : `Encaissé${change ? `. Monnaie à rendre ${formatGNF(change)}` : ""}`); onPaid();
    } catch (e) {
      if (e.offline || isNetworkError(e)) { await enqueue("cash", user.id, payload); printReceipt(rec("EN ATTENTE")); toast.success("Hors ligne : encaissement en attente d'envoi"); onPaid(); }
      else setFail(frError(e));
    } finally { setBusy(false); }
  };
  return (
    <Sheet open onOpenChange={(o) => !o && onClose()}>
      <SheetContent side="right" className="w-full sm:max-w-[440px] p-0 flex flex-col [&>button]:hidden text-[#0B3A5C]" data-testid="encaisser-panel">
        <div className="flex items-start justify-between px-5 pt-5 pb-3"><div><SheetTitle className="text-[#0B3A5C] text-xl">Encaisser</SheetTitle>
          <p className="text-[13px] text-[#5B6E85]" data-testid="encaisser-who">{titleName(row.name)}, consultation de {row.time}</p></div>
          <button type="button" onClick={onClose} className="text-[13.5px] font-semibold text-[#5B6E85] min-h-[36px]" data-testid="encaisser-close">Fermer</button></div>
        <div className="flex-1 overflow-y-auto px-5 pb-5 space-y-4">
          <p className="rounded-xl bg-[#FFF4DC] px-4 py-3 font-semibold text-[#5C4510]" data-testid="encaisser-due">Solde à régler : {formatGNF(row.due)}</p>
          <div><p className="text-sm font-semibold mb-2">Moyen de paiement</p>
            <div className="space-y-2">{methods.map((m) => <button key={m} type="button" onClick={() => setMethod(m)} className={radio(method === m)} data-testid={`encaisser-method-${m}`}><Dot on={method === m} />{METHOD_LABELS[m]}</button>)}</div></div>
          <div><p className="text-sm font-semibold mb-2">Règlement</p>
            <div className="grid grid-cols-2 gap-2">{[["total", "Total"], ["partial", "Partiel"]].map(([k, l]) => <button key={k} type="button" onClick={() => setMode(k)} className={radio(mode === k)} data-testid={`encaisser-mode-${k}`}><Dot on={mode === k} />{l}</button>)}</div></div>
          <label className="block text-sm font-semibold">Montant reçu (GNF)
            <input inputMode="numeric" value={given ? Number(given).toLocaleString("fr-FR") : ""} onChange={(e) => setGiven(digits(e.target.value))} className={`mt-1.5 w-full h-12 rounded-xl border-[1.5px] px-4 text-base font-semibold focus:outline-none ${short ? "border-[#F2A516]" : "border-[#C4D2E4] focus:border-[#1F5FD1]"}`} data-testid="encaisser-given" /></label>
          <div className="flex flex-wrap gap-1.5">{quick.map(([l, v]) => <button key={l} type="button" onClick={() => setGiven(String(v))} className="min-h-[36px] px-3 rounded-full border border-[#DCE4EE] bg-white text-[12.5px] font-semibold" data-testid={`encaisser-quick-${v}`}>{l}</button>)}</div>
          {short && <p className="rounded-xl bg-[#FFF4DC] px-3.5 py-2.5 text-[13px] text-[#5C4510]" data-testid="encaisser-short">Le montant reçu est inférieur au solde. <button type="button" onClick={() => setMode("partial")} className="font-semibold text-[#1F5FD1] underline" data-testid="encaisser-to-partial">Passer en paiement partiel</button></p>}
          <div className="rounded-xl bg-[#F4F6F9] px-4 py-3 text-sm space-y-1" data-testid="encaisser-change">
            <div className="flex justify-between"><span>Reste à payer</span><b data-testid="encaisser-rest">{formatGNF(short ? row.due - recv : rest)}</b></div>
            <div className="flex justify-between"><span>Monnaie à rendre</span><b className="text-[#1F5FD1]" data-testid="encaisser-change-value">{formatGNF(short ? 0 : change)}</b></div></div>
          <label className="block text-sm font-semibold">Référence ou note <span className="font-normal text-[#8A9AAE]">(facultatif)</span>
            <input value={note} onChange={(e) => setNote(e.target.value)} maxLength={120} placeholder="Ex. numéro de transaction" className="mt-1.5 w-full h-11 rounded-xl border-[1.5px] border-[#C4D2E4] px-3.5 text-sm focus:outline-none focus:border-[#1F5FD1]" data-testid="encaisser-note" /></label>
        </div>
        {fail && <div className="px-5 pb-2"><ErrBox testId="encaisser-fail">{fail}</ErrBox></div>}
        <div className="px-5 py-4 border-t border-[#E2E8F0] flex gap-2.5">
          <button type="button" onClick={onClose} className="min-h-[46px] px-5 rounded-xl border border-[#DCE4EE] font-semibold" data-testid="encaisser-cancel">Annuler</button>
          <button type="button" onClick={confirm} disabled={busy || short || amount <= 0} className="flex-1 min-h-[46px] rounded-xl bg-[#1F5FD1] text-white font-semibold disabled:opacity-50" data-testid="encaisser-confirm">{busy ? <Loader2 className="w-5 h-5 animate-spin mx-auto" /> : "Enregistrer et créer le reçu"}</button>
        </div>
      </SheetContent>
    </Sheet>
  );
};
// Rendez-vous dont l'encaissement attend l'envoi (hors ligne).
const usePendingCash = (userId) => {
  const [ids, setIds] = useState([]);
  useEffect(() => {
    const load = async () => {
      const recs = (await pendingFor(userId).catch(() => [])).filter((r) => r.kind === "cash");
      const out = await Promise.all(recs.map((r) => decryptRecord(r).then((p) => p.appointment_id).catch(() => null)));
      setIds(out.filter(Boolean));
    };
    load();
    window.addEventListener("docsoins:queued", load);
    const off = onSync(load);
    return () => { window.removeEventListener("docsoins:queued", load); off && off(); };
  }, [userId]);
  return ids;
};
const ddmm = (d) => `${d.slice(8, 10)}/${d.slice(5, 7)}`;

// Caisse (maquette 5) : 3 indicateurs, filtres, une ligne par consultation, un seul bouton.
export const CashDesk = ({ appts, invoices, doctorId, methods, onChanged }) => {
  const { user } = useAuth();
  const pendingIds = usePendingCash(user?.id);
  const today = new Date().toISOString().slice(0, 10);
  const [filter, setFilter] = useState("ALL");
  const [row, setRow] = useState(null);
  const [receipt, setReceipt] = useState(null);
  const rows = useMemo(() => appts.filter((a) => a.status !== "CANCELLED" && a.payment_status !== "FREE").map((a) => toCashRow(a, invoices)), [appts, invoices]);
  const paidToday = invoices.filter((i) => i.status === "SUCCESSFUL" && i.date === today);
  const deferred = invoices.filter((i) => i.status === "SUCCESSFUL" && i.date !== today && i.original_date === today);
  const deferredSum = deferred.reduce((s, i) => s + i.amount_gnf, 0);
  const lateIn = paidToday.filter((i) => i.late_note);
  const cashed = paidToday.reduce((s, i) => s + i.amount_gnf, 0);
  const cashedSub = [`${paidToday.length} paiement(s)`, lateIn.length ? `dont ${lateIn.length} reçu(s) après clôture d'un jour précédent` : "",
    deferredSum ? `+ ${formatGNF(deferredSum)} reporté(s) à la caisse du ${ddmm(deferred[0].date)}` : ""].filter(Boolean).join(" · ");
  const kpis = [["Encaissé aujourd'hui", cashed, cashedSub, "kpi-cashed", "Encaissé", `${paidToday.length} consult.`],
    ["Reste à encaisser", rows.reduce((s, r) => s + r.due, 0), `${rows.filter((r) => r.due).length} consultation(s)`, "kpi-due", "À encaisser", `${rows.filter((r) => r.due).length} consult.`],
    ["Total facturé", rows.reduce((s, r) => s + r.fee, 0), `${rows.length} consultation(s)`, "kpi-billed", "Facturé", `${rows.length} consult.`]];
  const shown = rows.filter((r) => filter === "ALL" || r.st === filter);
  return (
    <div data-testid="cash-desk">
      <div className="grid grid-cols-3 divide-x divide-[#EEF1F5] bg-white rounded-2xl border border-[#E2E8F0] mb-5" data-testid="cash-kpis">{kpis.map(([l, v, sub, t, ls, ss]) => (
        <div key={t} className="px-2 py-2.5 sm:p-4 min-w-0" data-testid={t}><p className="text-[11px] sm:text-sm text-[#5B6B7A] leading-tight whitespace-nowrap"><span className="sm:hidden">{ls}</span><span className="hidden sm:inline">{l}</span></p><p className="font-heading text-[13px] min-[390px]:text-[15px] sm:text-[26px] font-bold text-[#0B3A5C] whitespace-nowrap">{formatGNF(v)}</p><p className="text-[11px] sm:text-xs text-[#5B6B7A] whitespace-nowrap sm:whitespace-normal"><span className="sm:hidden">{ss}</span><span className="hidden sm:inline">{sub}</span></p></div>))}</div>
      <div className="flex flex-nowrap overflow-x-auto no-scrollbar gap-2 mb-3 -mx-1 px-1" data-testid="cash-filters">{[["ALL", "Tous"], ["DUE", "À encaisser"], ["PARTIAL", "Partiels"], ["PAID", "Réglés"]].map(([k, l]) => (
        <button key={k} type="button" onClick={() => setFilter(k)} className={`shrink-0 whitespace-nowrap min-h-[40px] px-4 rounded-full text-sm font-semibold ${filter === k ? "bg-[#0B3A5C] text-white" : "bg-white border border-[#E2E8F0] text-[#0B3A5C]"}`} data-testid={`cash-filter-${k}`}>{l}</button>))}</div>
      <div className="bg-white rounded-2xl border border-[#E2E8F0] divide-y divide-[#EEF1F5]">
        {shown.length === 0 && <p className="p-4 text-base text-[#5B6B7A]">Aucune consultation.</p>}
        {shown.map((r) => (
          <div key={r.id} className="flex flex-wrap items-center gap-3 px-4 py-3 text-base text-[#0B3A5C]" data-testid={`cash-row-${r.id}`}>
            <span className="w-9 h-9 rounded-full bg-[#E8EEF9] text-[#1F5FD1] text-xs font-bold flex items-center justify-center">{initials(r.name)}</span>
            <span className="flex-1 min-w-[140px]"><b>{titleName(r.name)}</b><br /><span className="text-sm text-[#5B6B7A]">{r.time} · {formatGNF(r.fee)}</span></span>
            <span className="text-sm hidden sm:inline">Reçu {formatGNF(r.paid)}</span>
            {!pendingIds.includes(r.id) && <span className={`text-xs font-semibold rounded-full px-2.5 py-1 ${STATUS[r.st][1]}`} data-testid={`cash-status-${r.id}`}>{STATUS[r.st][0]}</span>}
            {pendingIds.includes(r.id) && <span className="text-xs font-semibold rounded-full px-2.5 py-1 bg-[#FFF4DC] text-[#8A5A00]" data-testid={`cash-pending-${r.id}`}>En attente de synchronisation</span>}
            {(() => { const late = invoices.find((i) => i.appointment_id === r.id && i.late_note && i.status === "SUCCESSFUL"); return late ? <span className="text-xs text-[#8A5A00] w-full sm:w-auto" data-testid={`cash-late-${r.id}`}>{late.date !== today ? `Reporté à la caisse du ${ddmm(late.date)}` : late.late_note}</span> : null; })()}
            {pendingIds.includes(r.id) ? <span className="w-full sm:w-auto justify-center min-h-[44px] px-4 rounded-xl bg-[#FFF4DC] text-[#8A5A00] text-sm font-semibold inline-flex items-center" data-testid={`cash-pay-pending-${r.id}`}>Réglé · en attente de synchronisation</span>
              : r.st === "PAID" ? <button type="button" onClick={() => setReceipt(r)} className="w-full sm:w-auto min-h-[44px] px-4 rounded-xl border border-[#E2E8F0] text-sm font-semibold" data-testid={`cash-receipt-${r.id}`}>Voir le reçu</button>
              : <button type="button" onClick={() => setRow(r)} className="w-full sm:w-auto min-h-[48px] px-4 rounded-xl bg-[#1F5FD1] text-white text-sm font-semibold" data-testid={`cash-pay-${r.id}`}>Encaisser</button>}
          </div>
        ))}
      </div>
      {row && <EncaisserPanel row={row} doctorId={doctorId} methods={methods} onClose={() => setRow(null)} onPaid={() => { setRow(null); onChanged(); }} />}
      {receipt && <ReceiptDialog row={receipt} invoices={invoices} onClose={() => setReceipt(null)} />}
    </div>
  );
};
