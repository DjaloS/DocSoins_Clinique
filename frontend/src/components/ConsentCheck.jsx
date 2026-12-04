import { useEffect, useState } from "react";
import api from "@/lib/api";
import { titleName } from "@/lib/format";
import { ShieldCheck } from "lucide-react";

// État de l'accord : affiché seulement si le patient a déjà un dossier et que ce médecin n'y a pas accès.
export const useConsentState = (doctorId, patientId, enabled = true) => {
  const [st, setSt] = useState(null);
  useEffect(() => {
    setSt(null);
    if (!enabled || !doctorId) return;
    api.get("/care/consent-state", { params: { doctor_id: doctorId, patient_id: patientId || undefined } })
      .then(({ data }) => setSt(data)).catch(() => setSt(null));
  }, [doctorId, patientId, enabled]);
  return st;
};

export const ConsentCheck = ({ state, doctorName, checked, onChange, oral = false }) => {
  if (!state) return null;
  if (state.has_access) {
    return oral ? null : (
      <p className="text-sm text-[#0B3A5C] bg-[#E8EEF9] rounded-xl p-3 flex gap-2" data-testid="consent-already">
        <ShieldCheck className="w-4 h-4 mt-0.5 shrink-0" />Le {titleName(doctorName)} a déjà accès à votre dossier. Vous pouvez gérer les accès dans votre espace.</p>
    );
  }
  if (!state.show) return null;
  return (
    <label className="flex items-start gap-3 rounded-xl border border-[#E2E8F0] bg-white p-3 text-sm text-[#0B3A5C] cursor-pointer" data-testid={oral ? "oral-consent" : "record-consent"}>
      <input type="checkbox" className="mt-1 w-4 h-4 accent-[#1F5FD1]" checked={checked} onChange={(e) => onChange(e.target.checked)}
        data-testid={oral ? "oral-consent-checkbox" : "record-consent-checkbox"} />
      <span>{oral ? "Le patient est présent et donne son accord."
        : `Partager mon dossier médical avec ${titleName(doctorName)}`}
        <span className="block text-xs text-[#5F7085] mt-1">{oral ? "Accès complet, sans code. Votre nom, la date et l'heure sont enregistrés."
          : "Accès complet pendant 6 mois, à partir du jour du rendez-vous. Vous pouvez le retirer à tout moment dans votre espace."}</span></span>
    </label>
  );
};

export const CONSENT_BASES = ["appointment", "oral"];

export const ConsentNotice = () => null;

export const PatientHistoryNote = ({ patientId }) => {
  const [h, setH] = useState(null);
  useEffect(() => { if (patientId) api.get(`/appointments/patient-history/${patientId}`).then(({ data }) => setH(data)).catch(() => {}); }, [patientId]);
  if (!h || (!h.late_cancellations && !h.no_shows)) return null;
  return <p className="text-xs text-[#5F7085] mb-3" data-testid="patient-history-note">Information : {h.late_cancellations} annulation{h.late_cancellations > 1 ? "s" : ""} tardive{h.late_cancellations > 1 ? "s" : ""} (moins de 2 h avant) · {h.no_shows} absence{h.no_shows > 1 ? "s" : ""}.</p>;
};
