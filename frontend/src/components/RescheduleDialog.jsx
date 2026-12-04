import { useEffect, useState } from "react";
import api, { formatApiErrorDetail } from "@/lib/api";
import { formatDateFr, isPastSlot, hFmt } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { Loader2, CalendarClock } from "lucide-react";
import { toast } from "sonner";

const MIN_MS = 48 * 3600 * 1000;

export const RescheduleDialog = ({ appt, onClose, onDone, staff = false }) => {
  const [slots, setSlots] = useState(null);
  const [day, setDay] = useState("");
  const [picked, setPicked] = useState(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!appt) return;
    setSlots(null); setPicked(null);
    api.get("/slots", { params: { doctor_id: appt.doctor_id } }).then(({ data }) => {
      const now = Date.now();
      const future = data.items.filter((s) => new Date(`${s.date}T${s.start_time}:00Z`).getTime() - now > 0);
      setSlots(future);
      setDay(future[0]?.date || "");
    });
  }, [appt]);

  const days = slots ? [...new Set(slots.map((s) => s.date))] : [];

  const confirm = async () => {
    setSaving(true);
    try {
      await api.post(`/appointments/${appt.id}/${staff ? "staff-reschedule" : "reschedule"}`, { slot_id: picked.id });
      toast.success(`Rendez-vous déplacé au ${formatDateFr(picked.date)} à ${hFmt(picked.start_time)}`);
      onDone();
    } catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
    finally { setSaving(false); }
  };

  return (
    <Dialog open={!!appt} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-lg" data-testid="reschedule-dialog">
        <DialogHeader>
          <DialogTitle>Déplacer le rendez-vous</DialogTitle>
          <DialogDescription>{appt && `${appt.doctor_name}, actuellement le ${formatDateFr(appt.date)} à ${hFmt(appt.start_time)}. ${appt.payment_status === "PAID" ? "Votre paiement est conservé." : ""}`}</DialogDescription>
        </DialogHeader>
        {!slots ? <Loader2 className="w-5 h-5 animate-spin text-[#0A6E4F] mx-auto" /> : slots.length === 0 ? (
          <p className="text-sm text-[#5A6E65]" data-testid="reschedule-no-slots">Aucun créneau disponible pour ce médecin. Contactez le cabinet.</p>
        ) : (
          <>
            <div className="flex gap-2 overflow-x-auto pb-1" data-testid="reschedule-days">
              {days.map((d) => (
                <button key={d} onClick={() => { setDay(d); setPicked(null); }} data-testid={`reschedule-day-${d}`}
                  className={`px-3 py-1.5 rounded-lg text-sm whitespace-nowrap border transition-colors ${day === d ? "bg-[#0A6E4F] text-white border-[#0A6E4F]" : "border-[#E2E8F0] hover:border-[#0A6E4F]"}`}>
                  {formatDateFr(d)}
                </button>
              ))}
            </div>
            <div className="grid grid-cols-4 gap-2 mt-2" data-testid="reschedule-slots">
              {slots.filter((s) => s.date === day).map((s) => (
                <button key={s.id} onClick={() => !isPastSlot(s) && setPicked(s)} disabled={isPastSlot(s)} data-testid={`reschedule-slot-${s.id}`}
                  className={`min-h-[48px] py-2 rounded-lg text-sm font-mono-num border transition-colors ${isPastSlot(s) ? "bg-[#F3F6F4] text-[#B5C2BC] line-through cursor-not-allowed pointer-events-none" : picked?.id === s.id ? "bg-[#0A6E4F] text-white border-[#0A6E4F]" : "border-[#E2E8F0] hover:border-[#0A6E4F]"}`}>
                  {hFmt(s.start_time)}
                </button>
              ))}
            </div>
            {!staff && picked && new Date(`${picked.date}T${picked.start_time}:00Z`).getTime() - Date.now() < MIN_MS && (
              <p className="text-xs text-[#9A6D00]">Attention : ce nouveau créneau est dans moins de 48 h, il ne pourra plus être déplacé.</p>
            )}
            <Button onClick={confirm} disabled={!picked || saving} className="w-full bg-[#0A6E4F] hover:bg-[#00432A] mt-2" data-testid="reschedule-confirm-btn">
              {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : <><CalendarClock className="w-4 h-4 mr-2" />{picked ? `Confirmer le ${formatDateFr(picked.date)} à ${hFmt(picked.start_time)}` : "Choisissez un créneau"}</>}
            </Button>
          </>
        )}
      </DialogContent>
    </Dialog>
  );
};
