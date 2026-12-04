import { useEffect, useState } from "react";
import { Loader2 } from "lucide-react";
import api from "@/lib/api";
import { hFmt, longDateTime } from "@/lib/format";
import { pill, Lbl } from "@/components/consult/ConsultLayout";

export const DELAYS = [[0, "Pas de contrôle"], [7, "Dans 7 jours"], [14, "Dans 2 semaines"], [30, "Dans 1 mois"], [90, "Dans 3 mois"]];
const LABEL = { 7: "7 jours", 14: "2 semaines", 30: "1 mois", 90: "3 mois" };
export const delayLabel = (d) => LABEL[d] || `${d} jours`;
const iso = (days) => new Date(Date.now() + days * 864e5).toISOString().slice(0, 10);
const dayShort = (d) => new Date(`${d}T12:00:00`).toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" });

// Texte du contrôle (compte rendu, consultation terminée, liste de fin).
export const controlText = (c) => (!c?.days ? "" : c.slot ? longDateTime(c.slot.date, c.slot.start_time) : `Contrôle conseillé dans ${delayLabel(c.days)}, sans rendez-vous`);

// Étape Contrôle : délai, puis créneaux libres autour de la date (rendez-vous créé à la fin de la consultation).
export const ControlSection = ({ control, setControl }) => {
  const [days, setDays] = useState(null);
  const [tab, setTab] = useState(0);
  const d = control?.days || 0;
  useEffect(() => {
    if (!d) { setDays(null); return; }
    setDays(undefined); setTab(0);
    api.get("/followup/slots", { params: { from_date: iso(d) } }).then(({ data }) => setDays(data.days.slice(0, 3))).catch(() => setDays([]));
  }, [d]);
  const pick = (v) => setControl(v ? { days: v, label: delayLabel(v), slot: null } : null);
  return (
    <div className="flex flex-col gap-3.5" data-testid="control-section">
      <div><Lbl>Contrôle</Lbl>
        <div className="flex flex-wrap gap-2">{DELAYS.map(([v, l]) => <button key={v} type="button" onClick={() => pick(v)} className={pill(d === v)} data-testid={`control-delay-${v}`}>{l}</button>)}</div></div>
      {d > 0 && <div>
        <Lbl>Créneaux libres à partir du {dayShort(iso(d))}</Lbl>
        {days === undefined && <Loader2 className="w-4 h-4 animate-spin text-[#1F5FD1]" />}
        {days?.length === 0 && <p className="text-sm text-[#5B6E85]" data-testid="control-no-slots">Aucun créneau libre autour de cette date.</p>}
        {days?.length > 0 && <div className="flex gap-2 overflow-x-auto no-scrollbar mb-3" data-testid="control-day-tabs">{days.map((x, i) => (
          <button key={x.date} type="button" onClick={() => setTab(i)} className={`${pill(tab === i)} whitespace-nowrap first-letter:uppercase`} data-testid={`control-day-tab-${x.date}`}>{dayShort(x.date)}</button>))}</div>}
        {days?.[tab] && [["Matin", (s) => s.start_time < "13:00"], ["Après-midi", (s) => s.start_time >= "13:00"]].map(([lab, f]) => { const x = days[tab]; const list = x.slots.filter(f); return list.length ? (
          <div key={lab} className="mb-2" data-testid={`control-group-${lab === "Matin" ? "am" : "pm"}`}>
            <p className="text-[13px] text-[#5B6E85] mb-1.5">{lab}</p>
            <div className="flex flex-wrap gap-2">{list.map((s) => {
              const on = control.slot?.id === s.id;
              return <button key={s.id} type="button" onClick={() => setControl({ ...control, slot: on ? null : { id: s.id, date: s.date || x.date, start_time: s.start_time } })} className={pill(on)} data-testid={`control-slot-${s.id}`}>{hFmt(s.start_time)}</button>;
            })}</div>
          </div>) : null; })}
        <p className="text-[13px] text-[#5B6E85] mt-1" data-testid="control-help">{control.slot ? `Rendez-vous le ${longDateTime(control.slot.date, control.slot.start_time)} : il sera créé à la fin de la consultation et le patient prévenu.`
          : `Sans créneau : « Contrôle conseillé dans ${delayLabel(d)}, sans rendez-vous ». Le patient pourra réserver depuis son espace.`}</p>
      </div>}
    </div>
  );
};
