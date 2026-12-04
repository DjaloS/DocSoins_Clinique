import { useState } from "react";
import { Check } from "lucide-react";
import { toast } from "sonner";
import api from "@/lib/api";
import { formatGNF, METHOD_LABELS, hFmt, longDateTime, titleName } from "@/lib/format";
import { downloadReportPDF } from "@/lib/reportPdf";
import { downloadPrescriptionPDF } from "@/lib/prescriptionPdf";
import { ReceiptDialog } from "@/components/CashDesk";
import { card, btnPri, btnGhost, hhmm } from "@/components/consult/ConsultLayout";

const Ok = () => <span className="w-[26px] h-[26px] rounded-full bg-[#1F5FD1] text-white flex items-center justify-center shrink-0"><Check className="w-3.5 h-3.5" strokeWidth={3} /></span>;
const Warn = () => <span className="w-[26px] h-[26px] rounded-full bg-[#FFF4DC] border-[1.5px] border-[#F2A516] text-[#B7791F] text-[13px] font-bold flex items-center justify-center shrink-0">!</span>;
const Dash = () => <span className="w-[26px] h-[26px] flex items-center justify-center shrink-0" aria-hidden><span className="w-3 h-0.5 rounded bg-[#9AA9BC]" /></span>;
const Chip = ({ sun, children }) => <span className={`rounded-full text-[12px] font-semibold px-2.5 py-1 whitespace-nowrap ${sun ? "bg-[#FFF4DC] text-[#6E5110]" : "bg-[#E8EEF9] text-[#1A52B8]"}`}>{children}</span>;
const Row = ({ ok, none, text, right, id }) => (
  <div className="flex flex-wrap items-center gap-3 py-3 border-t border-[#EEF2F6] first:border-t-0 text-sm" data-testid={`check-${id}`}>
    {none ? <Dash /> : ok ? <Ok /> : <Warn />}<span className={`flex-1 min-w-[10rem] ${none ? "text-[#5B6E85]" : ""}`}>{text}</span>{right}
  </div>
);
const plural = (n, w) => `${n} ${w}${n > 1 ? "s" : ""}`;
export const fuText = (f) => longDateTime(f.date, f.start_time).replace(/ \d{4} à/, " à");

const G = ({ children }) => <span className="rounded-full text-[12px] font-semibold px-2.5 py-1 whitespace-nowrap bg-[#EEF2F6] text-[#4E6178]">{children}</span>;
const BRow = ({ k, sub, onSub, right, id }) => (
  <div className="flex items-center gap-3 py-[11px] border-t border-[#EEF2F6] first:border-t-0 text-sm" data-testid={`check-${id}`}>
    <span className="flex-1 min-w-0"><span className="block text-[#34506B]">{k}</span>{sub && <button type="button" onClick={onSub} className="block text-left text-[13px] font-semibold text-[#1F5FD1]" data-testid={`check-${id}-link`}>{sub}</button>}</span>{right}
  </div>
);

// Colonne de droite à l'Encaissement : état de chaque document avant de terminer.
export const BeforeFinish = ({ rxSigned, rxPending, report, followUp, control, payState, skipped = {}, onGo }) => {
  const signed = ["VALIDATED", "SENT"].includes(report?.status);
  return (
    <div className={`${card} px-5 py-[18px]`} data-testid="consult-checklist">
      <p className="text-base font-semibold mb-1.5">Avant de terminer</p>
      <BRow id="rx" k="Ordonnance" sub={rxPending ? "Signer l'ordonnance" : null} onSub={() => onGo("5")} right={rxPending ? <Chip sun>À signer</Chip> : rxSigned ? <Chip>Signée</Chip> : <G>Aucune</G>} />
      <BRow id="report" k="Compte rendu" sub={!signed && !skipped["7"] ? "Aller au compte rendu" : null} onSub={() => onGo("7")} right={signed ? <Chip>Signé</Chip> : skipped["7"] ? <G>Passé</G> : <Chip sun>À signer</Chip>} />
      <BRow id="followup" k="Contrôle" sub={followUp ? fuText(followUp) : control?.slot ? fuText(control.slot) : control?.days ? `Dans ${control.label}` : null} onSub={() => onGo("6")}
        right={followUp ? <Chip>Réservé</Chip> : control?.slot ? <Chip sun>Réservé en terminant</Chip> : control?.days ? <G>Sans rendez-vous</G> : <G>Aucun</G>} />
      <BRow id="pay" k="Reçu" right={payState === "paid" ? <Chip>Déjà réglé</Chip> : payState === "later" ? <Chip sun>Paiera plus tard</Chip> : <G>Créé en terminant</G>} />
      <p className="mt-2 rounded-xl bg-[#F4F8FF] px-3 py-2.5 text-[13px] text-[#34506B]">En terminant, l&apos;ordonnance, le compte rendu et le reçu arrivent dans l&apos;espace du patient.</p>
    </div>
  );
};

// « Avant de terminer, vérifiez » (étape Encaissement).
export const Checklist = ({ rxSigned, rxN, rxPending, report, followUp, control, payState, onSign, onReport, busy, skipped = {} }) => (
  <div className="border-t border-[#EEF2F6] pt-3" data-testid="consult-checklist">
    <p className="font-semibold mb-1">Avant de terminer, vérifiez</p>
    {rxPending ? <Row id="rx" text={<span className="text-[#6E5110] font-semibold">Ordonnance non signée</span>} right={<button type="button" disabled={busy} onClick={onSign} className={`${btnGhost} !min-h-[36px] !border-[#F2A516]`} data-testid="check-rx-sign">Signer maintenant</button>} />
      : rxSigned ? <Row id="rx" ok text={`Ordonnance signée, ${plural(rxN, "médicament")}`} right={<Chip>Prête</Chip>} />
        : <Row id="rx" none text="Aucune ordonnance pour cette consultation" />}
    {["VALIDATED", "SENT"].includes(report?.status) ? <Row id="report" ok text="Compte rendu signé" right={<Chip>Prêt</Chip>} />
      : skipped["7"] ? <Row id="report" none text="Compte rendu passé" />
      : <Row id="report" text={<span className="text-[#6E5110] font-semibold">Compte rendu à compléter</span>} right={<button type="button" onClick={onReport} className="text-sm font-semibold text-[#1F5FD1] min-h-[36px]" data-testid="check-report-link">Aller au compte rendu</button>} />}
    {followUp ? <Row id="followup" ok text={`Contrôle : ${fuText(followUp)}`} right={<Chip>Rendez-vous réservé</Chip>} />
      : control?.slot ? <Row id="followup" ok text={`Contrôle : ${fuText(control.slot)}`} right={<Chip>Réservé en terminant</Chip>} />
        : control?.days ? <Row id="followup" ok text={`Contrôle conseillé dans ${control.label}, sans rendez-vous`} />
          : <Row id="followup" none text="Pas de contrôle" />}
    {payState === "paid" ? <Row id="pay" ok text="Paiement" right={<Chip>Déjà réglé</Chip>} />
      : payState === "later" ? <Row id="pay" text="Paiement" right={<Chip sun>Le patient paiera plus tard</Chip>} />
        : <Row id="pay" text="Paiement" right={<Chip sun>Sera enregistré en terminant</Chip>} />}
  </div>
);

const Done = ({ children, action, id }) => (
  <div className="flex flex-wrap items-center gap-3 py-2.5 text-sm" data-testid={`done-${id}`}><Ok /><span className="flex-1 min-w-[12rem]">{children}</span>{action}</div>
);

const printDocs = async (ended, patientId) => {
  try {
    if (ended.report?.id) { const { data } = await api.get(`/reports/${ended.report.id}/document`); await downloadReportPDF(data); }
    if (ended.rxRefs?.length) {
      const { data } = await api.get(`/prescriptions/patient/${patientId}`);
      for (const rx of data.items.filter((r) => ended.rxRefs.includes(r.client_ref))) {
        const { data: doc } = await api.get(`/prescriptions/${rx.id}/document`); await downloadPrescriptionPDF(doc);
      }
    }
  } catch { toast.error("Impossible de préparer les documents. Réessayez dans un instant."); }
};

// Écran de fin : récapitulatif, patient suivant, retour.
export const FinishScreen = ({ ended, name, patientId, sex, next, onStartNext, onView, onHome }) => {
  const [receipt, setReceipt] = useState(false);
  const p = ended.pay;
  const start = ended.start ? new Date(ended.start) : null;
  const end = new Date(ended.end || Date.now());
  const docs = [ended.rxRefs?.length && "Ordonnance", ended.report && !["DRAFT"].includes(ended.report.status) && "compte rendu"].filter(Boolean);
  const who = sex === "F" ? "la patiente" : "le patient";
  const ofWho = sex === "F" ? "de la patiente" : "du patient";
  return (
    <div className="flex flex-col gap-4 max-w-[760px]" data-testid="consult-finished">
      <div className={`${card} px-6 py-8 text-center`}>
        <span className="mx-auto w-[60px] h-[60px] rounded-full bg-[#1F5FD1] text-white flex items-center justify-center"><Check className="w-7 h-7" strokeWidth={3} /></span>
        <h2 className="text-2xl font-semibold mt-4" data-testid="consult-finished-title">Consultation terminée</h2>
        <p className="text-sm text-[#5B6E85] mt-1" data-testid="consult-finished-times">{titleName(name)}, {end.toLocaleDateString("fr-FR", { day: "numeric", month: "long" })}{start ? `, de ${hhmm(start)} à ${hhmm(end)}` : `, terminée à ${hhmm(end)}`}</p>
      </div>
      <div className={`${card} px-5 py-4`}>
        <p className="font-semibold mb-1">Ce qui a été fait</p>
        {p ? <Done id="pay" action={!p.offline && <button type="button" onClick={() => setReceipt(true)} className={`${btnGhost} !min-h-[38px]`} data-testid="done-receipt-btn">Voir le reçu</button>}>
          {formatGNF(p.amount_gnf)} encaissés {p.method === "CASH" ? "en espèces" : `par ${METHOD_LABELS[p.method] || p.method}`}{p.change_gnf > 0 ? `, ${formatGNF(p.change_gnf)} rendus` : ""}{p.partial ? `, reste ${formatGNF((p.due_gnf || 0) - p.amount_gnf)} à payer` : ""}</Done>
          : <Done id="pay">{ended.mode === "paid" ? "Paiement déjà enregistré" : "Le patient paiera plus tard : la consultation reste « À encaisser » dans la Caisse"}</Done>}
        {docs.length > 0 && <Done id="docs" action={<button type="button" onClick={() => printDocs(ended, patientId)} className={`${btnGhost} !min-h-[38px]`} data-testid="done-print-btn">Imprimer</button>}>
          {docs.join(" et ")} {docs.length > 1 ? "envoyés" : docs[0] === "Ordonnance" ? "envoyée" : "envoyé"} dans l&apos;espace {ofWho}</Done>}
        {!ended.rxRefs?.length && <p className="text-sm text-[#5B6E85] py-1" data-testid="done-no-rx">Aucune ordonnance pour cette consultation</p>}
        {ended.followUp && <Done id="followup">Contrôle réservé le {fuText(ended.followUp)}, {who} est prévenu{sex === "F" ? "e" : ""}</Done>}
        {!ended.followUp && ended.control?.days > 0 && <Done id="followup">Contrôle conseillé dans {ended.control.label}, sans rendez-vous : {who} peut réserver depuis son espace</Done>}
        <Done id="record">Dossier mis à jour, consultation en lecture seule</Done>
      </div>
      {next && (
        <div className="rounded-2xl border border-[#C9D9F5] bg-[#F4F8FF] px-5 py-4 flex flex-wrap items-center gap-3" data-testid="consult-next-patient">
          <div className="flex-1 min-w-[12rem]">
            <p className="text-[13px] text-[#5B6E85]">{next.status === "ARRIVED" ? "Patient suivant, en salle d'attente" : "Prochain rendez-vous"}</p>
            <p className="text-lg font-semibold">{titleName(next.patient_name)}</p>
            <p className="text-[13px] text-[#5B6E85]">{hFmt(next.start_time)}{next.arrived_at ? `, arrivée à ${hhmm(new Date(next.arrived_at))}` : ""}</p>
          </div>
          <button type="button" onClick={() => onStartNext(next)} className={btnPri} data-testid="consult-next-start">Démarrer la consultation</button>
        </div>
      )}
      <div className="flex flex-wrap gap-2.5">
        <button type="button" onClick={onView} className={btnGhost} data-testid="consult-view-readonly">Voir la consultation</button>
        <button type="button" onClick={onHome} className={btnGhost} data-testid="consult-home">Retour à l&apos;accueil</button>
      </div>
      {receipt && p && <ReceiptDialog row={{ id: p.appointment_id, name, time: start ? hhmm(start) : "", fee: p.due_gnf || p.amount_gnf, paid: p.amount_gnf, completed: true }} invoices={[{ ...p, status: "SUCCESSFUL" }]} onClose={() => setReceipt(false)} />}
    </div>
  );
};
