import { useEffect, useState } from "react";
import api from "@/lib/api";
import { errText, fmtDateTime } from "@/lib/clinic";
import { Btn, Card, ErrorText } from "@/components/clinic/ClinicUi";

export const AuditView = () => {
  const [page, setPage] = useState(1);
  const [d, setD] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => { api.get(`/clinic/audit?page=${page}`).then(({ data }) => setD(data)).catch((e) => setErr(errText(e))); }, [page]);
  if (!d) return <ErrorText>{err}</ErrorText>;
  return (
    <Card testId="clinic-audit">
      <p className="text-[13px] text-[#5F7085] mb-3">Journal non modifiable : chaque action de l&apos;équipe, sans contenu médical. {d.total} entrée(s).</p>
      {d.items.map((i) => (
        <div key={i.id} className="flex flex-wrap gap-x-4 gap-y-1 py-2.5 border-b border-[#EEF2F6] last:border-0 text-sm" data-testid={`clinic-audit-row-${i.id}`}>
          <span className="w-[170px] text-[#5F7085]">{fmtDateTime(i.at)}</span>
          <span className="w-[200px] font-semibold text-[#0B3A5C]">{i.user_name}{i.role_labels.length > 0 && <span className="font-normal text-[#5F7085]"> · {i.role_labels.join(", ")}</span>}</span>
          <span className="flex-1 min-w-[200px] text-[#34506B]">{i.action}{i.target && ` : ${i.target}`}</span>
        </div>))}
      <div className="flex gap-2 mt-3">
        <Btn kind="ghost" disabled={page === 1} onClick={() => setPage(page - 1)} data-testid="clinic-audit-prev">Précédent</Btn>
        <Btn kind="ghost" disabled={page * 50 >= d.total} onClick={() => setPage(page + 1)} data-testid="clinic-audit-next">Suivant</Btn>
      </div>
    </Card>
  );
};
