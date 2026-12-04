import api from "@/lib/api";
import { fmtDateTime } from "@/lib/clinic";
import { useLoad } from "@/components/clinic/ClinicUi";

const LINK = "min-h-[44px] inline-flex items-center px-2 text-sm font-semibold text-[#1F5FD1]";

// Bandeau d'alertes du médecin (résultats prêts, valeur critique, équivalent proposé, soin non fait, départ).
export const DoctorAlerts = () => {
  const { data, load } = useLoad(() => api.get("/clinic/alerts").then((r) => r.data.items), [], 20000);
  if (!data?.length) return null;
  return (
    <div className="mb-5 space-y-2" role="status" data-testid="doctor-alerts">
      {data.map((a) => <div key={a.id} className="flex flex-wrap items-center gap-2 rounded-xl border-2 border-[#1F5FD1] bg-[#EEF3FC] px-4 py-2" data-testid={`doctor-alert-${a.id}`}>
        <p className="flex-1 min-w-[200px] text-sm font-semibold text-[#0B3A5C]">{a.text} <span className="font-normal text-[#34506B]">· {fmtDateTime(a.at)}</span></p>
        {a.kind === "results" ? <a href={`/clinique?v=mes_patients&visit=${a.visit_id}&step=results`} className={LINK} data-testid={`doctor-alert-results-${a.id}`}>Lire les résultats</a>
          : a.kind === "equivalent" ? <a href="/clinique?v=echanges" className={LINK} data-testid={`doctor-alert-open-${a.id}`}>Répondre à la pharmacie</a>
            : <a href={`/clinique?v=mes_patients&visit=${a.visit_id}`} className={LINK} data-testid={`doctor-alert-open-${a.id}`}>Ouvrir la consultation</a>}
        <button type="button" onClick={() => api.post(`/clinic/alerts/${a.id}/read`).then(load).catch(() => {})} className="min-h-[44px] px-2 text-sm font-semibold text-[#34506B]" aria-label={`Marquer comme lue : ${a.text}`} data-testid={`doctor-alert-read-${a.id}`}>Lu</button>
      </div>)}
    </div>
  );
};
