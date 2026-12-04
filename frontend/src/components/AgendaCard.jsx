import { formatDateFr, statusText, statusBadgeClass, titleName, hFmt } from "@/lib/format";
import { SendToPatientButton } from "@/components/SendToPatient";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Mail } from "lucide-react";
import { StaffApptActions } from "@/components/StaffApptActions";
import { EditConsultButton } from "@/components/consult/ConsultVersions";
import { useConfig } from "@/context/ConfigContext";

// Carte de RDV de l'agenda médecin ; « Dossier » ouvre le DMP du patient (patient_id).
export const AgendaCard = ({ a, past, onChanged, onRemind, onOpen, onEdit }) => {
  const { config } = useConfig();
  const email = (config?.reminder_channels || ["email"]).includes("email");
  return (
  <div className={`bg-white rounded-2xl border p-4 flex items-center justify-between flex-wrap gap-3 ${past ? "border-[#E2E8F0] opacity-80" : "border-[#1F5FD1]/30"}`} data-testid={`agenda-card-${a.id}`}>
    <div>
      <div className={`font-heading font-semibold text-[#0B3A5C] flex items-center gap-2 flex-wrap ${a.status === "CANCELLED" ? "line-through opacity-70" : ""}`}>{titleName(a.patient_name)}
        {a.type === "WALK_IN" && <span className="text-xs font-medium rounded-full bg-[#EEF1F4] text-[#5B6B7A] px-2 py-0.5">Sans rendez-vous</span>}</div>
      <div className="text-sm text-[#5B6B7A]">{formatDateFr(a.date)} · {hFmt(a.start_time)} · {a.mode === "VIDEO" ? "Vidéo" : "Présentiel"}</div>
      {a.reason && a.reason !== "Sans rendez-vous" && <div className="text-xs text-[#5B6B7A] mt-1 italic">« {a.reason} »</div>}
      {a.status === "CANCELLED" && <div className="text-xs text-[#B42318] mt-1" data-testid={`agenda-cancel-reason-${a.id}`}>Annulé {a.cancelled_by === "patient" || a.cancelled_by === "patient_sms" ? "par le patient" : "par le cabinet"}{a.cancel_reason ? ` : ${a.cancel_reason}` : ""}{a.cancel_late ? " (moins de 2 h avant)" : ""}</div>}
    </div>
    <div className="flex items-center gap-2 flex-wrap">
      <Badge className={past && ["PENDING", "CONFIRMED"].includes(a.status) ? "bg-[#EEF1F4] text-[#5B6B7A] hover:bg-[#EEF1F4]" : statusBadgeClass(a.status)}>{past && ["PENDING", "CONFIRMED"].includes(a.status) ? "Passé" : statusText(a)}</Badge>
      {!past && <StaffApptActions appt={a} onChanged={onChanged} />}
      {!past && email && (
        <span className="flex flex-col items-start">
          <Button size="sm" variant="ghost" onClick={() => onRemind(a.id)} disabled={a.patient_has_email === false} className="min-h-[44px]" data-testid={`remind-${a.id}`}>
            <Mail className="w-4 h-4 mr-1" />Rappel par e-mail
          </Button>
          {a.patient_has_email === false && <span className="text-xs text-[#5B6B7A] px-3" data-testid={`remind-no-email-${a.id}`}>Pas d&apos;adresse e-mail</span>}
        </span>
      )}
      {past && onEdit && a.status === "COMPLETED" && <EditConsultButton appointmentId={a.id} onEdit={onEdit} />}
      {onEdit && a.status === "COMPLETED" && <SendToPatientButton appointmentId={a.id} />}
      <Button size="sm" variant="outline" onClick={() => onOpen(a)} disabled={!a.patient_id} className="min-h-[44px]" data-testid={`open-patient-${a.id}`}>Dossier</Button>
    </div>
  </div>
  );
};
