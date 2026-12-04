import { useState } from "react";
import { Siren, Loader2, KeyRound, ChevronDown } from "lucide-react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";

const btn = "inline-flex items-center gap-2 px-4 min-h-[48px] rounded-xl text-sm font-semibold disabled:opacity-40";

// Accès au dossier complet : code à 6 chiffres envoyé au patient par e-mail (15 min).
const CodeAccess = ({ patientId, onGranted }) => {
  const [sent, setSent] = useState(false);
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const run = async (fn) => { setBusy(true); try { await fn(); } catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); } finally { setBusy(false); } };
  const request = () => run(async () => { await api.post("/care/code/request", { patient_id: patientId }); setSent(true); toast.success("Code envoyé au patient par e-mail (valable 15 min)"); });
  const verify = () => run(async () => { await api.post("/care/code/verify", { patient_id: patientId, code }); toast.success("Accès accordé par le patient"); onGranted(); });
  return (
    <div className="flex flex-wrap gap-2 items-center">
      <button type="button" onClick={request} disabled={busy} className={`${btn} bg-[#1F5FD1] text-white`} data-testid="care-code-request">
        {busy && !sent ? <Loader2 className="w-4 h-4 animate-spin" /> : <KeyRound className="w-4 h-4" />}{sent ? "Renvoyer un code" : "Demander un code au patient"}</button>
      {sent && <>
        <input value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))} inputMode="numeric" placeholder="Code à 6 chiffres"
          className="min-h-[48px] w-40 rounded-xl border border-[#E2E8F0] px-3 text-sm" data-testid="care-code-input" />
        <button type="button" onClick={verify} disabled={busy || code.length !== 6} className={`${btn} border border-[#1F5FD1] text-[#1F5FD1] bg-white`} data-testid="care-code-verify">Valider le code</button></>}
    </div>
  );
};

// Bris de glace : motif obligatoire, enregistré et signalé au patient par e-mail.
export const EmergencyAccess = ({ patientId, onGranted, message }) => {
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async () => {
    setBusy(true);
    try { await api.post("/care/emergency", { patient_id: patientId, reason }); toast.success("Accès d'urgence ouvert pour 24 h. Le patient est informé par e-mail."); onGranted(); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); } finally { setBusy(false); }
  };
  return (
    <div className="space-y-3" data-testid="emergency-access">
      {message && <p className="text-sm text-[#0B3A5C] font-medium">{message}</p>}
      <textarea value={reason} onChange={(e) => setReason(e.target.value)} rows={2} placeholder="Motif de l'accès d'urgence (10 caractères minimum)"
        className="w-full rounded-xl border border-[#E2E8F0] p-3 text-sm" data-testid="emergency-reason" />
      <button type="button" onClick={submit} disabled={busy || reason.trim().length < 10} className={`${btn} bg-[#0B3A5C] text-white`} data-testid="emergency-submit">
        {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <Siren className="w-4 h-4" />}Accès d&apos;urgence (24 h)
      </button>
    </div>
  );
};

// Affiché quand le médecin n'a pas d'accès (ou un accès limité) au dossier : une seule ligne.
export const AccessRequest = ({ patientId, onGranted, limited }) => {
  const [urgent, setUrgent] = useState(false);
  const [sent, setSent] = useState(false);
  const [code, setCode] = useState("");
  const run = async (fn) => { try { await fn(); } catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); } };
  const request = () => run(async () => { await api.post("/care/code/request", { patient_id: patientId }); setSent(true); toast.success("Code envoyé au patient par e-mail (valable 15 min)"); });
  const verify = () => run(async () => { await api.post("/care/code/verify", { patient_id: patientId, code }); toast.success("Accès accordé par le patient"); onGranted(); });
  const askUrgent = () => { if (urgent || window.confirm("Ouvrir un accès d'urgence au dossier complet ? Le motif est enregistré dans le journal et le patient est prévenu.")) setUrgent(!urgent); };
  const sm = "min-h-[32px] px-3 rounded-lg text-[12.5px] font-semibold";
  return (
    <div className="rounded-xl border border-[#F2A516] bg-[#FFF8E8] px-3.5 py-2 mb-4 text-[#5C4510]" data-testid={limited ? "access-limited-banner" : "access-none-banner"}>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
        <p className="text-[13px] font-semibold flex-1 min-w-[14rem]">{limited ? "Accès limité : identité, motif, allergies et vos notes." : "Aucun lien de soin : dossier non accessible."}</p>
        {!sent ? <button type="button" onClick={request} className={`${sm} bg-[#1F5FD1] text-white`} data-testid="care-code-request">Demander un code au patient</button> : <>
          <input value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))} inputMode="numeric" placeholder="Code à 6 chiffres" className="min-h-[32px] w-32 rounded-lg border border-[#E2C88A] bg-white px-2 text-[12.5px]" data-testid="care-code-input" />
          <button type="button" onClick={verify} disabled={code.length !== 6} className={`${sm} bg-[#1F5FD1] text-white disabled:opacity-40`} data-testid="care-code-verify">Valider</button></>}
        <button type="button" onClick={askUrgent} className="text-[12px] text-[#5B6E85] underline min-h-[32px]" data-testid="emergency-toggle">Urgence</button>
      </div>
      {urgent && <div className="mt-2"><EmergencyAccess patientId={patientId} onGranted={onGranted} /></div>}
    </div>
  );
};
