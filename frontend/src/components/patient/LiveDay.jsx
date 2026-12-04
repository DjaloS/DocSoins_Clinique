import { useEffect, useState } from "react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import { hFmt } from "@/lib/format";

const chip = "min-h-[44px] px-4 rounded-xl border border-[#E2E8F0] text-sm font-semibold text-[#0B3A5C] hover:bg-[#E8EEF9]";

// Jour J : patients avant vous, passage estimé, retard du cabinet (mis à jour chaque minute).
export const LiveDay = ({ a }) => {
  const [s, setS] = useState(null);
  const [asking, setAsking] = useState(false);
  useEffect(() => {
    const load = () => api.get(`/live/appointment/${a.id}`).then(({ data }) => setS(data)).catch(() => {});
    load();
    const t = setInterval(load, 60000);
    return () => clearInterval(t);
  }, [a.id]);
  if (!s?.live) return null;
  const send = async (minutes) => {
    try { const { data } = await api.post(`/live/appointment/${a.id}/late`, { minutes }); setS({ ...s, my_late_min: data.my_late_min }); setAsking(false); toast.success("Le cabinet est prévenu"); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
  };
  return (
    <div className="mt-3 rounded-xl bg-white text-[#0B3A5C] p-4 text-center" data-testid="live-day">
      <p className="text-sm text-[#5F7085]">Patients avant vous</p>
      <p className="font-heading text-5xl font-bold text-[#1F5FD1] leading-tight" data-testid="live-ahead">{s.ahead}</p>
      <p className="text-sm mt-1" data-testid="live-estimate">Passage estimé vers <b>{hFmt(s.estimate)}</b></p>
      {s.delay_min > 0 && <p className="mt-2 rounded-lg bg-[#FFF4DC] text-[#8A5A00] text-sm font-semibold px-3 py-2" data-testid="live-delay">Retard annoncé par le cabinet : {s.delay_min} min</p>}
      <p className="text-xs text-[#5F7085] mt-2" data-testid="live-updated">Mis à jour à {hFmt(s.updated_at)}</p>
      {["PENDING", "CONFIRMED"].includes(a.status) && (s.my_late_min
        ? <p className="mt-3 text-sm font-semibold text-[#8A5A00]" data-testid="live-my-late">Cabinet prévenu : retard de {s.my_late_min} min</p>
        : asking ? <div className="mt-3 flex flex-wrap justify-center gap-2" data-testid="live-late-choices">
            {[10, 20, 30].map((m) => <button key={m} type="button" onClick={() => send(m)} className={chip} data-testid={`live-late-${m}`}>{m} min</button>)}
            <button type="button" onClick={() => setAsking(false)} className="min-h-[44px] px-3 text-sm text-[#5F7085]" data-testid="live-late-cancel">Annuler</button></div>
          : <button type="button" onClick={() => setAsking(true)} className={`${chip} mt-3 w-full`} data-testid="live-late-btn">Prévenir le cabinet : j&apos;aurai du retard</button>)}
    </div>
  );
};
