import { useEffect, useState } from "react";
import { Lock } from "lucide-react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import { formatDateFr, formatGNF, hFmt, titleName } from "@/lib/format";
import { downloadReportPDF } from "@/lib/reportPdf";
import { downloadPrescriptionPDF } from "@/lib/prescriptionPdf";
import { posologyText, qtyLabel } from "@/lib/posology";
import { ReceiptDialog } from "@/components/CashDesk";
import { setPdfSink } from "@/lib/pdfSink";
import { VersionHistoryLink } from "@/components/consult/ConsultVersions";
import { SendToPatientButton } from "@/components/SendToPatient";
import { card } from "@/components/patient/MedicalSummary";

const VK = [["tension", "Tension", ""], ["pouls", "Pouls", ""], ["temperature", "température", " °C"], ["poids", "poids", " kg"], ["spo2", "SpO2", " %"], ["glycemie", "glycémie", ""]];
const timeOf = (iso) => (iso ? hFmt(new Date(iso).toTimeString()) : "");
const openPdf = async (make) => {
  const w = window.open("", "_blank");
  setPdfSink((_n, blob) => { const u = URL.createObjectURL(blob); if (w) w.location.href = u; else window.location.href = u; });
  try { await make(); } catch (e) { w?.close(); toast.error(formatApiErrorDetail(e.response?.data?.detail) || "PDF indisponible"); } finally { setPdfSink(null); }
};
const Rub = ({ k, children }) => <div className="flex flex-col md:flex-row gap-1 md:gap-4 py-3 border-t border-[#EEF2F6] first:border-t-0 text-sm"><span className="md:w-[130px] shrink-0 text-[#5B6E85] font-semibold">{k}</span><div className="flex-1 min-w-0">{children}</div></div>;
const DocLine = ({ title, sub, onView, testId }) => (
  <div className="flex items-center gap-2 py-2.5 border-t border-[#EEF2F6] first:border-t-0"><div className="flex-1 min-w-0"><p className="text-sm font-semibold">{title}</p><p className="text-[12.5px] text-[#5B6E85]">{sub}</p></div>
    {onView && <button type="button" onClick={onView} className="text-sm font-semibold text-[#1F5FD1] min-h-[36px]" data-testid={testId}>Voir</button>}</div>
);

// Consultation terminée, en lecture seule : aucune étape, aucun enregistrement automatique.
export const ConsultReadOnly = ({ item, patientName, onBack, onEdit }) => {
  const [c, setC] = useState(null);
  const [rc, setRc] = useState(false);
  const [dl, setDl] = useState(null);
  const load = () => {
    api.get(`/consultations/${item.id}`).then(({ data }) => setC(data)).catch(() => setC(false));
    if (item.appointment_id) api.get(`/deliveries/appointment/${item.appointment_id}`).then(({ data }) => setDl(data)).catch(() => {});
  };
  useEffect(load, [item.id]); // eslint-disable-line react-hooks/exhaustive-deps
  if (c === false) return <p className="text-sm text-[#5B6E85]">Consultation introuvable.</p>;
  if (!c) return <p className="text-sm text-[#5B6E85]">Chargement…</p>;
  const s = c.current;
  const vit = VK.filter(([k]) => s.vitals?.[k]).map(([k, l, u], i) => `${i ? l : l[0].toUpperCase() + l.slice(1)} ${String(s.vitals[k]).replace(".", ",")}${u}`).join(", ");
  const rx = s.prescriptions || [];
  const last = dl?.history?.[0];
  const resend = async () => { try { await api.post(`/deliveries/${last.id}/resend`); toast.success("Documents renvoyés au patient"); load(); } catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); } };
  return (
    <div className="flex flex-col gap-4 text-[#0B3A5C]" data-testid="consult-readonly">
      <button type="button" onClick={onBack} className="self-start text-sm font-semibold text-[#1F5FD1] min-h-[36px]" data-testid="consult-readonly-back">← Dossier de {titleName(patientName)}</button>
      <div className={`${card} px-5 py-[18px] flex flex-wrap items-center gap-4`}>
        <div className="flex-[1_1_320px]">
          <div className="flex flex-wrap items-center gap-2.5"><h1 className="text-xl md:text-[22px] font-semibold">Consultation du {new Date(c.finished_at).toLocaleDateString("fr-FR", { day: "numeric", month: "long", year: "numeric" })}</h1>
            <span className="inline-flex items-center gap-1 rounded-full bg-[#0B3A5C] text-white text-[12.5px] font-semibold px-2.5 py-1" data-testid="consult-readonly-badge"><Lock className="w-3.5 h-3.5" />Terminée, lecture seule</span></div>
          <div className="flex flex-wrap gap-x-6 gap-y-2 mt-2.5 text-sm">
            <div><p className="text-xs text-[#5B6E85]">Début</p><p className="font-semibold">{c.started_at ? timeOf(c.started_at) : item.start_time ? hFmt(item.start_time) : "–"}</p></div>
            <div><p className="text-xs text-[#5B6E85]">Fin</p><p className="font-semibold">{timeOf(c.finished_at)}</p></div>
            <div><p className="text-xs text-[#5B6E85]">Version</p><p className="font-semibold" data-testid="consult-readonly-version">{c.version}</p></div>
            <div><p className="text-xs text-[#5B6E85]">Historique</p><VersionHistoryLink consultId={c.id} label="Voir les versions" /></div>
          </div>
        </div>
        <button type="button" onClick={() => onEdit(c)} className="min-h-[44px] px-4 rounded-xl border-[1.5px] border-[#C4D2E4] bg-white text-sm font-semibold" data-testid="consult-readonly-edit">Modifier (version {c.version + 1})</button>
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-[minmax(0,1fr)_300px] gap-4 items-start">
        <div className={`${card} px-5 py-2`} data-testid="consult-readonly-sheet">
          <Rub k="Constantes">{vit || "Non renseignées"}</Rub>
          <Rub k="Motif et notes">{[s.motif, s.note].filter(Boolean).map((x) => x.trim().replace(/\.$/, "")).join(". ") || "Non renseigné"}</Rub>
          <Rub k="Diagnostic"><b>{s.diagnosis || "Non renseigné"}</b>{s.icd10 ? ` (${s.icd10})` : ""}</Rub>
          <Rub k="Ordonnance">{rx.length ? rx.flatMap((p) => p.items).map((it, i) => {
            const head = [it.name, it.strength && !String(it.name).toLowerCase().includes(String(it.strength).toLowerCase()) ? it.strength : ""].filter(Boolean).join(" ");
            return <div key={i} className="flex flex-col py-1"><b>{head}</b><span className="text-[#5B6E85]">{[posologyText(it), qtyLabel(it)].filter(Boolean).join(", ")}</span></div>;
          }) : "Aucune ordonnance pour cette consultation"}</Rub>
          <Rub k="Contrôle">{s.followup || (s.control?.label ? `Contrôle conseillé dans ${s.control.label}, sans rendez-vous` : "Pas de contrôle")}</Rub>
        </div>
        <aside className="flex flex-col gap-4">
          <div className={`${card} px-5 py-[18px]`} data-testid="consult-readonly-docs">
            <h3 className="text-base font-semibold mb-1">Documents</h3>
            {rx.map((p) => <DocLine key={p.id} title="Ordonnance" sub={`Signée, v${p.version || 1}`} onView={() => openPdf(async () => downloadPrescriptionPDF((await api.get(`/prescriptions/${p.id}/document`)).data))} testId={`readonly-rx-${p.id}`} />)}
            {s.report && <DocLine title="Compte rendu" sub={s.report.status === "DRAFT" ? "Brouillon, à signer" : "Signé"} onView={() => openPdf(async () => downloadReportPDF((await api.get(`/reports/${s.report.id}/document`)).data))} testId="readonly-report" />}
            {s.payment?.lines?.length > 0 && <DocLine title="Reçu" onView={() => setRc(true)} testId="readonly-receipt" sub={`${formatGNF(s.payment.total_gnf)}, ${s.payment.lines.map((l) => ({ CASH: "espèces", ORANGE_MONEY: "Orange Money", MTN_MOMO: "MTN MoMo", CARD: "carte" }[l.method] || l.method)).join(", ")}`} />}
            {rc && <ReceiptDialog row={{ id: item.appointment_id, name: item.patient_name || "", fee: s.payment.total_gnf, paid: s.payment.total_gnf }}
              invoices={s.payment.lines.map((l) => ({ appointment_id: item.appointment_id, status: "SUCCESSFUL", method: l.method, reference: l.reference, amount_received_gnf: l.received_gnf ?? l.amount_gnf, change_gnf: l.change_gnf || 0 }))} onClose={() => setRc(false)} />}
            {!rx.length && !s.report && !s.payment?.lines?.length && <p className="text-sm text-[#5B6E85]">Aucun document.</p>}
          </div>
          <div className={`${card} px-5 py-[18px]`} data-testid="consult-readonly-delivery">
            <h3 className="text-base font-semibold mb-1">Envoi au patient</h3>
            {last ? <><p className="text-sm">Envoyé le {formatDateFr(last.sent_at.slice(0, 10))} à {timeOf(last.sent_at)}</p>
              <p className="text-[12.5px] text-[#5B6E85] mb-2.5">{last.opened_at ? `Ouvert par le patient le ${formatDateFr(last.opened_at.slice(0, 10))}` : "Pas encore ouvert par le patient"}</p>
              <button type="button" onClick={resend} className="w-full min-h-[44px] rounded-xl border-[1.5px] border-[#C4D2E4] bg-white text-sm font-semibold" data-testid="consult-readonly-resend">Renvoyer</button></>
              : (rx.length > 0 || (s.report && s.report.status !== "DRAFT")) && item.finished_at
                ? <p className="text-sm" data-testid="consult-readonly-sent-auto">Envoyé au patient le {formatDateFr(item.finished_at.slice(0, 10))} à {timeOf(item.finished_at)}, dans son espace</p>
                : <><p className="text-[12.5px] text-[#5B6E85] mb-2.5">Pas encore envoyé.</p>{item.appointment_id && <SendToPatientButton appointmentId={item.appointment_id} label="Envoyer" onSent={load} testId="consult-readonly-send" />}</>}
          </div>
        </aside>
      </div>
    </div>
  );
};
