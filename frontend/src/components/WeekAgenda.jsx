import { useCallback, useEffect, useState } from "react";
import api from "@/lib/api";
import { formatDateFr, titleName } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { ChevronLeft, ChevronRight, Loader2, Video } from "lucide-react";
import { StaffBookingDialog } from "@/components/StaffBookingDialog";
import { StaffApptActions } from "@/components/StaffApptActions";

const DAYS = ["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"];
const DAY_LONG = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"];
const MONTH_LONG = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"];
const hh = (t) => `${Number(t.slice(0, 2))} h ${t.slice(3, 5)}`;
const iso = (d) => d.toISOString().slice(0, 10);
const shift = (s, n) => { const d = new Date(`${s}T00:00:00Z`); d.setUTCDate(d.getUTCDate() + n); return iso(d); };
const STYLE = {
  free: "bg-[#E8EEF9] text-[#1F5FD1] hover:bg-[#D6E2F7] border-[#1F5FD1]/30",
  booked: "bg-[#FDECEC] text-[#C92A2A] hover:bg-[#F9D6D6] border-[#C92A2A]/30",
  past: "bg-[#F3F4F3] text-[#9AA6A0] border-transparent cursor-default",
};

const Legend = () => (
  <div className="flex gap-3 text-xs text-[#5A6E65]">
    {[["Libre", "bg-[#E8EEF9] border-[#1F5FD1]/30"], ["Pris", "bg-[#FDECEC] border-[#C92A2A]/30"], ["Fermé / passé", "bg-[#F3F4F3]"]].map(([l, c]) => (
      <span key={l} className="flex items-center gap-1"><span className={`w-3 h-3 rounded border ${c}`} />{l}</span>
    ))}
  </div>
);

// Téléphone : un jour à la fois, grands créneaux pleine largeur (44 px minimum).
const DayList = ({ week, day, setDay, onShift, onClick }) => {
  const d = week.days.find((x) => x.date === day) || week.days[0];
  const todayIso = iso(new Date());
  const move = (n) => { const next = shift(d.date, n); if (week.days.some((x) => x.date === next)) setDay(next); else onShift(n, next); };
  return (
    <div className="md:hidden space-y-3" data-testid="day-agenda">
      <div className="flex items-center justify-between">
        <button type="button" onClick={() => move(-1)} className="w-11 h-11 rounded-xl hover:bg-[#EEF1F5] flex items-center justify-center" aria-label="Jour précédent" data-testid="day-prev"><ChevronLeft className="w-5 h-5" /></button>
        <div className="text-center"><p className="font-heading font-bold text-[#0B3A5C]" data-testid="day-title">{DAY_LONG[d.weekday]} {Number(d.date.slice(8, 10))} {MONTH_LONG[Number(d.date.slice(5, 7)) - 1]}</p>
          {d.date === todayIso ? <p className="text-xs text-[#5F7085]">Aujourd&apos;hui</p> : <button type="button" onClick={() => onShift(0, todayIso)} className="text-xs text-[#1F5FD1] font-semibold" data-testid="day-today">Revenir à aujourd&apos;hui</button>}</div>
        <button type="button" onClick={() => move(1)} className="w-11 h-11 rounded-xl hover:bg-[#EEF1F5] flex items-center justify-center" aria-label="Jour suivant" data-testid="day-next"><ChevronRight className="w-5 h-5" /></button>
      </div>
      <div className="grid grid-cols-7 gap-1" data-testid="day-strip">{week.days.map((x) => (
        <button key={x.date} type="button" onClick={() => setDay(x.date)} className={`min-h-[52px] rounded-xl flex flex-col items-center justify-center text-xs ${x.date === d.date ? "bg-[#1F5FD1] text-white" : "text-[#0B3A5C]"}`} data-testid={`day-strip-${x.date}`}>
          <span>{DAYS[x.weekday][0]}</span><span className="font-heading font-bold text-base">{Number(x.date.slice(8, 10))}</span></button>))}</div>
      {d.closed_reason && d.items.length === 0 ? <p className="rounded-xl bg-[#F3F4F3] text-[#5F7085] text-sm px-4 py-3" data-testid="day-closed">Fermé : {d.closed_reason}</p>
        : d.items.length === 0 ? <p className="rounded-xl bg-[#F3F4F3] text-[#5F7085] text-sm px-4 py-3">Aucun créneau ce jour</p>
        : <div className="space-y-1.5">{d.items.map((it) => {
          const a = it.appointment;
          const cls = a ? "bg-[#0B3A5C] text-white" : it.state === "free" ? "bg-[#E8EEF9] text-[#0B3A5C]" : "bg-[#F3F4F3] text-[#9AA6A0]";
          return (
            <button key={it.slot.id} type="button" onClick={() => onClick(it)} disabled={it.state === "past" && !a} className={`w-full min-h-[48px] rounded-xl px-4 flex items-center gap-3 text-left text-sm ${cls}`} data-testid={`day-slot-${it.slot.id}`} data-state={it.state}>
              <span className="font-heading font-bold w-14 shrink-0">{hh(it.slot.start_time)}</span>
              <span className="flex-1 truncate">{a ? titleName(a.patient_name) : it.state === "free" ? "Libre" : "Fermé"}</span>
              {a?.status === "ARRIVED" && <span className="rounded-full bg-[#F5B500] text-[#0B3A5C] text-xs font-semibold px-2 py-0.5">Arrivé</span>}
              {!a && it.state === "free" && <span className="font-semibold text-[#1F5FD1] whitespace-nowrap">+ Ajouter</span>}
            </button>);
        })}</div>}
    </div>
  );
};

export const WeekAgenda = ({ doctor }) => {
  const [start, setStart] = useState(iso(new Date()));
  const [week, setWeek] = useState(null);
  const [preset, setPreset] = useState(null);
  const [appt, setAppt] = useState(null);

  const [failed, setFailed] = useState(false);
  const [day, setDay] = useState(iso(new Date()));
  const onShift = (n, target) => { setDay(target); setStart(n === 0 ? target : shift(week?.start || start, n > 0 ? 7 : -7)); };
  const load = useCallback(() => { setFailed(false); return api.get(`/schedules/${doctor.id}/week`, { params: { start }, timeout: 20000 })
    .then(({ data }) => setWeek(data)).catch(() => { setWeek(null); setFailed(true); }); }, [doctor.id, start]);
  useEffect(() => { load(); }, [load]);

  const click = (it) => {
    if (it.state === "free") setPreset(it.slot);
    else if (it.state === "booked" && it.appointment) setAppt({ ...it.appointment, doctor_name: it.appointment.doctor_name || doctor.name });
  };

  return (
    <div className="bg-white rounded-2xl border border-[#E2E8F0] p-3 md:p-4" data-testid="week-agenda">
      {week && !failed && <DayList week={week} day={day} setDay={setDay} onShift={onShift} onClick={click} />}
      <div className="hidden md:flex items-center justify-between flex-wrap gap-3 mb-4">
        <div className="flex flex-wrap items-center gap-2">
          <Button size="icon" variant="outline" onClick={() => setStart(shift(week?.start || start, -7))} data-testid="week-prev"><ChevronLeft className="w-4 h-4" /></Button>
          <Button size="sm" variant="outline" onClick={() => setStart(iso(new Date()))} data-testid="week-today">Cette semaine</Button>
          <Button size="icon" variant="outline" onClick={() => setStart(shift(week?.start || start, 7))} data-testid="week-next"><ChevronRight className="w-4 h-4" /></Button>
          {week && <span className="font-heading font-semibold text-[#1A2E26] basis-full sm:basis-auto sm:ml-2" data-testid="week-range">{formatDateFr(week.start)} → {formatDateFr(week.end)}</span>}
        </div>
        <Legend />
      </div>
      {failed ? (
        <div className="text-sm text-[#B42318] flex items-center gap-3" data-testid="week-error">Impossible de charger la semaine
          <Button variant="outline" className="min-h-[44px]" onClick={load} data-testid="week-retry">Réessayer</Button></div>
      ) : !week ? <Loader2 className="w-5 h-5 animate-spin text-[#1F5FD1]" /> : (
        <div className="hidden md:block overflow-x-auto">
          <div className="grid grid-cols-7 gap-2 min-w-[840px]">
            {week.days.map((d) => (
              <div key={d.date} data-testid={`week-day-${d.date}`}>
                <div className={`text-center rounded-lg py-1.5 mb-2 text-sm font-semibold ${d.date === iso(new Date()) ? "bg-[#1F5FD1] text-white" : "bg-[#F4F6F8] text-[#0B3A5C]"}`}>
                  {DAYS[d.weekday]} {d.date.slice(8, 10)}/{d.date.slice(5, 7)}
                </div>
                {d.closed_reason && d.items.length === 0 ? (
                  <div className="rounded-lg bg-[#F3F4F3] text-[#9AA6A0] text-xs text-center py-6" data-testid={`week-closed-${d.date}`}>{d.closed_reason}</div>
                ) : (
                  <div className="space-y-1">
                    {d.items.length === 0 && <div className="text-xs text-center text-[#9AA6A0] py-4">Aucun créneau</div>}
                    {d.items.map((it) => (
                      <button key={it.slot.id} type="button" onClick={() => click(it)} disabled={it.state === "past" && !it.appointment}
                        className={`w-full text-left rounded-md border px-2 py-1 text-xs transition-colors ${STYLE[it.state]}`} data-testid={`week-slot-${it.slot.id}`} data-state={it.state}>
                        <span className="font-heading font-semibold">{hh(it.slot.start_time)}</span>
                        {it.appointment && <span className="block truncate">{it.appointment.mode === "VIDEO" && <Video className="w-3 h-3 inline mr-0.5" />}{titleName(it.appointment.patient_name)}</span>}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}
      <StaffBookingDialog open={!!preset} onOpenChange={(o) => !o && setPreset(null)} doctors={[doctor]} presetSlot={preset} onBooked={() => { setPreset(null); load(); }} />
      <Dialog open={!!appt} onOpenChange={(o) => !o && setAppt(null)}>
        <DialogContent data-testid="week-appt-dialog">
          <DialogHeader>
            <DialogTitle>{titleName(appt?.patient_name)}</DialogTitle>
            <DialogDescription>{appt && `${formatDateFr(appt.date)} à ${hh(appt.start_time)} · ${appt.mode === "VIDEO" ? "Vidéo" : "Au cabinet"} · ${appt.payment_status === "PAID" ? "Payé" : "Non payé"}`}</DialogDescription>
          </DialogHeader>
          {appt?.reason && <p className="text-sm text-[#5A6E65]">Motif : {appt.reason}</p>}
          <div className="flex gap-2">{appt && <StaffApptActions appt={appt} onChanged={() => { setAppt(null); load(); }} />}</div>
        </DialogContent>
      </Dialog>
    </div>
  );
};
