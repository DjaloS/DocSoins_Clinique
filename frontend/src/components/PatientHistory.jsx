import { useEffect, useState } from "react";
import api, { formatApiErrorDetail } from "@/lib/api";
import { formatGNF, formatDateFr, STATUS_LABELS, METHOD_LABELS, statusText, deliveryText, hFmt } from "@/lib/format";
import { SendToPatientButton } from "@/components/SendToPatient";
import { History, CalendarCheck, Wallet, Pill } from "lucide-react";
import { MethodLogo, PaymentStatusBadge } from "@/components/PaymentBadges";

const Section = ({ icon: Icon, title, empty, items, render, testId }) => (
  <div data-testid={testId}>
    <div className="flex items-center gap-1.5 text-xs font-semibold text-[#5A6E65] mb-1.5"><Icon className="w-3.5 h-3.5" />{title}</div>
    {items.length === 0 ? <p className="text-xs text-[#5A6E65]">{empty}</p> : (
      <ul className="space-y-1">{items.map((it) => <li key={it.id} className="text-sm bg-white rounded-lg border border-[#E2E8F0] px-3 py-1.5">{render(it)}</li>)}</ul>
    )}
  </div>
);

export const PatientHistory = ({ patientId, doctorId }) => {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    setData(null); setError("");
    api.get(`/patients/${patientId}/history`, { params: doctorId ? { doctor_id: doctorId } : {} })
      .then(({ data: d }) => setData(d))
      .catch((e) => setError(formatApiErrorDetail(e.response?.data?.detail)));
  }, [patientId, doctorId]);

  return (
    <div className="bg-[#FAFBF9] rounded-xl border border-[#E2E8F0] p-4 mb-4 space-y-3" data-testid="patient-history">
      <h4 className="font-heading font-semibold text-[#1A2E26] flex items-center gap-2"><History className="w-4 h-4 text-[#0A6E4F]" />Historique du patient (votre cabinet)</h4>
      {error && <p className="text-sm text-[#C92A2A]" data-testid="patient-history-error">{error}</p>}
      {!data && !error && <p className="text-xs text-[#5A6E65]">Chargement…</p>}
      {data && (
        <>
          <Section icon={CalendarCheck} title="Derniers rendez-vous" empty="Aucun rendez-vous dans ce cabinet." items={data.appointments} testId="history-appointments"
            render={(a) => <span className="flex flex-wrap items-center gap-2">{formatDateFr(a.date)} · <span className="font-mono-num">{hFmt(a.start_time)}</span> · {statusText(a)} · <span className="text-xs text-[#5A6E65]">{a.payment_status === "PAID" ? "Payé" : "Non payé"}</span>{a.status === "COMPLETED" && <SendToPatientButton appointmentId={a.id} testId={`history-send-open-${a.id}`} className="min-h-[36px] px-3 text-xs" />}{a.last_delivery && <span className="w-full text-xs text-[#5B6B7A]" data-testid={`appt-delivery-${a.id}`}>{deliveryText(a.last_delivery)}</span>}</span>} />
          <Section icon={Wallet} title="Derniers paiements" empty="Aucun paiement dans ce cabinet." items={data.invoices} testId="history-invoices"
            render={(i) => <span className="flex flex-wrap items-center gap-2"><MethodLogo method={i.method} />{formatDateFr(i.date)} · {METHOD_LABELS[i.method]} · <span className="font-mono-num font-semibold">{formatGNF(i.amount_gnf)}</span><PaymentStatusBadge status={i.status} /></span>} />
          {data.prescriptions && (
            <Section icon={Pill} title="Dernières ordonnances" empty="Aucune ordonnance dans ce cabinet." items={data.prescriptions} testId="history-prescriptions"
              render={(p) => <span><span className="font-mono-num text-xs">{p.code}</span> · {formatDateFr(p.created_at)} · {p.items.map((it) => it.name).join(", ")}</span>} />
          )}
        </>
      )}
    </div>
  );
};
