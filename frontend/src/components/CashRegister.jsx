import { useCallback, useEffect, useState } from "react";
import api from "@/lib/api";
import { formatGNF, formatDateFr, METHOD_LABELS, titleName, hFmt } from "@/lib/format";
import { CashBoard } from "@/components/CashBoard";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Lock, Printer, Loader2, FileDown, FileSpreadsheet } from "lucide-react";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { DateField } from "@/components/DateField";
import { jsPDF } from "jspdf";
import { toast } from "sonner";
import { drawPdfLogo } from "@/lib/prescriptionPdf";

const closedLabel = (iso) => {
  const p = Object.fromEntries(new Intl.DateTimeFormat("fr-FR", { timeZone: "Africa/Conakry", day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit", hour12: false })
    .formatToParts(new Date(iso)).map((x) => [x.type, x.value]));
  return `Clôturé le ${p.day}/${p.month}/${p.year} à ${p.hour}:${p.minute}`;
};
const ALL_METHODS = [["CASH", "Espèces", "total_cash"], ["ORANGE_MONEY", "Orange Money", "total_orange_money"], ["MTN_MOMO", "MTN MoMo", "total_mtn_momo"], ["CARD", "Carte / PayCard", "total_card"]];
const nf = (v) => new Intl.NumberFormat("fr-FR").format(v || 0).replace(/[\u202f\u00a0]/g, " ");
const pdfHeader = (d, title) => {
  d.setFillColor(201, 42, 42); d.rect(0, 0, 70, 5, "F");
  d.setFillColor(224, 159, 0); d.rect(70, 0, 70, 5, "F");
  d.setFillColor(31, 95, 209); d.rect(140, 0, 70, 5, "F");
  drawPdfLogo(d, 14, 22, 22);
  d.setFont("helvetica", "normal"); d.setFontSize(11); d.setTextColor(90, 110, 101);
  d.text(title, 14, 30);
  d.setFontSize(10); d.setTextColor(40, 40, 40);
};
const fileName = (s) => (s || "cabinet").normalize("NFD").replace(/[^a-zA-Z0-9]+/g, "_");
const MONTHS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"];

const MonthPicker = ({ value, onChange }) => {
  const [y, m] = value.split("-");
  const now = new Date().getFullYear();
  const years = [now - 2, now - 1, now].map(String);
  return (
    <span className="flex gap-2" data-testid="month-picker">
      <Select value={m} onValueChange={(v) => onChange(`${y}-${v}`)}>
        <SelectTrigger className="w-36 h-11" data-testid="month-select"><SelectValue /></SelectTrigger>
        <SelectContent>{MONTHS.map((l, i) => <SelectItem key={l} value={String(i + 1).padStart(2, "0")}>{l}</SelectItem>)}</SelectContent>
      </Select>
      <Select value={y} onValueChange={(v) => onChange(`${v}-${m}`)}>
        <SelectTrigger className="w-24 h-11" data-testid="year-select"><SelectValue /></SelectTrigger>
        <SelectContent>{years.map((v) => <SelectItem key={v} value={v}>{v}</SelectItem>)}</SelectContent>
      </Select>
    </span>
  );
};

// Caisse partagée médecin / secrétaire : encaissements, journal (comptage, écart, clôture, export), clôtures précédentes.
export const CashRegister = ({ doctorId, doctorName, appts, invoices, methods, onChanged, sub, setSub, title, subtitle, inConsult, onConsult }) => {
  const [canClose, setCanClose] = useState(false);
  useEffect(() => { api.get("/v1/subscriptions/me").then(({ data }) => setCanClose(data.subscription?.plan_name === "CLINIQUE")).catch(() => {}); }, []);
  const today = new Date().toISOString().slice(0, 10);
  const [journal, setJournal] = useState(null);
  const [closing, setClosing] = useState(false);
  const [confirmClose, setConfirmClose] = useState(false);
  const [counted, setCounted] = useState("");
  const [history, setHistory] = useState([]);
  const [historyDate, setHistoryDate] = useState("");
  const [monthSel, setMonthSel] = useState(today.slice(0, 7));
  const METHODS = ALL_METHODS.filter(([k]) => methods.includes(k));
  const gap = journal && counted !== "" ? Number(counted) - (journal.total_cash || 0) : null;

  useEffect(() => {
    if (doctorId) api.get("/billing/journal", { params: { doctor_id: doctorId, date: today } }).then(({ data }) => setJournal(data)).catch(() => {});
  }, [doctorId, today, invoices]);
  const loadHistory = useCallback(() => {
    const params = { status: "CLOSED", doctor_id: doctorId };
    if (historyDate) params.date = historyDate;
    api.get("/billing/journals", { params }).then(({ data }) => setHistory(data.items)).catch(() => {});
  }, [doctorId, historyDate]);
  useEffect(() => { if (doctorId) loadHistory(); }, [doctorId, loadHistory]);

  const closeJournal = async () => {
    setClosing(true);
    try {
      const { data } = await api.post("/billing/journal/close", { doctor_id: doctorId, date: today, counted_cash_gnf: counted === "" ? null : Number(counted) });
      setJournal(data); loadHistory();
      toast.success(`Caisse clôturée, bordereau n° ${data.bordereau_number} créé`);
    } catch (e) { toast.error(e.response?.data?.detail || "Erreur"); }
    finally { setClosing(false); setConfirmClose(false); }
  };

  const bordereauPDF = (j = journal, docName = doctorName) => {
    if (!j) return;
    const d = new jsPDF();
    d.setProperties({ title: `Bordereau ${j.bordereau_number || j.date}`, author: "DocSoins" });
    pdfHeader(d, "Bordereau de caisse journalier");
    d.text(`Cabinet : ${docName || "-"}`, 14, 42); d.text(`Date : ${formatDateFr(j.date)}`, 14, 48);
    d.text(`Statut : ${j.status === "CLOSED" ? "Cloturee" : "Ouverte"}`, 14, 54);
    if (j.closed_at) d.text(closedLabel(j.closed_at), 80, 54);
    if (j.bordereau_number) d.text(`N0 ${j.bordereau_number}`, 14, 60);
    let y = 76;
    d.setFillColor(230, 244, 238); d.rect(14, y - 6, 182, 9, "F");
    d.setFont("helvetica", "bold"); d.text("Methode", 18, y); d.text("Montant", 150, y);
    d.setFont("helvetica", "normal");
    METHODS.forEach(([, l, f]) => { y += 10; d.text(`Total ${l}`.normalize("NFD").replace(/[\u0300-\u036f]/g, ""), 18, y); d.text(`${nf(j[f])} GNF`, 150, y); });
    y += 4; d.setDrawColor(200); d.line(14, y, 196, y);
    y += 10; d.setFont("helvetica", "bold"); d.setTextColor(31, 95, 209); d.text("TOTAL", 18, y); d.text(`${nf(j.total_gnf)} GNF`, 150, y);
    y += 12; d.setFont("helvetica", "normal"); d.setFontSize(9); d.setTextColor(120, 120, 120); d.text(`Nombre de transactions : ${j.count}`, 14, y);
    if (j.counted_cash_gnf != null) { y += 6; d.text(`Especes comptees : ${nf(j.counted_cash_gnf)} GNF - ecart : ${nf(j.cash_gap_gnf)} GNF`, 14, y); }
    d.save(`bordereau_${j.date}_${fileName(docName)}.pdf`);
    toast.success("Bordereau PDF téléchargé");
  };

  const journalPDF = () => {
    const paid = invoices.filter((i) => i.status === "SUCCESSFUL" && i.date === today);
    const d = new jsPDF();
    pdfHeader(d, "Journal de caisse");
    d.text(`Cabinet : ${doctorName || "-"}`, 14, 42); d.text(`Date : ${formatDateFr(today)}`, 14, 48);
    let y = 62;
    d.setFillColor(230, 244, 238); d.rect(14, y - 6, 182, 9, "F");
    d.setFont("helvetica", "bold"); d.text("Heure", 16, y); d.text("Patient", 34, y); d.text("Moyen", 98, y); d.text("Reference", 130, y); d.text("Montant", 170, y);
    d.setFont("helvetica", "normal");
    paid.slice().reverse().forEach((i) => {
      y += 8; if (y > 280) { d.addPage(); y = 20; }
      const t = hFmt(new Date(i.paid_at || i.created_at).toTimeString());
      d.text(t, 16, y); d.text(titleName(i.patient_name).normalize("NFD").replace(/[\u0300-\u036f]/g, "").slice(0, 32), 34, y);
      d.text((METHOD_LABELS[i.method] || i.method).normalize("NFD").replace(/[\u0300-\u036f]/g, ""), 98, y); d.text(i.reference || "", 130, y); d.text(nf(i.amount_gnf), 170, y);
      if (i.late_note) { y += 5; d.setFontSize(8); d.text(i.late_note.normalize("NFD").replace(/[\u0300-\u036f]/g, ""), 34, y); d.setFontSize(10); }
    });
    y += 6; d.line(14, y, 196, y); y += 8; d.setFont("helvetica", "bold");
    d.text(`TOTAL : ${nf(paid.reduce((s, i) => s + i.amount_gnf, 0))} GNF (${paid.length} encaissement(s))`, 16, y);
    d.save(`journal_${today}_${fileName(doctorName)}.pdf`);
    toast.success("Journal PDF téléchargé");
  };

  const journalXLSX = async () => {
    try {
      const { data } = await api.get("/billing/journal/export.xlsx", { params: { doctor_id: doctorId, date: today }, responseType: "blob" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(data); a.download = `journal_${today}_${fileName(doctorName)}.xlsx`; a.click();
      URL.revokeObjectURL(a.href);
      toast.success("Journal Excel téléchargé");
    } catch { toast.error("Export Excel impossible"); }
  };

  const monthlyPDF = async () => {
    try {
      const { data } = await api.get("/billing/monthly-report", { params: { doctor_id: doctorId, month: monthSel } });
      if (!data.days.length) { toast.error("Aucune donnée pour ce mois"); return; }
      const d = new jsPDF();
      pdfHeader(d, "Recapitulatif comptable mensuel");
      d.text(`Cabinet : ${data.doctor_name}`, 14, 42); d.text(`Mois : ${data.month}`, 14, 48);
      let y = 62;
      d.setFillColor(230, 244, 238); d.rect(14, y - 6, 182, 9, "F");
      d.setFont("helvetica", "bold"); d.text("Date", 16, y); d.text("Especes", 62, y); d.text("Orange", 96, y); d.text("MTN", 126, y); d.text("Total", 160, y);
      d.setFont("helvetica", "normal");
      data.days.forEach((r) => { y += 8; if (y > 280) { d.addPage(); y = 20; } d.text(String(r.date), 16, y); d.text(nf(r.cash), 62, y); d.text(nf(r.orange_money), 96, y); d.text(nf(r.mtn_momo), 126, y); d.text(nf(r.total), 160, y); });
      const t = data.totals;
      y += 12; d.setFont("helvetica", "bold"); d.text("TOTAL", 16, y); d.text(nf(t.cash), 62, y); d.text(nf(t.orange_money), 96, y); d.text(nf(t.mtn_momo), 126, y); d.text(nf(t.total), 160, y);
      d.save(`recap_mensuel_${data.month}_${fileName(data.doctor_name)}.pdf`);
    } catch { toast.error("Erreur lors de la génération du récapitulatif"); }
  };

  const exportMenu = (
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="outline" size="icon" className="min-h-[44px] min-w-[44px] shrink-0" aria-label="Exporter le journal" title="Exporter" data-testid="journal-export"><FileDown className="w-5 h-5" /></Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            <DropdownMenuItem onSelect={journalPDF} data-testid="journal-export-pdf"><FileDown className="w-4 h-4 mr-2" />Journal en PDF</DropdownMenuItem>
            <DropdownMenuItem onSelect={journalXLSX} data-testid="journal-export-xlsx"><FileSpreadsheet className="w-4 h-4 mr-2" />Journal en Excel</DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>);
  return (
    <div data-testid="cash-register">
      <div className="flex flex-wrap items-center gap-3 mb-4" data-testid="cash-header">
        {title && <div className="flex-1 min-w-0"><h1 className="text-2xl sm:text-[28px] font-semibold text-[#0B3A5C]" data-testid="cash-title">{title}</h1>{subtitle && <p className="text-sm text-[#5B6E85] mt-0.5" data-testid="cash-subtitle">{subtitle}</p>}</div>}
        <button type="button" onClick={journalXLSX} className={`${title ? "" : "ml-auto"} min-h-[44px] px-4 rounded-xl border-[1.5px] border-[#C4D2E4] bg-white text-sm font-semibold text-[#0B3A5C]`} data-testid="cash-export">Exporter</button>
        {canClose && <button type="button" onClick={closeJournal} disabled={closing || journal?.status === "CLOSED" || !journal?.count} className="min-h-[44px] px-4 rounded-xl bg-[#1F5FD1] text-white text-sm font-semibold disabled:opacity-50 max-sm:order-last" data-testid="cash-close">{journal?.status === "CLOSED" ? "Caisse clôturée" : "Clôturer la caisse"}</button>}
      </div>
      {sub !== "caisse" && <div className="flex items-center gap-2 mb-5">
        <div className="grid grid-cols-[1.35fr_1fr_1fr] lg:flex lg:flex-nowrap gap-1.5 lg:gap-2 flex-1 min-w-0" data-testid="cash-subnav">
          {[["caisse", "Encaissements", "Encaissements"], ["journal", "Journal de caisse", "Journal"], ["history", "Clôtures précédentes", "Clôtures"]].map(([k, l, s]) => (
            <button key={k} type="button" onClick={() => setSub(k)} className={`whitespace-nowrap min-h-[44px] px-3 lg:px-4 rounded-full text-[13px] lg:text-sm font-semibold ${sub === k ? "bg-[#0B3A5C] text-white" : "bg-white border border-[#E2E8F0] text-[#0B3A5C]"}`} data-testid={`cash-subnav-${k}`}><span className="lg:hidden">{s}</span><span className="hidden lg:inline">{l}</span></button>))}
        </div>
        <span className="hidden lg:block">{exportMenu}</span>
      </div>}

      {sub === "caisse" && <CashBoard appts={appts} invoices={invoices} doctorId={doctorId} onChanged={onChanged} inConsult={inConsult} onConsult={onConsult} />}

      {sub === "journal" && journal && (
        <div data-testid="cash-journal">
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3 mb-6">
            <JournalCard label="Total du jour" value={formatGNF(journal.total_gnf)} accent />
            {METHODS.map(([k, l, f]) => <JournalCard key={k} label={l} value={formatGNF(journal[f])} />)}
            <JournalCard label="Transactions" value={journal.count} />
          </div>
          <div className="bg-white rounded-2xl border border-[#E2E8F0] p-5">
            <div className="flex items-center justify-between mb-4 flex-wrap gap-3">
              <div>
                <h3 className="font-heading font-bold text-[#0B3A5C]">Bordereau de caisse : {titleName(doctorName)}</h3>
                <div className="text-xs text-[#5A6E65]">{formatDateFr(today)} · Statut : <Badge className={journal.status === "CLOSED" ? "bg-[#E8EEF9] text-[#1F5FD1] hover:bg-[#E8EEF9]" : "bg-[#FEF7E6] text-[#9A6D00] hover:bg-[#FEF7E6]"} data-testid="journal-status">{journal.status === "CLOSED" ? "Clôturée" : "Ouverte"}</Badge>{journal.closed_at && <span className="ml-2" data-testid="journal-closed-label">{closedLabel(journal.closed_at)}</span>}</div>
                {journal.bordereau_number && <p className="font-mono-num text-xs text-[#5A6E65] mt-1" data-testid="journal-bordereau">N° {journal.bordereau_number}</p>}
              </div>
              <div className="flex flex-wrap gap-2">
                <Button variant="outline" onClick={() => bordereauPDF()} data-testid="download-bordereau-pdf-btn"><FileDown className="w-4 h-4 mr-2" />Bordereau PDF</Button>
                <Button variant="outline" onClick={() => window.print()} data-testid="print-journal-btn"><Printer className="w-4 h-4 mr-2" />Imprimer</Button>
                <Button className="w-full sm:w-auto min-h-[48px] bg-[#0B3A5C] hover:bg-[#082C46]" disabled={closing || journal.status === "CLOSED" || journal.count === 0} onClick={() => setConfirmClose(true)} data-testid="close-journal-btn">
                  {closing ? <Loader2 className="w-4 h-4 animate-spin" /> : <><Lock className="w-4 h-4 mr-2" />Clôturer la caisse</>}
                </Button>
              </div>
            </div>
            {journal.status !== "CLOSED" ? (
              <div className="rounded-xl bg-[#F4F6F8] p-4 mb-4 grid sm:grid-cols-3 gap-3 items-end" data-testid="cash-count">
                <label className="text-sm text-[#0B3A5C]">Espèces comptées dans la caisse (GNF)
                  <Input className="h-11 mt-1" inputMode="numeric" value={counted} onChange={(e) => setCounted(e.target.value.replace(/\D/g, ""))} placeholder={String(journal.total_cash || 0)} data-testid="cash-count-input" /></label>
                <p className="text-sm text-[#5B6B7A]">Espèces attendues : <strong className="text-[#0B3A5C]">{formatGNF(journal.total_cash || 0)}</strong></p>
                <p className="text-sm" data-testid="cash-gap">Écart : <strong className={gap ? "text-[#B42318]" : "text-[#0B3A5C]"}>{gap === null ? "Pas encore compté" : `${gap > 0 ? "+" : ""}${formatGNF(gap)}`}</strong></p>
              </div>
            ) : journal.counted_cash_gnf != null && <p className="text-sm text-[#0B3A5C] mb-4" data-testid="cash-gap-closed">Espèces comptées {formatGNF(journal.counted_cash_gnf)} · écart {formatGNF(journal.cash_gap_gnf || 0)}</p>}
            <Table>
              <TableHeader><TableRow><TableHead>Méthode</TableHead><TableHead className="text-right">Montant</TableHead></TableRow></TableHeader>
              <TableBody>
                {METHODS.map(([k, l, f]) => <TableRow key={k}><TableCell>{l}</TableCell><TableCell className="text-right font-mono-num">{formatGNF(journal[f] || 0)}</TableCell></TableRow>)}
                <TableRow className="font-bold"><TableCell>TOTAL</TableCell><TableCell className="text-right font-mono-num text-[#0B3A5C]">{formatGNF(journal.total_gnf)}</TableCell></TableRow>
              </TableBody>
            </Table>
          </div>
        </div>
      )}

      {sub === "history" && <>
        <div className="bg-white rounded-2xl border border-[#E2E8F0] p-5 mb-6 flex items-center justify-between flex-wrap gap-3" data-testid="monthly-export">
          <div><h3 className="font-heading font-semibold text-[#0B3A5C]">Export comptable mensuel</h3><p className="text-xs text-[#5A6E65]">Récapitulatif PDF de tous les bordereaux du mois.</p></div>
          <div className="flex flex-wrap items-center gap-2">
            <MonthPicker value={monthSel} onChange={setMonthSel} />
            <Button className="bg-[#1F5FD1] hover:bg-[#174AA6]" onClick={monthlyPDF} data-testid="monthly-export-btn"><FileSpreadsheet className="w-4 h-4 mr-2" />Récapitulatif PDF</Button>
          </div>
        </div>
        <div className="bg-white rounded-2xl border border-[#E2E8F0] p-5" data-testid="bordereau-history">
          <div className="flex items-center justify-between flex-wrap gap-3 mb-4">
            <h3 className="font-heading font-semibold text-[#0B3A5C]">Historique des bordereaux clôturés</h3>
            <div className="flex items-center gap-2">
              <DateField value={historyDate} onChange={setHistoryDate} max="today" className="w-48" testId="history-date-input" />
              {historyDate && <Button variant="ghost" size="sm" onClick={() => setHistoryDate("")} data-testid="history-clear-btn">Effacer</Button>}
            </div>
          </div>
          {history.length === 0 ? <p className="text-sm text-[#5A6E65]">Aucun bordereau clôturé{historyDate ? " pour cette date" : ""}.</p> : (
            <div className="overflow-x-auto"><Table>
              <TableHeader><TableRow><TableHead>Date</TableHead><TableHead>N° Bordereau</TableHead><TableHead className="text-right">Total</TableHead><TableHead className="text-right">Écart</TableHead><TableHead className="text-right">Actions</TableHead></TableRow></TableHeader>
              <TableBody>{history.map((j) => (
                <TableRow key={j.id || `${j.doctor_id}-${j.date}`} data-testid={`history-row-${j.date}`}>
                  <TableCell>{formatDateFr(j.date)}</TableCell>
                  <TableCell className="font-mono-num text-xs">{j.bordereau_number}</TableCell>
                  <TableCell className="text-right font-mono-num font-semibold text-[#1F5FD1]">{formatGNF(j.total_gnf)}</TableCell>
                  <TableCell className="text-right font-mono-num">{j.cash_gap_gnf == null ? "Aucun" : formatGNF(j.cash_gap_gnf)}</TableCell>
                  <TableCell className="text-right"><Button variant="outline" size="sm" onClick={() => bordereauPDF(j, j.doctor_name)} data-testid={`history-pdf-${j.date}`}><FileDown className="w-4 h-4 mr-1.5" />PDF</Button></TableCell>
                </TableRow>))}</TableBody>
            </Table></div>)}
        </div>
      </>}

      <Dialog open={confirmClose} onOpenChange={setConfirmClose}>
        <DialogContent className="max-w-md" data-testid="close-confirm">
          <DialogHeader><DialogTitle>Clôturer la caisse du {formatDateFr(today)} ?</DialogTitle></DialogHeader>
          {journal && <dl className="text-sm space-y-1.5 text-[#0B3A5C]">
            <div className="flex justify-between"><dt>Encaissements</dt><dd>{journal.count}</dd></div>
            {METHODS.map(([k, l, f]) => <div key={k} className="flex justify-between"><dt>{l}</dt><dd>{formatGNF(journal[f] || 0)}</dd></div>)}
            <div className="flex justify-between"><dt>Espèces comptées</dt><dd>{counted === "" ? "non saisies" : formatGNF(Number(counted))}</dd></div>
            <div className="flex justify-between font-semibold"><dt>Écart</dt><dd data-testid="close-confirm-gap">{gap === null ? "Pas encore compté" : gap === 0 ? "Aucun écart" : formatGNF(gap)}</dd></div>
          </dl>}
          <p className="text-xs text-[#5B6B7A]">Après clôture, la caisse ne se rouvre plus ; un paiement tardif ira dans la caisse du jour suivant.</p>
          <div className="grid grid-cols-2 gap-2">
            <button type="button" onClick={() => setConfirmClose(false)} className="min-h-[48px] rounded-xl border border-[#E2E8F0] font-semibold" data-testid="close-confirm-cancel">Annuler</button>
            <button type="button" onClick={closeJournal} disabled={closing} className="min-h-[48px] rounded-xl bg-[#0B3A5C] text-white font-semibold" data-testid="close-confirm-ok">Confirmer la clôture</button>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
};

const JournalCard = ({ label, value, accent }) => (
  <div className={`rounded-2xl border p-4 ${accent ? "bg-[#0B3A5C] border-[#0B3A5C] text-white" : "bg-white border-[#E2E8F0]"}`}>
    <div className={`text-xs ${accent ? "text-white/80" : "text-[#5A6E65]"}`}>{label}</div>
    <div className="font-mono-num font-bold text-lg">{value}</div>
  </div>
);
