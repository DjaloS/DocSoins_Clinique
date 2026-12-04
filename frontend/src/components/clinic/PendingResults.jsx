import { useState } from "react";
import api from "@/lib/api";
import { fmtDateTime } from "@/lib/clinic";
import { Btn, Card, useLoad } from "@/components/clinic/ClinicUi";
import { ResultsTab } from "@/components/clinic/VisitTabs";

// « Suivi des demandes » : résultats attendus pour des patients déjà partis.
export const PendingResults = () => {
  const { data, load } = useLoad(() => api.get("/clinic/doctor/pending-results").then((r) => r.data.items), [], 30000);
  const [open, setOpen] = useState(null);
  if (!data?.length) return null;
  const seen = (f) => api.post(`/clinic/doctor/pending-results/${f.id}/seen`).then(load).catch(() => {});
  return (
    <Card testId="pending-results" className="space-y-2">
      <h2 className="font-heading text-lg font-bold text-[#0B3A5C]">Suivi des demandes ({data.length})</h2>
      {data.map((f) => <div key={f.id} className="py-2 border-b border-[#EEF2F6] last:border-0 space-y-2" data-testid={`pending-${f.id}`}>
        <div className="flex flex-wrap items-center gap-2">
          <p className="flex-1 min-w-[200px] text-sm text-[#34506B]"><b className="text-[#0B3A5C]">{f.tracking_number}</b> · {f.patient_name} · parti le {fmtDateTime(f.left_at)}<br />
            {f.requests.map((r) => `${r.lines.join(", ")} : ${r.status_label}`).join(" · ")}</p>
          <span className={`rounded-full px-2.5 py-1 text-[12.5px] font-semibold ${f.result_ready ? "bg-[#0B3A5C] text-white" : "bg-[#E8EEF9] text-[#1A52B8]"}`} data-testid={`pending-state-${f.id}`}>{f.result_ready ? "Résultat prêt" : "Résultat attendu"}</span>
          <Btn kind="ghost" onClick={() => setOpen(open === f.id ? null : f.id)} data-testid={`pending-open-${f.id}`}>{open === f.id ? "Masquer" : "Voir les résultats"}</Btn>
          {f.result_ready && <Btn kind="ghost" onClick={() => seen(f)} data-testid={`pending-seen-${f.id}`}>Vu, retirer du suivi</Btn>}
        </div>
        {open === f.id && <ResultsTab visitId={f.visit_id} />}
      </div>)}
    </Card>
  );
};
