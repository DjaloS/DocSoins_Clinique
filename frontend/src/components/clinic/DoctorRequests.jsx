import { useState } from "react";
import api from "@/lib/api";
import { fmtTime } from "@/lib/clinic";
import { Card, Waiting } from "@/components/clinic/ClinicUi";
import { SERVICE_LABEL } from "@/components/clinic/ServiceReturns";
import { ShowMore, usePagedList } from "@/components/common/ShowWhenUseful";
import { pill } from "@/components/consult/ConsultLayout";

const SVC = [["", "Tous les services"], ["labo", "Laboratoire"], ["soins", "Soins"], ["pharmacie", "Pharmacie"]];

// « Suivi des demandes » du médecin en mode clinique : une ligne par demande, filtres, 8 lignes puis « Afficher plus », sans montant.
export const DoctorRequests = ({ onOpen }) => {
  const [svc, setSvc] = useState("");
  const [openOnly, setOpenOnly] = useState(false);
  const pg = usePagedList((offset, limit) => api.get("/clinic/doctor/requests", { params: { offset, limit, ...(svc ? { service: svc } : {}), ...(openOnly ? { open_only: true } : {}) } }).then((r) => r.data), `${svc}-${openOnly}`);
  const data = pg.items;
  if (!data) return <Waiting data={data} err="" load={pg.reload} />;
  const filtered = svc || openOnly;
  return (
    <div className="space-y-4 text-[#0B3A5C]" data-testid="doctor-requests">
      <h1 className="font-heading text-2xl font-bold">Suivi des demandes</h1>
      {(data.length > 0 || filtered) && <div className="flex flex-wrap gap-2" data-testid="doctor-requests-filters">
        {SVC.map(([k, l]) => <button key={k || "all"} type="button" onClick={() => setSvc(k)} className={pill(svc === k)} data-testid={`doctor-requests-filter-${k || "all"}`}>{l}</button>)}
        <button type="button" onClick={() => setOpenOnly(!openOnly)} aria-pressed={openOnly} className={pill(openOnly)} data-testid="doctor-requests-filter-open">En cours seulement</button></div>}
      {!data.length && <p className="text-[#34506B]" data-testid="doctor-requests-empty">{filtered ? "Aucune demande pour ce filtre" : "Aucune demande en cours"}</p>}
      {data.length > 0 && <Card>{data.map((r) => {
        const last = (r.history || []).slice(-1)[0];
        const undone = (r.doses || []).filter((d) => d.status === "non_fait");
        return <div key={r.id} className="flex flex-wrap items-center gap-x-3 gap-y-1.5 py-3 border-b border-[#EEF2F6] last:border-0" data-testid={`doctor-request-${r.id}`}>
          <p className="flex-[1_1_180px] min-w-0 font-semibold">{r.patient_name}<span className="font-normal text-[13px] text-[#5B6E85]"> · n° {r.tracking_number}</span></p>
          <p className="flex-[1_1_200px] min-w-0 text-[13px] text-[#34506B]">{SERVICE_LABEL[r.service]} · {r.lines.map((l) => l.name).join(", ")}
            {undone.map((d, i) => <span key={i} className="block font-semibold text-[#B42318]">Soin non réalisé : {d.reason}</span>)}</p>
          <span className="rounded-full px-2.5 py-1 text-[12.5px] font-semibold bg-[#E8EEF9] text-[#1A52B8] whitespace-nowrap" data-testid={`doctor-request-status-${r.id}`}>{r.status_label}{last?.at && ` · ${fmtTime(last.at)}`}</span>
          <button type="button" onClick={() => onOpen(r.visit_id)} className="min-h-[44px] px-4 rounded-xl border-[1.5px] border-[#1F5FD1] text-[#1F5FD1] text-sm font-semibold" data-testid={`doctor-request-open-${r.id}`}>Ouvrir la consultation</button>
        </div>;
      })}<ShowMore shown={data.length} total={pg.total} onMore={pg.more} busy={pg.busy} testId="doctor-requests-more" /></Card>}
    </div>
  );
};
