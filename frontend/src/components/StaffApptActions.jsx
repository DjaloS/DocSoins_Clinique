import { useState } from "react";
import api, { formatApiErrorDetail } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { CalendarClock, XCircle, Loader2 } from "lucide-react";
import { toast } from "sonner";
import { RescheduleDialog } from "@/components/RescheduleDialog";

const REASONS = ["Médecin absent", "Urgence", "Cabinet fermé", "Autre"];

const CancelDialog = ({ appt, onClose, onDone }) => {
  const [reason, setReason] = useState("");
  const [detail, setDetail] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async () => {
    setBusy(true);
    try { await api.post(`/appointments/${appt.id}/staff-cancel`, { reason, detail }); toast.success("Rendez-vous annulé, le patient est prévenu par e-mail"); onDone(); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); } finally { setBusy(false); }
  };
  return (
    <Dialog open={!!appt} onOpenChange={(o) => !o && onClose()}>
      <DialogContent data-testid="staff-cancel-dialog">
        <DialogHeader><DialogTitle>Annuler le rendez-vous</DialogTitle>
          <DialogDescription>{appt?.patient_name}. Le créneau sera libéré et le patient recevra un e-mail pour choisir un autre créneau.</DialogDescription></DialogHeader>
        <div className="grid grid-cols-2 gap-2">{REASONS.map((r) => (
          <button key={r} type="button" onClick={() => setReason(r)} data-testid={`staff-cancel-reason-${r}`}
            className={`min-h-[44px] rounded-xl border text-sm font-semibold ${reason === r ? "bg-[#0B3A5C] text-white border-[#0B3A5C]" : "border-[#E2E8F0] text-[#0B3A5C]"}`}>{r}</button>))}</div>
        {reason === "Autre" && <input value={detail} onChange={(e) => setDetail(e.target.value)} maxLength={200} placeholder="Précisez"
          className="w-full h-11 rounded-xl border border-[#E2E8F0] px-3 text-sm" data-testid="staff-cancel-detail" />}
        <Button onClick={submit} disabled={!reason || busy} className="w-full bg-[#C92A2A] hover:bg-[#A61E1E]" data-testid="staff-cancel-confirm">
          {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : reason ? "Confirmer l'annulation" : "Choisissez le motif"}</Button>
      </DialogContent>
    </Dialog>
  );
};

export const StaffApptActions = ({ appt, onChanged }) => {
  const [moving, setMoving] = useState(null);
  const [cancelling, setCancelling] = useState(null);
  if (!["PENDING", "CONFIRMED"].includes(appt.status)) return null;
  return (
    <>
      <Button size="sm" variant="ghost" onClick={() => setMoving(appt)} data-testid={`staff-move-${appt.id}`}><CalendarClock className="w-4 h-4 mr-1" />Déplacer</Button>
      {appt.payment_status !== "PAID" && (
        <Button size="sm" variant="ghost" className="text-[#C92A2A]" onClick={() => setCancelling(appt)} data-testid={`staff-cancel-${appt.id}`}><XCircle className="w-4 h-4 mr-1" />Annuler</Button>
      )}
      <RescheduleDialog appt={moving} staff onClose={() => setMoving(null)} onDone={() => { setMoving(null); onChanged(); }} />
      <CancelDialog appt={cancelling} onClose={() => setCancelling(null)} onDone={() => { setCancelling(null); onChanged(); }} />
    </>
  );
};
