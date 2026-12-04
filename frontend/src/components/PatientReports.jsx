import { useEffect, useState } from "react";
import { FileDown } from "lucide-react";
import api from "@/lib/api";
import { formatDateFr, titleName } from "@/lib/format";
import { downloadReportPDF } from "@/lib/reportPdf";

// Espace patient : documents médicaux validés et signés par le médecin.
export const PatientReports = ({ patientId }) => {
  const [items, setItems] = useState([]);
  useEffect(() => { api.get(`/reports/patient/${patientId}`).then(({ data }) => setItems(data.items)).catch(() => {}); }, [patientId]);
  if (!items.length) return null;
  const pdf = async (id) => { const { data } = await api.get(`/reports/${id}/document`); downloadReportPDF(data); };
  return (
    <div className="mt-4 pt-4 border-t border-[#E2E8F0]" data-testid="patient-reports">
      <div className="text-xs font-semibold text-[#5A6E65] mb-2">DOCUMENTS MÉDICAUX</div>
      {items.map((r) => (
        <details key={r.id} className="rounded-xl bg-[#FAFBF9] p-3 mb-2" data-testid={`patient-report-${r.id}`}>
          <summary className="text-sm cursor-pointer min-h-[32px]"><b>{r.label}</b> · {formatDateFr(r.validated_at)} · {titleName(r.doctor_name)}</summary>
          {r.sections.map((s, i) => <p key={i} className="text-sm mt-1"><b className="text-[#0A6E4F]">{s.title} : </b>{s.content}</p>)}
          <button type="button" onClick={() => pdf(r.id)} className="mt-2 inline-flex items-center gap-1.5 px-3 min-h-[44px] rounded-xl border border-[#E2E8F0] text-sm" data-testid={`patient-report-pdf-${r.id}`}><FileDown className="w-4 h-4" />PDF</button>
        </details>
      ))}
    </div>
  );
};
