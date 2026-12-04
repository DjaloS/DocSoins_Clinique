import { useEffect, useState } from "react";
import api, { formatApiErrorDetail } from "@/lib/api";
import { isPastSlot, titleName, hFmt } from "@/lib/format";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Calendar } from "@/components/ui/calendar";
import { fr } from "date-fns/locale";
import { Dialog, DialogContent, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { FindPatient } from "@/components/FindPatient";
import { ConsentCheck, useConsentState } from "@/components/ConsentCheck";
import { Loader2 } from "lucide-react";
import { toast } from "sonner";

const pill = (on, off = false) => `inline-flex items-center min-h-[40px] px-[15px] rounded-full border text-[13.5px] font-semibold transition-colors ${off ? "bg-white border-[#DCE4EE] text-[#8A99AD] cursor-not-allowed" : on ? "bg-[#0B3A5C] border-[#0B3A5C] text-white" : "bg-white border-[#DCE4EE] text-[#0B3A5C] hover:border-[#1F5FD1]"}`;
const hm = hFmt;
const isoD = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const srch = "w-full min-h-[44px] rounded-xl border-[1.5px] border-[#C4D2E4] bg-white px-3 text-[16px] md:text-sm focus:outline-none focus:border-[#1F5FD1]";

// Patient : une seule recherche (nom ou téléphone) avec résultats pendant la frappe, ou onglet « Nouveau patient ».
const PatientPick = ({ onPick, recent }) => {
  const [mode, setMode] = useState("find");
  const [q, setQ] = useState("");
  const [res, setRes] = useState(null);
  useEffect(() => {
    if (q.trim().length < 2) { setRes(null); return undefined; }
    const t = setTimeout(() => api.get("/patients/mine", { params: { q: q.trim(), limit: 6 } }).then(({ data }) => setRes(data.items)).catch(() => setRes([])), 250);
    return () => clearTimeout(t);
  }, [q]);
  return (
    <div className="flex flex-col gap-2">
      <div className="flex gap-1 bg-[#E8EEF9] p-1 rounded-xl self-start">{[["find", "Patient existant"], ["new", "Nouveau patient"]].map(([k, l]) => <button key={k} type="button" onClick={() => setMode(k)} className={`min-h-[34px] px-3.5 rounded-full text-[13px] font-semibold ${mode === k ? "bg-[#0B3A5C] text-white" : "bg-white"}`} data-testid={`staff-booking-mode-${k}`}>{l}</button>)}</div>
      {mode === "new" ? <FindPatient allowCreate onSelect={onPick} /> : <>
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Nom ou téléphone du patient" className={srch} data-testid="staff-booking-search" />
        {res && <div className="rounded-xl border border-[#E3E9F0] p-1" data-testid="staff-booking-results">{res.map((p) => <button key={p.id} type="button" onClick={() => onPick(p)} className="w-full text-left px-2.5 py-2 rounded-lg hover:bg-[#F4F8FF] text-sm" data-testid={`staff-booking-result-${p.id}`}><b className="font-semibold">{titleName(p.name)}</b><span className="text-[#5B6E85]">{p.phone_masked ? `, ${p.phone_masked}` : ""}</span></button>)}
          {!res.length && <p className="p-2 text-[13px] text-[#5B6E85]">Aucun patient trouvé. Utilisez l&apos;onglet « Nouveau patient ».</p>}</div>}
        {recent.length > 0 && <><p className="text-[12.5px] text-[#5B6E85]">Patients récents</p>
          <div className="flex flex-wrap gap-2">{recent.slice(0, 4).map((p) => <button key={p.id} type="button" onClick={() => onPick(p)} className={pill(false)} data-testid={`staff-booking-recent-${p.id}`}>{titleName(p.name)}</button>)}</div></>}</>}
    </div>
  );
};
const todayIso = () => new Date().toISOString().slice(0, 10);
const dayLabel = (d) => (d === todayIso() ? "Aujourd'hui" : new Date(`${d}T12:00:00`).toLocaleDateString("fr-FR", { weekday: "short", day: "numeric", month: "short" }).replace(/^./, (c) => c.toUpperCase()));
const Lbl = ({ children }) => <p className="text-[13px] font-semibold mb-2">{children}</p>;

// Nouveau rendez-vous : patient, jour, créneau libre réel, mode.
export const StaffBookingDialog = ({ open, onOpenChange, doctors, onBooked, presetSlot = null, presetPatient = null, recent = [] }) => {
  const [patient, setPatient] = useState(null);
  const [doctorId, setDoctorId] = useState("");
  const [slots, setSlots] = useState([]);
  const [day, setDay] = useState("");
  const [slot, setSlot] = useState(null);
  const [oral, setOral] = useState(false);
  const consent = useConsentState(doctorId, patient?.id, open && !!patient);
  const [saving, setSaving] = useState(false);
  const [cal, setCal] = useState(false);
  const firstId = presetSlot?.doctor_id || doctors[0]?.id || "";
  const presetId = presetSlot?.id;
  useEffect(() => { if (open) { setPatient(presetPatient); setSlot(null); setOral(false); setDoctorId(firstId); } }, [open, firstId]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!doctorId || !open) return;
    api.get("/slots", { params: { doctor_id: doctorId } }).then(({ data }) => {
      const future = data.items.filter((s) => !s.is_booked && !isPastSlot(s));
      setSlots(future);
      const p = future.find((s) => s.id === presetId);
      setDay(p?.date || future[0]?.date || ""); setSlot(p || null);
    });
  }, [doctorId, open, presetId]);

  const submit = async (confirm = false) => {
    setSaving(true);
    try {
      const { data } = await api.post("/appointments/staff-book", { patient_id: patient.id, slot_id: slot.id, mode: "IN_PERSON", reason: "", oral_consent: !!(consent?.show && oral), confirm_same_day: confirm });
      toast.success(`Rendez-vous confirmé pour ${titleName(patient.name)}, ${dayLabel(data.date).toLowerCase()} à ${hm(data.start_time)}`);
      onOpenChange(false); onBooked();
    } catch (e) {
      const d = e.response?.data?.detail;
      if (d?.code === "same_day") { setSaving(false); if (window.confirm(d.message)) submit(true); return; }
      toast.error(formatApiErrorDetail(d));
    }
    finally { setSaving(false); }
  };
  const days = [...new Set(slots.map((s) => s.date))];
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-[520px] w-[calc(100vw-1rem)] max-h-[90vh] overflow-y-auto rounded-[20px] p-[22px] gap-3.5 text-[#0B3A5C] [&>button]:hidden grid-cols-[minmax(0,1fr)]" data-testid="staff-booking-dialog">
        <div className="flex items-start">
          <div><DialogTitle className="text-[19px] font-semibold">Nouveau rendez-vous</DialogTitle>
            <DialogDescription className="text-[13px] text-[#5B6E85]">Le patient reçoit une confirmation, puis un rappel la veille.</DialogDescription></div>
          <button type="button" onClick={() => onOpenChange(false)} className="ml-auto text-sm font-semibold text-[#5B6E85] min-h-[36px]" data-testid="staff-booking-close">Fermer</button>
        </div>
        <div><Lbl>Patient</Lbl>
          {patient ? <div className="flex items-center gap-2"><span className={pill(true)} data-testid="staff-booking-patient">{titleName(patient.name)}</span>
            {!presetPatient && <button type="button" onClick={() => setPatient(null)} className="text-sm font-semibold text-[#1F5FD1]" data-testid="staff-booking-change">Changer</button>}</div>
            : <PatientPick onPick={setPatient} recent={recent} />}
        </div>
        {doctors.length > 1 && <Select value={doctorId} onValueChange={setDoctorId}>
          <SelectTrigger data-testid="staff-booking-doctor"><SelectValue placeholder="Médecin" /></SelectTrigger>
          <SelectContent>{doctors.map((d) => <SelectItem key={d.id} value={d.id}>{d.name}</SelectItem>)}</SelectContent>
        </Select>}
        <div><Lbl>Jour</Lbl>
          {!days.length && <p className="text-sm text-[#5B6E85]">Aucun créneau disponible.</p>}
          <div className="flex flex-wrap gap-2 items-center" data-testid="staff-booking-days">
            {days.slice(0, 3).map((d) => <button key={d} type="button" onClick={() => { setDay(d); setSlot(null); }} className={pill(day === d)} data-testid={`staff-booking-day-${d}`}>{dayLabel(d)}</button>)}
            {days.length > 3 && <Popover open={cal} onOpenChange={setCal}><PopoverTrigger asChild><button type="button" className={pill(!days.slice(0, 3).includes(day))} data-testid="staff-booking-calendar">{days.slice(0, 3).includes(day) ? "Autre jour" : dayLabel(day)}</button></PopoverTrigger>
              <PopoverContent className="w-auto p-0" align="start"><Calendar mode="single" locale={fr} selected={day ? new Date(`${day}T12:00:00`) : undefined}
                disabled={(d) => !days.includes(isoD(d))} onSelect={(d) => { if (d) { setDay(isoD(d)); setSlot(null); setCal(false); } }} /></PopoverContent></Popover>}
          </div>
        </div>
        <div><Lbl>Créneau libre</Lbl>
          <div className="flex flex-col gap-2.5" data-testid="staff-booking-slots">
            {[["Matin", (s) => s.start_time < "12:00"], ["Après-midi", (s) => s.start_time >= "12:00"]].map(([g, f]) => { const l = slots.filter((s) => s.date === day && f(s)); return l.length > 0 && <div key={g}><p className="text-[12.5px] text-[#5B6E85] mb-1.5">{g}</p><div className="flex flex-wrap gap-2">
            {l.map((s) => <button key={s.id} type="button" onClick={() => setSlot(s)} className={pill(slot?.id === s.id)} data-testid={`staff-booking-slot-${s.id}`}>{hFmt(s.start_time)}</button>)}</div></div>; })}
          </div>
        </div>
        <div><Lbl>Mode</Lbl><div className="flex flex-wrap gap-2"><span className={pill(true)}>Au cabinet</span><span className={pill(false, true)} aria-disabled="true" data-testid="staff-booking-video">Vidéo (bientôt)</span></div></div>
        <ConsentCheck state={consent} oral checked={oral} onChange={setOral} />
        <div className="flex gap-2.5 justify-end">
          <button type="button" onClick={() => onOpenChange(false)} className="min-h-[44px] px-4 rounded-xl border-[1.5px] border-[#C4D2E4] bg-white text-sm font-semibold" data-testid="staff-booking-cancel">Annuler</button>
          <button type="button" onClick={() => submit()} disabled={!patient || !slot || saving} className="min-h-[44px] px-4 rounded-xl bg-[#1F5FD1] text-white text-sm font-semibold disabled:opacity-50 shadow-[0_6px_14px_rgba(31,95,209,.25)]" data-testid="staff-booking-submit">
            {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : "Confirmer le rendez-vous"}</button>
        </div>
      </DialogContent>
    </Dialog>
  );
};
