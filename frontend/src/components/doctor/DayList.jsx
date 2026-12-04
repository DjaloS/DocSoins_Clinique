import { useCallback, useEffect, useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import { titleName, hFmt } from "@/lib/format";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { StaffApptActions } from "@/components/StaffApptActions";
import { SendToPatientButton } from "@/components/SendToPatient";

const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const BAR = { consult: "bg-[#0B3A5C] text-white", ARRIVED: "bg-[#FFF4DC] text-[#5C4510] shadow-[inset_3px_0_0_#F2A516]", COMPLETED: "bg-[#EEF2F6] text-[#4E6178]",
  conf: "bg-[#E8EEF9] text-[#0B3A5C] shadow-[inset_3px_0_0_#1F5FD1]" };
const item = "w-full text-left px-3 py-2 min-h-[40px] rounded-lg text-sm font-semibold hover:bg-[#F4F8FF]";

const ApptMenu = ({ a, draft, onFile, onOpen, onChanged, clinic, onCall }) => {
  const act = async (fn, ok) => { try { await fn(); toast.success(ok); onChanged(); } catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); } };
  const live = ["PENDING", "CONFIRMED"].includes(a.status);
  return (
    <div className="flex flex-col" data-testid={`day-menu-${a.id}`}>
      <button type="button" className={item} onClick={() => onFile(a)} data-testid="day-menu-file">{a.status === "COMPLETED" ? "Voir la consultation" : "Ouvrir la fiche"}</button>
      {!clinic && live && <button type="button" className={item} onClick={() => act(() => api.patch(`/appointments/${a.id}/status`, { status: "ARRIVED" }), "Arrivée enregistrée")} data-testid="day-menu-arrived">Marquer arrivé</button>}
      {!clinic && ["ARRIVED", "CONFIRMED", "PENDING"].includes(a.status) && <button type="button" className={item} onClick={() => onOpen(a, draft?.step)} data-testid="day-menu-start">{draft ? "Reprendre" : "Démarrer"}</button>}
      {clinic && a.clinic && onCall && <div className="px-3 py-1.5">{onCall(a.clinic)}</div>}
      {live && <button type="button" className={item} onClick={() => act(() => api.post(`/appointments/${a.id}/remind`), "Rappel envoyé")} data-testid="day-menu-remind">Envoyer un rappel</button>}
      {live && <div className="px-2 py-1"><StaffApptActions appt={a} onChanged={onChanged} /></div>}
      {a.status === "COMPLETED" && <div className="px-2 py-1"><SendToPatientButton appointmentId={a.id} label="Envoyer au patient" testId="day-menu-send" /></div>}
    </div>
  );
};

// Vue Jour : une ligne par créneau, barre colorée selon l'état, « + Ajouter un rendez-vous » sur les créneaux libres.
export const DayList = ({ doctorId, appts = [], drafts, onFile, onOpen, onSlot, onChanged, mapAppt, clinic, onCall }) => {
  const [day, setDay] = useState(new Date());
  const [data, setData] = useState(null);
  const [menu, setMenu] = useState(null);
  const d = iso(day);
  const load = useCallback(() => api.get(`/schedules/${doctorId}/week`, { params: { start: d } }).then(({ data: w }) => setData(w.days.find((x) => x.date === d))).catch(() => setData({ items: [] })), [doctorId, d]);
  useEffect(() => { if (doctorId) load(); }, [load, doctorId]);
  const shift = (n) => { const x = new Date(day); x.setDate(x.getDate() + n); setDay(x); };
  const changed = () => { load(); onChanged(); };
  const slotRows = (data?.items || []).filter((it) => it.appointment || it.state === "free").map((it) => (it.appointment && mapAppt ? { ...it, appointment: mapAppt([it.appointment])[0] } : it));
  const times = new Set(slotRows.map((it) => it.slot.start_time));
  const extra = appts.filter((a) => a.date === d && !["CANCELLED", "RESCHEDULED"].includes(a.status) && !times.has(a.start_time))
    .map((a) => ({ slot: { id: `a-${a.id}`, start_time: a.start_time }, appointment: a }));
  const rows = [...slotRows, ...extra].sort((x, y) => x.slot.start_time.localeCompare(y.slot.start_time));
  return (
    <div data-testid="agenda-day">
      <div className="flex flex-wrap items-center gap-2 mb-3">
        <h2 className="text-base font-semibold first-letter:uppercase" data-testid="agenda-day-title">{day.toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" })}</h2>
        <div className="ml-auto flex items-center gap-1">
          <button type="button" onClick={() => shift(-1)} aria-label="Jour précédent" className="w-9 h-9 rounded-full hover:bg-[#E8EEF9] flex items-center justify-center" data-testid="agenda-day-prev"><ChevronLeft className="w-4 h-4" /></button>
          <button type="button" onClick={() => setDay(new Date())} className="min-h-[36px] px-3 rounded-full border border-[#DCE4EE] text-[13px] font-semibold" data-testid="agenda-day-today">Aujourd&apos;hui</button>
          <button type="button" onClick={() => shift(1)} aria-label="Jour suivant" className="w-9 h-9 rounded-full hover:bg-[#E8EEF9] flex items-center justify-center" data-testid="agenda-day-next"><ChevronRight className="w-4 h-4" /></button>
        </div>
      </div>
      {data && !rows.length && <p className="text-sm text-[#5B6E85] py-4" data-testid="agenda-day-empty">{data.closed_reason ? "Cabinet fermé ce jour-là." : "Aucun créneau ce jour-là."}</p>}
      {rows.map(({ slot, appointment: a }) => {
        const cls = a ? (drafts.has(a.patient_id) && a.status !== "COMPLETED" ? BAR.consult : BAR[a.status] || BAR.conf) : "";
        return (
          <div key={slot.id} className="flex items-center gap-3 py-1.5 border-b border-[#EEF2F6] last:border-b-0">
            <span className="w-[64px] shrink-0 text-sm font-semibold">{hFmt(slot.start_time)}</span>
            {a ? <Popover open={menu === a.id} onOpenChange={(o) => setMenu(o ? a.id : null)}><PopoverTrigger asChild><button type="button" className={`flex-1 min-h-[42px] rounded-[9px] px-3 text-left text-sm ${cls}`} data-testid={`day-appt-${a.id}`}>{titleName(a.patient_name)}{a.status === "COMPLETED" && <span className="float-right text-[12px] font-semibold" data-testid={`day-appt-done-${a.id}`}>Terminé</span>}</button></PopoverTrigger>
              <PopoverContent className="w-60 p-1.5" align="start"><ApptMenu a={a} clinic={clinic} onCall={onCall} draft={drafts.has(a.patient_id) ? { step: undefined } : null} onFile={onFile} onOpen={onOpen} onChanged={() => { setMenu(null); changed(); }} /></PopoverContent></Popover>
              : <button type="button" onClick={() => onSlot({ ...slot })} className="flex-1 min-h-[42px] rounded-[9px] px-3 text-left text-sm text-[#5B6E85] bg-[#F1F4F8] hover:bg-[#E8EEF9]" data-testid={`day-free-${slot.id}`}>+ Ajouter un rendez-vous</button>}
          </div>
        );
      })}
    </div>
  );
};
