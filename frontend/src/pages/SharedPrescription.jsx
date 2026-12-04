import { useEffect, useState } from "react";
import { useParams, Link } from "react-router-dom";
import { FileDown, Loader2 } from "lucide-react";
import api, { formatApiErrorDetail } from "@/lib/api";
import { formatDateFr } from "@/lib/format";
import { posologyText } from "@/lib/posology";
import { downloadPrescriptionPDF } from "@/lib/prescriptionPdf";
import { DocSoinsLogo } from "@/components/DocSoinsLogo";
import { IntakePictos } from "@/components/rx/IntakePictos";
import { RxStatusBadge } from "@/components/rx/RxHistory";

// Lien sécurisé (72 h) envoyé au patient par SMS ou WhatsApp.
export default function SharedPrescription() {
  const { token } = useParams();
  const [rx, setRx] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api.get(`/prescriptions/shared/${token}`).then(({ data }) => setRx(data)).catch((e) => setError(formatApiErrorDetail(e.response?.data?.detail)));
  }, [token]);

  return (
    <div className="min-h-screen bg-[#F6FAF7] px-4 py-6">
      <div className="max-w-lg mx-auto">
        <Link to="/" className="inline-flex mb-5"><DocSoinsLogo size={30} testId="shared-rx-logo" /></Link>
        {error && <p className="bg-white rounded-2xl border border-[#E2E8F0] p-5 text-[#C92A2A]" data-testid="shared-rx-error">{error}</p>}
        {!rx && !error && <Loader2 className="w-6 h-6 animate-spin text-[#0A6E4F]" />}
        {rx && (
          <div className="bg-white rounded-2xl border border-[#E2E8F0] p-4 space-y-4" data-testid="shared-rx">
            <div>
              <p className="text-sm text-[#5A6E65]">{rx.clinic?.name}</p>
              <h1 className="font-heading font-bold text-xl text-[#1A2E26]">{rx.doctor?.name}</h1>
              <p className="text-sm text-[#5A6E65]">{rx.doctor?.specialty}</p>
            </div>
            <div className="flex flex-wrap items-center gap-2 text-sm">
              <span>Ordonnance du {formatDateFr(rx.created_at)} pour <b>{rx.patient_name}</b></span>
              <RxStatusBadge status={rx.status} />
            </div>
            {rx.valid_until && <p className="text-xs text-[#5A6E65]">Valable jusqu&apos;au {formatDateFr(rx.valid_until)} · {rx.renewals ? `renouvelable ${rx.renewals} fois` : "délivrable une seule fois"}</p>}
            <ul className="space-y-3">
              {rx.items.map((it, i) => (
                <li key={i} className="rounded-xl border border-[#E2E8F0] p-3" data-testid={`shared-rx-item-${i}`}>
                  <p className="font-semibold text-[#1A2E26]">{it.name}{it.form ? ` · ${it.form}` : ""}</p>
                  <p className="text-sm text-[#5A6E65] mb-2">{posologyText(it)}</p>
                  {it.intakes && <IntakePictos intakes={it.intakes} testId={`shared-rx-pictos-${i}`} />}
                  {it.instructions && <p className="text-sm mt-2">{it.instructions}</p>}
                </li>
              ))}
            </ul>
            <div className="grid grid-cols-2 gap-2">
              <button type="button" onClick={() => downloadPrescriptionPDF(rx, "a4")} className="inline-flex items-center justify-center gap-1.5 min-h-[48px] rounded-xl bg-[#0A6E4F] text-white text-sm" data-testid="shared-rx-pdf-a4"><FileDown className="w-4 h-4" />PDF A4</button>
              <button type="button" onClick={() => downloadPrescriptionPDF(rx, "a5")} className="inline-flex items-center justify-center gap-1.5 min-h-[48px] rounded-xl border border-[#0A6E4F] text-[#0A6E4F] text-sm" data-testid="shared-rx-pdf-a5"><FileDown className="w-4 h-4" />PDF A5</button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
