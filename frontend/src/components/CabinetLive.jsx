import { useCallback, useEffect, useState } from "react";
import { Clock, Users } from "lucide-react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";

const chip = "min-h-[44px] px-3 rounded-xl border border-[#E2E8F0] bg-white text-sm font-semibold text-[#0B3A5C] hover:bg-[#E8EEF9]";

// Cabinet : retard annoncé (bandeau + bouton) et nombre de personnes en liste d'attente.
export const CabinetLive = ({ doctorId, control = true, testId = "cabinet-live", compact = false, startOpen = false }) => {
  const [s, setS] = useState(null);
  const [open, setOpen] = useState(startOpen);
  const load = useCallback(() => api.get("/live/cabinet", { params: doctorId ? { doctor_id: doctorId } : {} }).then(({ data }) => setS(data)).catch(() => {}), [doctorId]);
  useEffect(() => { load(); const t = setInterval(load, 60000); return () => clearInterval(t); }, [load]);
  const set = async (minutes) => {
    try {
      const { data } = await api.post("/live/cabinet/delay", { minutes, doctor_id: doctorId });
      setS({ ...s, delay_min: data.delay_min }); setOpen(false);
      toast.success(minutes ? "Retard annoncé : les patients du jour sont prévenus" : "Plus de retard annoncé");
    } catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
  };
  if (!s) return null;
  return (
    <div className={compact ? "relative" : "space-y-2"} data-testid={testId}>
      <div className="flex flex-wrap items-center gap-2">
        {s.delay_min > 0 && <span className="inline-flex items-center gap-1.5 rounded-xl bg-[#FFF4DC] text-[#8A5A00] text-sm font-semibold px-3 py-2" data-testid={`${testId}-delay`}><Clock className="w-4 h-4" />Retard annoncé : {s.delay_min} min</span>}
        {s.waitlist > 0 && <span className="inline-flex items-center gap-1.5 rounded-xl bg-[#E8EEF9] text-[#0B3A5C] text-sm font-semibold px-3 py-2" data-testid={`${testId}-waitlist`}><Users className="w-4 h-4" />Liste d&apos;attente : {s.waitlist} personne{s.waitlist > 1 ? "s" : ""}</span>}
        {control && !startOpen && <button type="button" onClick={() => setOpen(!open)} className={compact ? "min-h-[44px] px-1 text-sm font-semibold text-[#1F5FD1] whitespace-nowrap" : chip} data-testid={`${testId}-announce`}>Annoncer un retard</button>}
      </div>
      {control && open && <div className={`flex flex-wrap gap-2 ${compact ? "absolute left-0 sm:left-auto sm:right-0 top-full z-20 mt-1 w-64 max-w-[calc(100vw-2rem)] bg-white border border-[#E2E8F0] rounded-xl shadow-lg p-2" : ""}`} data-testid={`${testId}-choices`}>
        {[10, 15, 30, 45, 60].map((m) => <button key={m} type="button" onClick={() => set(m)} className={chip} data-testid={`${testId}-delay-${m}`}>{m} min</button>)}
        <button type="button" onClick={() => set(0)} className={`${chip} text-[#B42318]`} data-testid={`${testId}-delay-0`}>Plus de retard</button>
      </div>}
    </div>
  );
};

export const LateBadge = ({ a }) => (a.patient_late_min > 0 && ["PENDING", "CONFIRMED"].includes(a.status)
  ? <span className="text-xs font-semibold rounded-full bg-[#FFF4DC] text-[#8A5A00] px-2 py-0.5 whitespace-nowrap" data-testid={`late-badge-${a.id}`}>En retard : {a.patient_late_min} min</span> : null);
