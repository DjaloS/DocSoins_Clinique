import { useCallback, useEffect, useState } from "react";
import { Share2, Eye, Loader2, ShieldCheck, Link2 } from "lucide-react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import { formatDateFr, titleName, dateDMY } from "@/lib/format";
import { useAuth } from "@/context/AuthContext";

const BASIS = { share: "Accord de votre part", code: "Code donné par vous", emergency: "Accès d'urgence", created: "Médecin qui a créé votre dossier",
  appointment: "Accord à la prise de rendez-vous", oral: "Accord oral à l'accueil", walk_in: "Accueil sans rendez-vous", managed: "Dossier géré par le médecin", revoked: "Accès retiré" };
const time = (iso) => (iso ? new Date(iso).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" }) : "");
const box = "bg-white rounded-2xl border border-[#E2E8F0] p-4";

// Bouton sur la fiche publique d'un médecin : partager / retirer l'accès à son dossier.
export const ShareRecordButton = ({ doctorId }) => {
  const { user } = useAuth();
  const [shared, setShared] = useState(null);
  useEffect(() => {
    if (user?.role !== "patient") return;
    api.get("/care/shares").then(({ data }) => setShared(data.items.some((s) => s.doctor_id === doctorId && s.revocable))).catch(() => {});
  }, [user, doctorId]);
  if (user?.role !== "patient" || shared === null) return null;
  const toggle = async () => {
    try {
      if (shared) await api.delete(`/care/shares/${doctorId}`); else await api.post("/care/shares", { doctor_id: doctorId });
      setShared(!shared); toast.success(shared ? "Accès à votre dossier retiré" : "Dossier partagé avec ce médecin");
    } catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
  };
  return (
    <button type="button" onClick={toggle} className="w-full mt-3 inline-flex items-center justify-center gap-2 min-h-[48px] rounded-xl border border-[#1F5FD1] text-[#1F5FD1] text-sm font-semibold" data-testid="share-record-btn">
      <Share2 className="w-4 h-4" />{shared ? "Retirer l'accès à mon dossier" : "Partager mon dossier avec ce médecin"}
    </button>
  );
};

const AccessRow = ({ s, onRevoke }) => (
  <div className="flex flex-wrap items-center gap-3 border-t border-[#EEF1F5] py-3" data-testid={`access-${s.doctor_id}-${s.basis}`}>
    <div className="flex-1 min-w-[200px]">
      <p className="text-sm text-[#0B3A5C]"><b>{titleName(s.doctor_name)}</b>{s.specialty ? ` · ${s.specialty}` : ""}</p>
      <p className="text-xs text-[#5F7085] mt-0.5">
        <span className={`inline-block rounded-full px-2 py-0.5 mr-1.5 font-semibold ${s.basis === "emergency" ? "bg-[#FFE7B0] text-[#0B3A5C]" : s.level === "limited" ? "bg-[#EEF1F5] text-[#0B3A5C]" : "bg-[#E8EEF9] text-[#1F5FD1]"}`}>{s.level === "pending" ? "Accord donné" : s.level === "limited" && s.basis === "appointment" ? "Rendez-vous pris, accès limité" : BASIS[s.basis] || s.basis}</span>
        {s.level === "pending" ? <span data-testid={`access-pending-${s.doctor_id}`}>Accès complet à partir du {dateDMY(s.consent_from).slice(0, 5)}, jour de votre rendez-vous</span>
          : <>depuis le {formatDateFr(s.since)}{s.expires_at ? ` · jusqu'au ${formatDateFr(s.expires_at)} ${time(s.expires_at)}` : ""}</>}
      </p>
      {s.reason && <p className="text-xs text-[#5F7085] mt-1">Motif : {s.reason}</p>}
      {s.level === "limited" && <p className="text-xs text-[#5F7085] mt-1">Accès limité : identité, motif du rendez-vous, allergies et ce que ce médecin écrit lui-même.</p>}
    </div>
    {s.revocable && <button type="button" onClick={() => onRevoke(s)} className="px-4 min-h-[44px] rounded-xl border border-[#E2E8F0] text-sm font-semibold text-[#B42318] hover:bg-[#FDECEC]" data-testid={`access-revoke-${s.doctor_id}`}>{s.level === "pending" ? "Retirer l'accord" : "Retirer l'accès"}</button>}
  </div>
);

// Espace patient : « Qui peut voir mon dossier ».
export const CareAccess = () => {
  const [items, setItems] = useState(null);
  const load = useCallback(() => { api.get("/care/shares").then(({ data }) => setItems(data.items)).catch(() => setItems([])); }, []);
  useEffect(() => { load(); }, [load]);
  const revoke = async (s) => {
    if (!window.confirm(`Retirer l'accès de ${titleName(s.doctor_name)} à votre dossier ?`)) return;
    try { const { data } = await api.delete(`/care/shares/${s.doctor_id}`); setItems(data.items); toast.success("Accès retiré immédiatement. Un e-mail de confirmation vous a été envoyé."); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
  };
  if (items === null) return <Loader2 className="w-5 h-5 animate-spin text-[#1F5FD1]" />;
  const full = items.filter((s) => s.level === "full");
  const limited = items.filter((s) => s.level !== "full");
  return (
    <div className="space-y-4 max-w-3xl" data-testid="care-access">
      <section className={box}>
        <h3 className="font-heading font-semibold text-[#0B3A5C] flex items-center gap-2" data-testid="access-full-title"><ShieldCheck className="w-4 h-4 text-[#1F5FD1]" />Médecins autorisés ({full.length})</h3>
        <p className="text-xs text-[#5F7085] mt-1 mb-2">Ils voient votre dossier complet. Le retrait est immédiat.</p>
        {full.length === 0 && <p className="text-sm text-[#5F7085] py-2" data-testid="access-full-empty">Aucun médecin pour l&apos;instant.</p>}
        {full.map((s) => <AccessRow key={`${s.doctor_id}-${s.basis}`} s={s} onRevoke={revoke} />)}
      </section>
      <section className={box}>
        <h3 className="font-heading font-semibold text-[#0B3A5C] flex items-center gap-2"><Eye className="w-4 h-4 text-[#1F5FD1]" />Médecins avec un accès limité</h3>
        <p className="text-xs text-[#5F7085] mt-1 mb-2">Sans votre accord, un rendez-vous ne donne pas accès au dossier complet. Vous pouvez donner cet accord en cochant la case au moment de réserver, avec « Partager mon dossier » sur la fiche du médecin, ou avec le code reçu par e-mail. Vous pouvez retirer un accès à tout moment.</p>
        {limited.length === 0 && <p className="text-sm text-[#5F7085] py-2" data-testid="access-limited-empty">Aucun.</p>}
        {limited.map((s) => <AccessRow key={s.doctor_id} s={s} onRevoke={revoke} />)}
      </section>
    </div>
  );
};

// Espace patient : « Historique des consultations de mon dossier ».
export const AccessHistory = () => {
  const [log, setLog] = useState(null);
  useEffect(() => { api.get("/care/access-log").then(({ data }) => setLog(data.items)).catch(() => setLog([])); }, []);
  if (log === null) return <Loader2 className="w-5 h-5 animate-spin text-[#1F5FD1]" />;
  return (
    <section className={box} data-testid="access-history">
      <h3 className="font-heading font-semibold text-[#0B3A5C] mb-3">Historique des accès</h3>
      {log.length === 0 && <p className="text-sm text-[#5F7085]" data-testid="access-log-empty">Aucun accès à votre dossier pour l&apos;instant.</p>}
      <ul className="divide-y divide-[#EEF1F5]">
        {log.map((l, i) => (
          <li key={i} className={`py-2.5 text-sm flex flex-wrap gap-x-3 gap-y-1 ${l.basis === "emergency" ? "bg-[#FFF8E6] -mx-2 px-2 rounded-lg" : ""}`} data-testid={`access-log-${i}`}>
            <span className="text-[#5F7085] w-36 shrink-0">{formatDateFr(l.at)} à {time(l.at)}</span>
            <span className="flex-1 min-w-[180px] text-[#0B3A5C]"><b>{titleName(l.doctor_name)}</b> · {l.what || "Dossier médical"}
              <span className="text-[#5F7085]"> · {BASIS[l.basis] || l.basis}{l.reason ? `, motif : ${l.reason}` : ""}</span></span>
          </li>
        ))}
      </ul>
    </section>
  );
};

// Dossier créé par un médecin avec le même téléphone : rattachement avec un code remis au cabinet.
export const ClaimBanner = () => {
  const [c, setC] = useState(null);
  const [sent, setSent] = useState(false);
  const [code, setCode] = useState("");
  useEffect(() => { api.get("/patients/claim").then(({ data }) => setC(data.candidate)).catch(() => {}); }, []);
  if (!c) return null;
  const request = async () => { try { await api.post("/patients/claim/request"); setSent(true); toast.success(`Code envoyé à ${titleName(c.doctor_name)}`); } catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); } };
  const verify = async () => { try { await api.post("/patients/claim/verify", { code }); toast.success("Dossier rattaché à votre compte"); window.location.reload(); } catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); } };
  return (
    <div className="rounded-2xl border border-[#1F5FD1]/30 bg-[#EEF3FC] p-4 mb-6" data-testid="claim-banner">
      <p className="text-sm text-[#0B3A5C] flex items-center gap-2"><Link2 className="w-4 h-4 text-[#1F5FD1]" /><b>{titleName(c.doctor_name)}</b> a créé un dossier avec votre numéro de téléphone.</p>
      <p className="text-xs text-[#5F7085] mt-1">Pour le rattacher à votre compte, demandez un code : il est envoyé à ce médecin, qui vous le donne après avoir vérifié votre identité.</p>
      <div className="flex flex-wrap gap-2 mt-3">
        {!sent ? <button type="button" onClick={request} className="min-h-[44px] px-4 rounded-xl bg-[#1F5FD1] text-white text-sm font-semibold" data-testid="claim-request">Demander un code</button> : <>
          <input value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))} inputMode="numeric" placeholder="Code à 6 chiffres" className="min-h-[44px] w-40 rounded-xl border border-[#E2E8F0] px-3 text-sm" data-testid="claim-code" />
          <button type="button" onClick={verify} disabled={code.length !== 6} className="min-h-[44px] px-4 rounded-xl bg-[#1F5FD1] text-white text-sm font-semibold disabled:opacity-40" data-testid="claim-verify">Rattacher</button></>}
      </div>
    </div>
  );
};
