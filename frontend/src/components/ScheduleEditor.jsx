import { useCallback, useEffect, useState } from "react";
import api, { formatApiErrorDetail } from "@/lib/api";
import { formatDateFr } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Loader2, Save, Plus, X, AlertTriangle } from "lucide-react";
import { toast } from "sonner";
import { DateField } from "@/components/DateField";

const DAYS = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"];
const TIMES = Array.from({ length: 4 * 24 }, (_, i) => `${String(Math.floor(i / 4)).padStart(2, "0")}:${String((i % 4) * 15).padStart(2, "0")}`);

// Sélecteur d'heure au format 24 h (jamais AM/PM, quel que soit le navigateur).
const Time24 = ({ value, onChange, testId }) => (
  <select value={value} onChange={(e) => onChange(e.target.value)} className="w-24 h-11 rounded-md border border-[#E2E8F0] bg-white px-2 text-sm font-heading" data-testid={testId}>
    {(TIMES.includes(value) ? TIMES : [value, ...TIMES]).map((t) => <option key={t} value={t}>{t}</option>)}
  </select>
);

const DayRow = ({ i, ranges, onChange }) => {
  const open = ranges.length > 0;
  const set = (ri, k, v) => onChange(ranges.map((r, j) => (j === ri ? (k === 0 ? [v, r[1]] : [r[0], v]) : r)));
  return (
    <div className="flex items-center gap-x-3 gap-y-2 flex-wrap py-3 min-w-0" data-testid={`schedule-day-${i}`}>
      <div className="w-full sm:w-28 flex items-center gap-2">
        <Switch checked={open} onCheckedChange={(v) => onChange(v ? [["08:30", "12:30"]] : [])} data-testid={`schedule-open-${i}`} />
        <span className="text-sm font-medium text-[#1A2E26]">{DAYS[i]}</span>
      </div>
      {!open && <span className="text-sm text-[#5A6E65]">Fermé</span>}
      {ranges.map((r, ri) => (
        <div key={ri} className="flex items-center gap-1">
          <Time24 value={r[0]} onChange={(v) => set(ri, 0, v)} testId={`schedule-${i}-${ri}-start`} />
          <span className="text-[#5A6E65]">à</span>
          <Time24 value={r[1]} onChange={(v) => set(ri, 1, v)} testId={`schedule-${i}-${ri}-end`} />
          {ri === 1 && <Button size="icon" variant="ghost" onClick={() => onChange([ranges[0]])} data-testid={`schedule-${i}-remove-range`}><X className="w-4 h-4" /></Button>}
        </div>
      ))}
      {ranges.length === 1 && (
        <Button size="sm" variant="ghost" className="text-[#0A6E4F]" onClick={() => onChange([...ranges, ["14:00", "18:00"]])} data-testid={`schedule-${i}-add-range`}><Plus className="w-4 h-4 mr-1" />2e plage</Button>
      )}
    </div>
  );
};

export const ScheduleEditor = ({ doctorId }) => {
  const [s, setS] = useState(null);
  const [durations, setDurations] = useState([]);
  const [conflicts, setConflicts] = useState([]);
  const [newDate, setNewDate] = useState("");
  const [saving, setSaving] = useState(false);

  const load = useCallback(() => api.get(`/schedules/${doctorId}`).then(({ data }) => {
    setS(data.schedule); setDurations(data.durations); setConflicts(data.conflicts);
  }).catch((e) => toast.error(formatApiErrorDetail(e.response?.data?.detail))), [doctorId]);
  useEffect(() => { load(); }, [load]);

  const save = async () => {
    setSaving(true);
    try {
      const { data } = await api.put(`/schedules/${doctorId}`, s);
      setS(data.schedule); setConflicts(data.conflicts);
      toast.success(`Horaires enregistrés. ${data.slots_generated} créneaux ouverts sur 4 semaines.`);
    } catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
    finally { setSaving(false); }
  };

  if (!s) return <Loader2 className="w-5 h-5 animate-spin text-[#0A6E4F]" />;
  const addDate = () => { if (newDate && !s.closed_dates.includes(newDate)) setS({ ...s, closed_dates: [...s.closed_dates, newDate].sort() }); setNewDate(""); };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 min-w-0 [&>*]:min-w-0" data-testid="schedule-editor">
      <div className="lg:col-span-2 bg-white rounded-2xl border border-[#E2E8F0] p-5">
        <div className="flex items-center justify-between flex-wrap gap-3 mb-2">
          <h3 className="font-heading font-semibold text-[#1A2E26]">Jours et horaires d&apos;ouverture</h3>
          <div className="flex items-center gap-2">
            <Label className="text-sm">Durée de consultation</Label>
            <Select value={String(s.duration)} onValueChange={(v) => setS({ ...s, duration: Number(v) })}>
              <SelectTrigger className="w-28" data-testid="schedule-duration"><SelectValue /></SelectTrigger>
              <SelectContent>{durations.map((d) => <SelectItem key={d} value={String(d)}>{d} min</SelectItem>)}</SelectContent>
            </Select>
          </div>
        </div>
        <div className="divide-y divide-[#E2E8F0]">
          {DAYS.map((_, i) => <DayRow key={i} i={i} ranges={s.days[String(i)] || []} onChange={(r) => setS({ ...s, days: { ...s.days, [String(i)]: r } })} />)}
        </div>
        <Button onClick={save} disabled={saving} className="mt-4 bg-[#0A6E4F] hover:bg-[#00432A] h-auto min-h-[44px] whitespace-normal max-w-full" data-testid="schedule-save-btn">
          {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : <><Save className="w-4 h-4 mr-2" />Enregistrer et recalculer les créneaux</>}
        </Button>
      </div>
      <div className="space-y-4">
        <div className="bg-white rounded-2xl border border-[#E2E8F0] p-5" data-testid="closed-dates">
          <h3 className="font-heading font-semibold text-[#1A2E26] mb-2">Dates fermées (congés, formation)</h3>
          <div className="flex gap-2">
            <DateField min="today" value={newDate} onChange={setNewDate} testId="closed-date-input" />
            <Button variant="outline" onClick={addDate} data-testid="closed-date-add"><Plus className="w-4 h-4" /></Button>
          </div>
          <div className="flex flex-wrap gap-2 mt-3">
            {s.closed_dates.length === 0 && <p className="text-xs text-[#5A6E65]">Aucune date fermée.</p>}
            {s.closed_dates.map((d) => (
              <span key={d} className="inline-flex items-center gap-1 bg-[#FDECEC] text-[#C92A2A] text-xs rounded-full px-2.5 py-1" data-testid={`closed-date-${d}`}>
                {formatDateFr(d)}<button onClick={() => setS({ ...s, closed_dates: s.closed_dates.filter((x) => x !== d) })} aria-label="Retirer" data-testid={`closed-date-remove-${d}`}><X className="w-3 h-3" /></button>
              </span>
            ))}
          </div>
          <p className="text-xs text-[#5A6E65] mt-3">Pensez à enregistrer après modification.</p>
        </div>
        {conflicts.length > 0 && (
          <div className="bg-[#FEF7E6] rounded-2xl border border-[#E09F00]/40 p-5" data-testid="schedule-conflicts">
            <h3 className="font-semibold text-[#9A6D00] flex items-center gap-2"><AlertTriangle className="w-4 h-4" />{conflicts.length} RDV hors des nouveaux horaires</h3>
            <p className="text-xs text-[#9A6D00] mt-1 mb-2">Ils sont conservés. Déplacez-les depuis l&apos;agenda si nécessaire.</p>
            <ul className="space-y-1 text-sm">
              {conflicts.map((c) => <li key={c.id} data-testid={`conflict-${c.id}`}>{formatDateFr(c.date)} · <span className="font-mono-num">{c.start_time}</span> · {c.patient_name}</li>)}
            </ul>
          </div>
        )}
      </div>
    </div>
  );
};
