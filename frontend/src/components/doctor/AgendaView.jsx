import { useEffect, useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import api from "@/lib/api";
import { titleName, hFmt } from "@/lib/format";
import { DayList } from "@/components/doctor/DayList";
import { ClinicWaiting, ClinicCall, useClinicToday, clinicAppts, clinicSeen } from "@/components/doctor/ClinicDay";

const card = "bg-white border border-[#E3E9F0] rounded-2xl shadow-[0_1px_2px_rgba(11,58,92,.04),0_6px_18px_rgba(11,58,92,.04)]";
const pill = (on) => `min-h-[40px] px-[15px] rounded-full border text-[13.5px] font-semibold transition-colors ${on ? "bg-[#0B3A5C] border-[#0B3A5C] text-white" : "bg-white border-[#DCE4EE] text-[#0B3A5C]"}`;
const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const hm = (t) => hFmt((t || "").slice(0, 5));
const AP = { consult: "bg-[#0B3A5C] text-white", ARRIVED: "bg-[#FFF4DC] text-[#5C4510] shadow-[inset_3px_0_0_#F2A516]", done: "bg-[#EEF2F6] text-[#4E6178]",
  conf: "bg-[#E8EEF9] text-[#0B3A5C] shadow-[inset_3px_0_0_#1F5FD1]" };
const apCls = (a, drafts) => (drafts.has(a.patient_id) && a.status !== "COMPLETED" ? AP.consult : a.status === "ARRIVED" ? AP.ARRIVED : ["COMPLETED", "CANCELLED", "NO_SHOW"].includes(a.status) ? AP.done : AP.conf);
const monday = (off) => { const d = new Date(); d.setHours(0, 0, 0, 0); d.setDate(d.getDate() - ((d.getDay() + 6) % 7) + off * 7); return d; };
// En clinique, jusqu'à 1023 px : vue Jour seulement (aucun défilement latéral).
const useNarrow = (on) => {
  const q = "(max-width: 1023px)";
  const [n, setN] = useState(on && window.matchMedia(q).matches);
  useEffect(() => { if (!on) return undefined; const m = window.matchMedia(q); const f = () => setN(m.matches); f(); m.addEventListener("change", f); return () => m.removeEventListener("change", f); }, [on]);
  return n;
};

const Legend = ({ clinic }) => (
  <div className="flex flex-wrap gap-3.5 mt-3.5 text-[12.5px] font-semibold" data-testid="agenda-legend">
    <span className="rounded-full px-2.5 py-1 bg-[#E8EEF9] text-[#1A52B8]">{clinic ? "Confirmé, à l'accueil ou chez l'infirmier" : "Confirmé"}</span><span className="rounded-full px-2.5 py-1 bg-[#0B3A5C] text-white">En consultation</span>
    <span className="rounded-full px-2.5 py-1 bg-[#FFF4DC] text-[#6E5110]">{clinic ? "Prêt pour le médecin" : "En salle d'attente"}</span>
    <span className="rounded-full px-2.5 py-1 bg-[#EEF2F6] text-[#4E6178]">Terminé</span>
  </div>
);

const Week = ({ days, appts, drafts, onFile, today, clinic }) => (
  <div className={`grid grid-cols-6 gap-2.5 ${clinic ? "" : "min-w-[760px]"}`} data-testid="agenda-week">
    {days.map((d) => {
      const k = iso(d); const on = k === today;
      return (
        <div key={k} className="flex flex-col gap-2 min-w-0">
          <p className={`text-sm font-semibold px-0.5 pt-1 pb-2 border-b-2 first-letter:uppercase ${on ? "border-[#1F5FD1] text-[#1F5FD1]" : "border-[#E3E9F0]"}`}>{d.toLocaleDateString("fr-FR", { weekday: "short", day: "numeric" })}</p>
          {appts.filter((a) => a.date === k && !["RESCHEDULED", "CANCELLED"].includes(a.status)).sort((x, y) => x.start_time.localeCompare(y.start_time)).map((a) => (
            <button key={a.id} type="button" onClick={() => onFile(a)} className={`rounded-[9px] px-2.5 py-[7px] text-[12.5px] leading-[1.35] text-left w-full min-w-0 break-words ${apCls(a, drafts)}`} data-testid={`agenda-ap-${a.id}`}><b>{hm(a.start_time)}</b><br />{titleName(a.patient_name)}</button>
          ))}
        </div>
      );
    })}
  </div>
);

const Side = ({ appts, today, onOpen, onSlot, doctorId, clinic, cday }) => {
  const waiting = appts.filter((a) => a.date === today && a.status === "ARRIVED");
  const [free, setFree] = useState([]);
  useEffect(() => {
    if (!doctorId) return;
    api.get("/slots", { params: { doctor_id: doctorId } }).then(({ data }) => setFree(data.items.filter((s) => s.date === today && !s.is_booked && new Date(`${s.date}T${s.start_time}:00`) > new Date()))).catch(() => {});
  }, [doctorId, today, appts]);
  return (
    <div className="flex flex-col gap-4">
      {clinic ? <ClinicWaiting data={cday} /> : <div className={`${card} px-5 py-[18px]`} data-testid="agenda-waiting">
        <p className="flex items-center text-base font-semibold mb-1">Salle d&apos;attente<span className="ml-auto rounded-full bg-[#FFF4DC] text-[#6E5110] text-[12.5px] px-2.5 py-0.5">{waiting.length}</span></p>
        {!waiting.length && <p className="text-sm text-[#5B6E85] py-2">Personne en salle d&apos;attente.</p>}
        {waiting.map((a, i) => (
          <div key={a.id} className={`flex items-center gap-3 py-[11px] text-sm ${i ? "border-t border-[#EEF2F6]" : ""}`}>
            <span className="w-[38px] h-[38px] rounded-full bg-[#E8EEF9] text-[#1A52B8] text-[13px] font-semibold flex items-center justify-center">{titleName(a.patient_name).split(/\s+/).slice(0, 2).map((w) => w[0]).join("")}</span>
            <div className="flex-1 min-w-0"><p className="font-semibold">{titleName(a.patient_name)}</p><p className="text-[12.5px] text-[#5B6E85]">arrivée {hm(new Date(a.arrived_at || `${a.date}T${a.start_time}:00`).toTimeString())}</p></div>
            <button type="button" onClick={() => onOpen(a)} className="text-sm font-semibold text-[#1F5FD1] min-h-[36px]" data-testid={`agenda-call-${a.id}`}>Appeler</button>
          </div>
        ))}
      </div>}
      <div className={`${card} px-5 py-[18px]`} data-testid="agenda-free">
        <p className="text-base font-semibold mb-2.5">Créneaux libres aujourd&apos;hui</p>
        {!free.length && <p className="text-sm text-[#5B6E85]">Aucun créneau libre aujourd&apos;hui.</p>}
        <div className="flex flex-wrap gap-2">{free.map((s) => <button key={s.id} type="button" onClick={() => onSlot(s)} className={pill(false)} data-testid={`agenda-free-${s.id}`}>{hm(s.start_time)}</button>)}</div>
      </div>
    </div>
  );
};

// Agenda du médecin : semaine (ordinateur) ou jour (téléphone par défaut).
export const AgendaView = ({ profile, appts: raw, drafts: rawDrafts, onOpen, onFile, onWalkIn, onNewAppt, onChanged, clinic }) => {
  const { data: cday } = useClinicToday([raw], !!clinic);
  const appts = clinic ? clinicAppts(raw, cday) : raw;
  const drafts = clinic ? clinicSeen(cday) : rawDrafts;
  const [mode, setMode] = useState(window.matchMedia("(max-width: 767px)").matches ? "day" : "week");
  const narrow = useNarrow(!!clinic);
  const view = narrow ? "day" : mode;
  const [off, setOff] = useState(0);
  const today = iso(new Date());
  const start = monday(off);
  const days = [...Array(6)].map((_, i) => { const d = new Date(start); d.setDate(d.getDate() + i); return d; });
  const fmt = (d, m) => d.toLocaleDateString("fr-FR", m ? { day: "numeric", month: "long" } : { day: "numeric" });
  return (
    <div className="flex flex-col gap-4 text-[#0B3A5C]" data-testid="agenda-view">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-2xl md:text-[28px] font-semibold">Agenda</h1>
        {view === "week" && <div className="flex items-center gap-1">
          <button type="button" onClick={() => setOff(off - 1)} aria-label="Semaine précédente" className="w-9 h-9 rounded-full hover:bg-[#E8EEF9] flex items-center justify-center" data-testid="agenda-prev"><ChevronLeft className="w-4 h-4" /></button>
          <span className="text-[15px] font-semibold px-1" data-testid="agenda-period">{fmt(days[0], days[0].getMonth() !== days[5].getMonth())} au {fmt(days[5], true)}</span>
          <button type="button" onClick={() => setOff(off + 1)} aria-label="Semaine suivante" className="w-9 h-9 rounded-full hover:bg-[#E8EEF9] flex items-center justify-center" data-testid="agenda-next"><ChevronRight className="w-4 h-4" /></button>
        </div>}
        {!narrow && <div className="flex gap-1.5"><button type="button" onClick={() => setMode("day")} className={pill(view === "day")} data-testid="agenda-mode-day">Jour</button><button type="button" onClick={() => setMode("week")} className={pill(view === "week")} data-testid="agenda-mode-week">Semaine</button></div>}
        <div className="md:ml-auto flex gap-2.5 w-full md:w-auto [&>button]:flex-1 md:[&>button]:flex-none">
          {!clinic && <button type="button" onClick={onWalkIn} className="min-h-[44px] px-4 rounded-xl border-[1.5px] border-[#C4D2E4] bg-white text-sm font-semibold" data-testid="agenda-walkin-btn">Sans RDV</button>}
          <button type="button" onClick={() => onNewAppt()} className="min-h-[44px] px-4 rounded-xl bg-[#1F5FD1] text-white text-sm font-semibold shadow-[0_6px_14px_rgba(31,95,209,.25)]" data-testid="agenda-new-appt-btn">Nouveau RDV</button>
        </div>
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-[minmax(0,1fr)_280px] gap-4 items-start">
        <div className={`${card} p-[18px] min-w-0 ${clinic ? "" : "overflow-x-auto"}`}>
          {view === "week" ? <Week days={days} appts={appts} drafts={drafts} onFile={onFile} today={today} clinic={clinic} /> : profile && <DayList clinic={clinic} onCall={(c) => <ClinicCall a={c} />} doctorId={profile.id} mapAppt={clinic ? (l) => clinicAppts(l, cday) : undefined} appts={appts} drafts={drafts} onFile={onFile} onOpen={onOpen} onSlot={onNewAppt} onChanged={onChanged} />}
          <Legend clinic={clinic} />
        </div>
        <Side appts={appts} today={today} onOpen={onOpen} onSlot={onNewAppt} doctorId={profile?.id} clinic={clinic} cday={cday} />
      </div>
    </div>
  );
};
