import { useCallback, useEffect, useMemo, useState } from "react";
import { Loader2 } from "lucide-react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import { hFmt } from "@/lib/format";
import { Switch } from "@/components/ui/switch";
import { DateField } from "@/components/DateField";

const DAYS = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"];
const TIMES = Array.from({ length: 48 }, (_, i) => `${String(Math.floor(i / 2)).padStart(2, "0")}:${i % 2 ? "30" : "00"}`);
const DURS = [15, 20, 30, 45, 60];
const card = "bg-white rounded-2xl border border-[#E3E9F0] shadow-[0_1px_2px_rgba(11,58,92,.04),0_6px_18px_rgba(11,58,92,.04)] p-5";
const sel = "min-h-[44px] w-[104px] rounded-xl border-[1.5px] border-[#C4D2E4] bg-white px-2.5 text-sm text-[#0B3A5C] focus:outline-none focus:border-[#1F5FD1]";
const link = "text-sm font-semibold min-h-[40px]";
const mins = (t) => Number(t.slice(0, 2)) * 60 + Number(t.slice(3, 5));
const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const fmtH = (m) => `${Math.floor(m / 60)} h${m % 60 ? ` ${String(m % 60).padStart(2, "0")}` : ""}`;
const rangeErr = (r, prev) => (mins(r[1]) <= mins(r[0]) ? "La fin doit être après le début." : prev && mins(r[0]) < mins(prev[1]) ? "Cette plage chevauche la précédente." : "");
const daySlots = (ranges, dur) => ranges.reduce((n, r) => n + Math.max(0, Math.floor((mins(r[1]) - mins(r[0])) / dur)), 0);
const nextMonday = () => { const d = new Date(); d.setDate(d.getDate() + (((8 - d.getDay()) % 7) || 7)); return d; };
const longFr = (s) => new Date(`${s}T12:00:00`).toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" });

const TimeSel = ({ value, onChange, testId }) => (
  <select value={value} onChange={(e) => onChange(e.target.value)} className={sel} data-testid={testId}>
    {(TIMES.includes(value) ? TIMES : [value, ...TIMES]).map((t) => <option key={t} value={t}>{hFmt(t)}</option>)}
  </select>
);

const DayRow = ({ i, ranges, dur, onChange, fallback }) => {
  const open = ranges.length > 0;
  const n = daySlots(ranges, dur);
  const set = (ri, k, v) => onChange(ranges.map((r, j) => (j === ri ? (k ? [r[0], v] : [v, r[1]]) : r)));
  const add = () => { const last = ranges[ranges.length - 1]; const s = Math.min(mins(last[1]) + 60, 22 * 60); onChange([...ranges, [TIMES[s / 30] || "14:00", TIMES[Math.min(s / 30 + 6, 47)] || "17:00"]]); };
  return (
    <div className="grid grid-cols-[1fr_auto] sm:grid-cols-[130px_1fr_auto] gap-x-3 gap-y-2 py-3.5 border-t border-[#EEF2F6] first:border-t-0" data-testid={`hours-day-${i}`}>
      <label className="flex items-center self-start gap-2.5 min-h-[44px] font-semibold text-sm">
        <Switch checked={open} onCheckedChange={(v) => onChange(v ? fallback : [])} aria-label={DAYS[i]} data-testid={`hours-open-${i}`} />{DAYS[i]}</label>
      <span className={`self-start mt-2.5 sm:order-3 justify-self-end whitespace-nowrap rounded-full text-[12px] font-semibold px-2.5 py-1 ${open ? "bg-[#E8EEF9] text-[#1A52B8]" : "bg-[#F1F4F8] text-[#5B6E85]"}`} data-testid={`hours-count-${i}`}>{open ? `${n} créneau${n > 1 ? "x" : ""}` : "Fermé"}</span>
      <div className="col-span-2 sm:col-span-1 sm:order-2 flex flex-col gap-2">
        {!open && <p className="hidden text-sm text-[#5B6E85] sm:min-h-[44px] sm:flex sm:items-center">Fermé</p>}
        {ranges.map((r, ri) => { const e = rangeErr(r, ranges[ri - 1]); return (
          <div key={ri}>
            <div className="flex flex-wrap items-center gap-2">
              <TimeSel value={r[0]} onChange={(v) => set(ri, 0, v)} testId={`hours-${i}-${ri}-start`} />
              <span className="text-sm text-[#5B6E85]">à</span>
              <TimeSel value={r[1]} onChange={(v) => set(ri, 1, v)} testId={`hours-${i}-${ri}-end`} />
              <button type="button" onClick={() => onChange(ranges.filter((_, j) => j !== ri))} className={`${link} text-[#B02E24] px-1`} data-testid={`hours-${i}-${ri}-remove`}>Retirer</button>
            </div>
            {e && <p className="text-[12.5px] font-semibold text-[#B02E24] mt-1" role="alert" data-testid={`hours-${i}-${ri}-error`}>{e}</p>}
          </div>); })}
        {open && ranges.length < 4 && <button type="button" onClick={add} className={`${link} self-start text-[#1F5FD1]`} data-testid={`hours-${i}-add`}>+ Ajouter une plage</button>}
      </div>
    </div>
  );
};

const Closure = ({ d, note, info, onRemove, onNotify, busy }) => {
  const dt = new Date(`${d}T12:00:00`);
  const left = (info?.count || 0) - (info?.notified || 0);
  return (
    <div className="flex flex-wrap items-center gap-3 py-3 border-t border-[#EEF2F6] first:border-t-0" data-testid={`closure-${d}`}>
      <span className="w-12 h-12 rounded-xl bg-[#FFF4DC] text-[#6E5110] flex flex-col items-center justify-center leading-none shrink-0">
        <span className="text-[10.5px] font-semibold">{dt.toLocaleDateString("fr-FR", { month: "short" })}</span><b className="text-lg">{dt.getDate()}</b></span>
      <div className="flex-1 min-w-[10rem]"><p className="text-sm font-semibold">Fermé le {longFr(d)}</p>{note && <p className="text-[12.5px] text-[#5B6E85]" data-testid={`closure-note-${d}`}>{note}</p>}</div>
      {info?.count > 0 && <span className="rounded-full bg-[#FFF4DC] text-[#6E5110] text-[12px] font-semibold px-2.5 py-1" data-testid={`closure-count-${d}`}>{info.count} rendez-vous à déplacer</span>}
      {info?.count > 0 && (left > 0
        ? <button type="button" onClick={onNotify} disabled={busy} className={`${link} text-[#1F5FD1]`} data-testid={`closure-notify-${d}`}>{busy ? "Envoi…" : "Prévenir les patients"}</button>
        : <span className="text-[12.5px] font-semibold text-[#1A52B8]" data-testid={`closure-notified-${d}`}>Patients prévenus</span>)}
      <button type="button" onClick={onRemove} className={`${link} text-[#B02E24]`} data-testid={`closure-remove-${d}`}>Retirer</button>
    </div>
  );
};

const Side = ({ s }) => {
  const total = DAYS.reduce((n, _, i) => n + daySlots(s.days[String(i)] || [], s.duration), 0);
  const mon = iso(nextMonday());
  const preview = [];
  if (!s.closed_dates.includes(mon)) (s.days["0"] || []).forEach((r) => { for (let m = mins(r[0]); m + s.duration <= mins(r[1]); m += s.duration) preview.push(`${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`); });
  return (
    <>
      <div className="bg-[#0B3A5C] text-white rounded-2xl p-5" data-testid="hours-summary">
        <p className="text-[13px] text-[#C9D9F5]">Chaque semaine, vos patients verront</p>
        <p className="text-[34px] font-semibold leading-tight mt-1" data-testid="hours-total">{total}</p>
        <p className="text-[13px] text-[#C9D9F5]">créneau{total > 1 ? "x" : ""} de {s.duration} min, soit {fmtH(total * s.duration)} de consultation</p>
      </div>
      <div className={card} data-testid="hours-preview">
        <p className="font-semibold">Aperçu dans l&apos;annuaire</p>
        <p className="text-[12.5px] text-[#5B6E85] mt-0.5 first-letter:uppercase">{longFr(mon)}</p>
        <div className="flex flex-wrap gap-1.5 mt-3">{preview.slice(0, 18).map((t) => <span key={t} className="rounded-lg bg-[#E8EEF9] text-[#1A52B8] text-[12.5px] font-semibold px-2.5 py-1.5">{hFmt(t)}</span>)}</div>
        {!preview.length && <p className="text-sm text-[#5B6E85] mt-2">Fermé ce jour-là.</p>}
      </div>
    </>
  );
};

export const HoursTab = ({ doctorId }) => {
  const [s, setS] = useState(null);
  const [base, setBase] = useState("");
  const [counts, setCounts] = useState({});
  const [date, setDate] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [notifying, setNotifying] = useState("");
  const init = (sc) => { const x = { ...sc, closure_notes: sc.closure_notes || {} }; setS(x); setBase(JSON.stringify(x)); };
  useEffect(() => { api.get(`/schedules/${doctorId}`).then(({ data }) => init(data.schedule)).catch((e) => toast.error(formatApiErrorDetail(e.response?.data?.detail))); }, [doctorId]);
  const dates = s?.closed_dates.join(",") || "";
  const loadCounts = useCallback(() => { if (dates) api.get(`/schedules/${doctorId}/closures`, { params: { dates } }).then(({ data }) => setCounts(data)).catch(() => {}); }, [doctorId, dates]);
  useEffect(() => { loadCounts(); }, [loadCounts]);
  const dirty = useMemo(() => s && JSON.stringify(s) !== base, [s, base]);
  const invalid = s && DAYS.some((_, i) => (s.days[String(i)] || []).some((r, ri, a) => rangeErr(r, a[ri - 1])));
  if (!s) return <Loader2 className="w-5 h-5 animate-spin text-[#1F5FD1]" />;
  const setDay = (i, r) => setS({ ...s, days: { ...s.days, [String(i)]: r } });
  const mon = s.days["0"] || [];
  const copyMonday = () => { setS({ ...s, days: Object.fromEntries(DAYS.map((_, i) => [String(i), i === 0 || !(s.days[String(i)] || []).length ? s.days[String(i)] || [] : mon.map((r) => [...r])])) }); toast.info("Plages du lundi copiées sur les jours ouverts"); };
  const addClosure = () => {
    if (!date) { toast.error("Choisissez une date"); return; }
    if (s.closed_dates.includes(date)) { toast.info("Cette date est déjà fermée"); return; }
    setS({ ...s, closed_dates: [...s.closed_dates, date].sort(), closure_notes: { ...s.closure_notes, ...(note.trim() ? { [date]: note.trim() } : {}) } }); setDate(""); setNote("");
  };
  const removeClosure = (d) => { const { [d]: _x, ...rest } = s.closure_notes; setS({ ...s, closed_dates: s.closed_dates.filter((x) => x !== d), closure_notes: rest }); };
  const notify = async (d) => {
    setNotifying(d);
    try { const { data } = await api.post(`/schedules/${doctorId}/closures/${d}/notify`); toast.success(`${data.notified} patient${data.notified > 1 ? "s" : ""} prévenu${data.notified > 1 ? "s" : ""}`); loadCounts(); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); } finally { setNotifying(""); }
  };
  const save = async () => {
    setBusy(true);
    try { const { data } = await api.put(`/schedules/${doctorId}`, s); init(data.schedule); toast.success(`Horaires enregistrés. ${data.slots_generated} créneaux ouverts sur 4 semaines.`); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); } finally { setBusy(false); }
  };
  return (
    <div className="grid lg:grid-cols-[minmax(0,1fr)_300px] gap-4 items-start" data-testid="cabinet-hours">
      <div className="flex flex-col gap-4 min-w-0">
        <section className={card} data-testid="hours-week">
          <div className="flex flex-wrap items-start gap-3 mb-1">
            <div className="flex-1 min-w-[12rem]"><p className="text-base font-semibold">Semaine type</p><p className="text-[13px] text-[#5B6E85] mt-0.5">Ajoutez plusieurs plages par jour, par exemple le matin et l&apos;après-midi.</p></div>
            <button type="button" onClick={copyMonday} disabled={!mon.length} className="min-h-[44px] px-4 rounded-xl border-[1.5px] border-[#C4D2E4] bg-white text-sm font-semibold disabled:opacity-50" data-testid="hours-copy-monday">Copier le lundi sur la semaine</button>
          </div>
          {DAYS.map((_, i) => <DayRow key={i} i={i} ranges={s.days[String(i)] || []} dur={s.duration} onChange={(r) => setDay(i, r)} fallback={mon.length ? mon.map((r) => [...r]) : [["08:00", "12:30"]]} />)}
        </section>
        <section className={card} data-testid="hours-closures">
          <p className="text-base font-semibold">Fermetures exceptionnelles</p>
          <p className="text-[13px] text-[#5B6E85] mt-0.5 mb-2">Congés, formation, jour férié. Ces jours disparaissent de l&apos;annuaire.</p>
          {s.closed_dates.map((d) => <Closure key={d} d={d} note={s.closure_notes[d]} info={counts[d]} busy={notifying === d} onRemove={() => removeClosure(d)} onNotify={() => notify(d)} />)}
          <div className="grid sm:grid-cols-[200px_1fr_auto] gap-3 items-end mt-3">
            <label className="text-[13px] font-semibold">Date<DateField min="today" value={date} onChange={setDate} placeholder="JJ/MM/AAAA" testId="closure-date" className="mt-1.5" /></label>
            <label className="text-[13px] font-semibold">Motif, visible seulement par vous<input value={note} onChange={(e) => setNote(e.target.value)} maxLength={120} placeholder="Ex. formation à Kankan" className="mt-1.5 w-full min-h-[44px] rounded-xl border-[1.5px] border-[#C4D2E4] bg-white px-3.5 text-sm focus:outline-none focus:border-[#1F5FD1]" data-testid="closure-note" /></label>
            <button type="button" onClick={addClosure} className="min-h-[44px] px-5 rounded-xl border-[1.5px] border-[#C4D2E4] bg-white text-sm font-semibold" data-testid="closure-add">Ajouter</button>
          </div>
        </section>
      </div>
      <aside className="flex flex-col gap-4 min-w-0">
        <section className={card} data-testid="hours-duration">
          <p className="font-semibold">Durée d&apos;un créneau</p>
          <div className="grid grid-cols-3 gap-2 mt-3">{DURS.map((d) => <button key={d} type="button" onClick={() => setS({ ...s, duration: d })} aria-pressed={s.duration === d}
            className={`min-h-[40px] rounded-full border text-[13px] font-semibold ${s.duration === d ? "bg-[#0B3A5C] border-[#0B3A5C] text-white" : "bg-white border-[#DCE4EE]"}`} data-testid={`hours-duration-${d}`}>{d} min</button>)}</div>
          <p className="text-[12.5px] text-[#5B6E85] mt-3">Les rendez-vous déjà pris gardent leur durée.</p>
        </section>
        <Side s={s} />
      </aside>
      {dirty && (
        <div className="lg:col-span-2 sticky bottom-[84px] lg:bottom-4 z-30 bg-[#0B3A5C] text-white rounded-2xl px-4 py-3 flex flex-wrap items-center gap-3 shadow-lg" data-testid="hours-dirty-bar">
          <p className="flex-1 min-w-[10rem] text-sm font-semibold">Modifications non enregistrées{invalid && <span className="block text-[12.5px] font-normal text-[#FFD58A]">Corrigez les plages en erreur pour enregistrer.</span>}</p>
          <button type="button" onClick={() => setS(JSON.parse(base))} className="min-h-[44px] px-4 rounded-xl border border-white/40 text-sm font-semibold" data-testid="hours-cancel">Annuler</button>
          <button type="button" onClick={save} disabled={busy || invalid} className="inline-flex items-center gap-1.5 min-h-[44px] px-5 rounded-xl bg-[#F2A516] text-[#0B3A5C] text-sm font-semibold disabled:opacity-50" data-testid="hours-save">{busy && <Loader2 className="w-4 h-4 animate-spin" />}Enregistrer les horaires</button>
        </div>)}
      {dirty && <div className="lg:col-span-2 h-[120px] lg:h-[72px]" aria-hidden="true" data-testid="hours-dirty-spacer" />}
    </div>
  );
};
