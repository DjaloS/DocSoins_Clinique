import { useState } from "react";
import api, { formatApiErrorDetail } from "@/lib/api";
import { Clock, CheckCheck, AlertTriangle, Phone, Pencil } from "lucide-react";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { toast } from "sonner";

const FAILED = ["UNDELIVERED", "EXPIRED", "NO_NUMBER"];
const LABELS = {
  PENDING: "SMS en cours d'envoi", SIMULATED: "SMS en attente d'accusé", DELIVERED: "SMS distribué",
  UNDELIVERED: "SMS non distribué", EXPIRED: "SMS expiré", NO_NUMBER: "Numéro manquant",
};

// Indicateur discret d'accusé de réception SMS (DLR) à côté du téléphone du patient.
export const SmsStatus = ({ appt, onFixed }) => {
  const s = appt.sms_status;
  if (!s) return null;
  if (s === "DELIVERED") return <CheckCheck className="w-4 h-4 text-[#0A6E4F] shrink-0" aria-label={LABELS[s]} data-testid={`sms-status-delivered-${appt.id}`} />;
  if (!FAILED.includes(s)) return <Clock className="w-3.5 h-3.5 text-[#9AA9A2] shrink-0" aria-label={LABELS[s]} data-testid={`sms-status-pending-${appt.id}`} />;
  return <FailedSms appt={appt} label={LABELS[s]} onFixed={onFixed} />;
};

function FailedSms({ appt, label, onFixed }) {
  const [phone, setPhone] = useState(appt.patient_phone || "");
  const [busy, setBusy] = useState(false);
  const save = async () => {
    setBusy(true);
    try {
      await api.patch(`/patients/${appt.patient_id}/phone`, { phone });
      toast.success("Numéro corrigé");
      onFixed && onFixed();
    } catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
    finally { setBusy(false); }
  };
  return (
    <Popover>
      <PopoverTrigger asChild>
        <button type="button" onClick={(e) => e.stopPropagation()} className="min-w-[32px] min-h-[32px] flex items-center justify-center" aria-label={label} data-testid={`sms-status-failed-${appt.id}`}>
          <AlertTriangle className="w-4 h-4 text-[#C92A2A]" />
        </button>
      </PopoverTrigger>
      <PopoverContent className="w-72 space-y-3" onClick={(e) => e.stopPropagation()}>
        <p className="text-sm font-medium text-[#C92A2A]">{label}</p>
        {appt.patient_phone && (
          <a href={`tel:${appt.patient_phone}`} className="flex items-center gap-2 text-sm text-[#0A6E4F] font-medium min-h-[44px]" data-testid={`sms-call-${appt.id}`}>
            <Phone className="w-4 h-4" />Appeler {appt.patient_phone}
          </a>
        )}
        <div className="flex gap-2">
          <Input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="6XX XX XX XX" inputMode="tel" data-testid={`sms-fix-phone-input-${appt.id}`} />
          <Button size="icon" disabled={busy || !phone} onClick={save} className="bg-[#0A6E4F] hover:bg-[#00432A] shrink-0" aria-label="Corriger le numéro" data-testid={`sms-fix-phone-btn-${appt.id}`}><Pencil /></Button>
        </div>
      </PopoverContent>
    </Popover>
  );
}
