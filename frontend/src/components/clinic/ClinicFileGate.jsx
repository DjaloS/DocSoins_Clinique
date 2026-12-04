import { useEffect, useState } from "react";
import api from "@/lib/api";

const OPEN = ["arrive", "prepare", "en_consultation", "retour_medecin"];

// Mode clinique : visite du jour du patient (salle d'attente ou prêt pour le médecin). Aucune visite n'est créée ici.
export const useClinicVisit = (patientId, enabled) => {
  const [v, setV] = useState(undefined);
  useEffect(() => {
    if (!enabled || !patientId) { setV(undefined); return; }
    setV(undefined);
    api.get("/clinic/doctor/queue").then(async ({ data }) => {
      const open = data.items.find((x) => x.patient_id === patientId && (OPEN.includes(x.status) || x.status === "services_en_cours"));
      if (open) return setV(open);
      const t = (await api.get("/clinic/doctor/today")).data;
      const done = [...t.appts, ...t.walkins].find((a) => a.patient_id === patientId && a.state === "termine");
      setV(done ? { status: "termine" } : null);
    }).catch(() => setV(null));
  }, [patientId, enabled]);
  return v;
};

export const canStart = (v) => !!v && OPEN.includes(v.status);

export const NoVisitNotice = ({ v }) => (v === undefined || canStart(v) || v?.status === "termine" ? null : (
  <div className="rounded-xl border border-[#F2C86A] bg-[#FFF4DC] px-4 py-3 text-sm font-semibold text-[#5C4510]" data-testid="patient-clinic-no-visit">
    {v ? "Le patient est actuellement aux services. La consultation reprendra à son retour." : "Le patient doit d'abord être enregistré à l'accueil."}
  </div>
));
