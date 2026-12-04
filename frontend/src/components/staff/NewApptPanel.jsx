import { useEffect, useState } from "react";
import { Loader2 } from "lucide-react";
import { toast } from "sonner";
import api from "@/lib/api";
import { isPastSlot, titleName, hFmt } from "@/lib/format";
import { ConsentCheck, useConsentState } from "@/components/ConsentCheck";
import { SidePanel, fieldCls, lblCls, btnPrimary, btnLine, initials, dmy, intlMask, frError, ErrBox, FieldErr, errBorder } from "@/components/staff/SidePanel";

const toIso = (v) => { const m = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(v || ""); return m ? `${m[3]}-${m[2]}-${m[1]}` : ""; };
export const maskDate = (v) => { const d = v.replace(/\D/g, "").slice(0, 8); return [d.slice(0, 2), d.slice(2, 4), d.slice(4)].filter(Boolean).join("/"); };
const LONG = (iso, t) => `${new Date(`${iso}T12:00:00Z`).toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long", timeZone: "UTC" }).replace(/^./, (c) => c.toUpperCase())}${t ? ` à ${hFmt(t)}` : ""}`;
const born = (p) => [p.birth_date && `Né(e) le ${dmy(p.birth_date)}`, intlMask(p.phone_masked)].filter(Boolean).join(", ");

// Message bleu : ce téléphone appartient déjà à un patient.
const Dup = ({ p, onPick }) => (
  <div className="rounded-xl bg-[#EAF1FD] border-l-[3px] border-[#1F5FD1] px-3.5 py-2.5 text-[13px]" data-testid="dup-phone-msg">
    Ce numéro appartient déjà à <b>{titleName(p.name).replace(/\.$/, "")}</b>{p.ds_code ? ` (${p.ds_code})` : ""}.{" "}
    <button type="button" onClick={() => onPick(p)} className="font-semibold text-[#1F5FD1] underline" data-testid="dup-pick">Choisir ce patient</button></div>
);

// Création d'un patient (prénom, nom, naissance, téléphone), doublon signalé avant l'envoi.
export const PatientCreate = ({ onCreated, onPick, onCancel }) => {
  const [f, setF] = useState({ first_name: "", last_name: "", birth: "", phone: "" });
  const [dup, setDup] = useState(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const set = (k) => (e) => { setErr(""); setF({ ...f, [k]: k === "birth" ? maskDate(e.target.value) : k === "phone" ? e.target.value.replace(/\D/g, "").slice(0, 9) : e.target.value }); };
  useEffect(() => {
    setDup(null);
    if (f.phone.length !== 9) return;
    api.get("/patients/lookup", { params: { phone: `+224${f.phone}` } }).then(({ data }) => setDup(data.patient)).catch(() => {});
  }, [f.phone]);
  const ok = f.first_name.trim() && f.last_name.trim() && toIso(f.birth) && f.phone.length === 9 && !dup;
  const save = async () => {
    setBusy(true);
    try {
      const { data } = await api.post("/patients", { first_name: f.first_name.trim(), last_name: f.last_name.trim(), birth_date: toIso(f.birth), phone: `+224${f.phone}` });
      toast.success(`Patient créé : ${titleName(data.name)}`); onCreated({ ...data, phone_masked: `${f.phone.slice(0, 3)} •• •• ${f.phone.slice(-2)}` });
    } catch (e) {
      const d = e.response?.data?.detail;
      if (d?.code === "PATIENT_EXISTS") setDup(d.patient); else setErr(frError(e));
    } finally { setBusy(false); }
  };
  return (
    <div className="rounded-xl border border-[#E3E9F0] p-3.5 space-y-3" data-testid="patient-create">
      <div className="grid grid-cols-2 gap-2.5">
        <label className={lblCls}>Prénom<input value={f.first_name} onChange={set("first_name")} className={`${fieldCls} mt-1.5 font-normal`} data-testid="pc-first" /></label>
        <label className={lblCls}>Nom<input value={f.last_name} onChange={set("last_name")} className={`${fieldCls} mt-1.5 font-normal`} data-testid="pc-last" /></label>
      </div>
      <div className="grid grid-cols-2 gap-2.5">
        <label className={lblCls}>Date de naissance<input value={f.birth} onChange={set("birth")} inputMode="numeric" placeholder="JJ/MM/AAAA" className={`${fieldCls} mt-1.5 font-normal`} data-testid="pc-birth" /></label>
        <label className={lblCls}>Téléphone<div className="mt-1.5 flex items-center rounded-xl border-[1.5px] border-[#C4D2E4] bg-white focus-within:border-[#1F5FD1]"><span className="pl-3 text-sm text-[#5B6E85]">+224</span>
          <input value={f.phone} onChange={set("phone")} inputMode="numeric" placeholder="622 00 00 00" className="w-full min-h-[41px] rounded-xl px-2 text-[16px] md:text-sm font-normal focus:outline-none" data-testid="pc-phone" /></div></label>
      </div>
      {dup && <Dup p={dup} onPick={onPick} />}
      {f.phone && f.phone.length !== 9 && <FieldErr msg="Le numéro doit contenir 9 chiffres" testId="pc-err-phone" />}
      <ErrBox testId="pc-fail">{err}</ErrBox>
      <div className="flex gap-2 justify-end">
        {onCancel && <button type="button" onClick={onCancel} className="min-h-[40px] px-4 rounded-xl border border-[#DCE4EE] text-sm font-semibold" data-testid="pc-cancel">Annuler</button>}
        <button type="button" onClick={save} disabled={!ok || busy} className="min-h-[40px] px-4 rounded-xl bg-[#1F5FD1] text-white text-sm font-semibold disabled:opacity-50" data-testid="pc-save">{busy ? <Loader2 className="w-4 h-4 animate-spin" /> : "Créer le patient"}</button>
      </div>
    </div>
  );
};

// Recherche du patient avec résultats pendant la saisie, ou création.
const PatientField = ({ patient, setPatient, doctorId, locked }) => {
  const [q, setQ] = useState("");
  const [res, setRes] = useState(null);
  const [creating, setCreating] = useState(false);
  useEffect(() => {
    if (q.trim().length < 2) { setRes(null); return undefined; }
    const t = setTimeout(() => api.get("/patients/mine", { params: { q: q.trim(), limit: 6, doctor_id: doctorId } }).then(({ data }) => setRes(data.items)).catch(() => setRes([])), 250);
    return () => clearTimeout(t);
  }, [q, doctorId]);
  if (patient) return (
    <div className="flex items-center gap-2.5 rounded-xl bg-[#F4F6F9] px-3 py-2.5" data-testid="na-patient">
      <span className="w-8 h-8 rounded-full bg-[#E8EEF9] text-[#1F5FD1] text-[11.5px] font-bold flex items-center justify-center">{initials(titleName(patient.name))}</span>
      <span className="min-w-0 flex-1"><b className="block text-sm truncate">{titleName(patient.name)}</b><span className="text-[12px] text-[#5B6E85]">{born(patient)}</span></span>
      {!locked && <button type="button" onClick={() => { setPatient(null); setQ(""); }} className="text-[13px] font-semibold text-[#1F5FD1]" data-testid="na-patient-change">Changer</button>}</div>
  );
  return (
    <div className="space-y-2">
      <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Nom, téléphone ou identifiant" className={fieldCls} data-testid="na-search" autoFocus />
      {res && <div className="rounded-xl border border-[#E3E9F0] p-1" data-testid="na-results">{res.map((p) => (
        <button key={p.id} type="button" onClick={() => setPatient(p)} className="w-full flex items-center gap-2.5 text-left px-2.5 py-2 rounded-lg hover:bg-[#F4F8FF]" data-testid={`na-result-${p.id}`}>
          <span className="w-8 h-8 rounded-full bg-[#E8EEF9] text-[#1F5FD1] text-[11.5px] font-bold flex items-center justify-center shrink-0">{initials(titleName(p.name))}</span>
          <span className="min-w-0"><b className="block text-sm truncate">{titleName(p.name)}</b><span className="text-[12px] text-[#5B6E85]">{born(p)}</span></span></button>))}
        {!res.length && <p className="p-2 text-[13px] text-[#5B6E85]">Aucun patient trouvé.</p>}</div>}
      {creating ? <PatientCreate onCreated={setPatient} onPick={setPatient} onCancel={() => setCreating(false)} />
        : <button type="button" onClick={() => setCreating(true)} className="text-[13.5px] font-semibold text-[#1F5FD1] min-h-[32px]" data-testid="na-create">+ Créer un patient</button>}
    </div>
  );
};

// Panneau « Nouveau rendez-vous » : patient, médecin, date, heure libre, durée, type, note administrative.
export const NewApptPanel = ({ doctors, doctorId: d0, preset, presetPatient, onClose, onBooked }) => {
  const [patient, setPatient] = useState(presetPatient || null);
  const [doctorId, setDoctorId] = useState(d0 || doctors[0]?.id || "");
  const [slots, setSlots] = useState([]);
  const [date, setDate] = useState(preset?.date ? dmy(preset.date) : "");
  const [slotId, setSlotId] = useState("");
  const [type, setType] = useState("SCHEDULED");
  const [note, setNote] = useState("");
  const [oral, setOral] = useState(false);
  const [busy, setBusy] = useState(false);
  const [fail, setFail] = useState("");
  const consent = useConsentState(doctorId, patient?.id, !!patient);
  useEffect(() => {
    if (!doctorId) return;
    api.get("/slots", { params: { doctor_id: doctorId } }).then(({ data }) => {
      const free = data.items.filter((s) => !s.is_booked && !isPastSlot(s));
      setSlots(free);
      const p = free.find((s) => preset && s.date === preset.date && s.start_time === preset.time);
      if (p) setSlotId(p.id); else if (!preset?.date && free[0]) setDate(dmy(free[0].date));
    }).catch(() => setSlots([]));
  }, [doctorId]); // eslint-disable-line react-hooks/exhaustive-deps
  const iso = toIso(date);
  const dayFree = slots.filter((s) => s.date === iso);
  const slot = dayFree.find((s) => s.id === slotId);
  const dur = slot ? (Number(slot.end_time.slice(0, 2)) * 60 + Number(slot.end_time.slice(3))) - (Number(slot.start_time.slice(0, 2)) * 60 + Number(slot.start_time.slice(3))) : 30;
  const submit = async (confirm = false) => {
    setBusy(true);
    try {
      const { data } = await api.post("/appointments/staff-book", { patient_id: patient.id, slot_id: slot.id, mode: "IN_PERSON", reason: "", oral_consent: !!(consent?.show && oral), admin_note: note.trim(), visit_type: type, confirm_same_day: confirm });
      toast.success(`Rendez-vous confirmé pour ${titleName(data.patient_name || patient.name)}, ${LONG(data.date, data.start_time).toLowerCase()}`);
      onBooked(data); onClose();
    } catch (e) {
      const d = e.response?.data?.detail;
      if (d?.code === "same_day") { setBusy(false); if (window.confirm(d.message)) submit(true); return; }
      setFail(frError(e));
    } finally { setBusy(false); }
  };
  const sel = `${fieldCls} appearance-none bg-[url('data:image/svg+xml;utf8,<svg xmlns=%22http://www.w3.org/2000/svg%22 width=%2212%22 height=%2212%22 viewBox=%220 0 24 24%22 fill=%22none%22 stroke=%22%230B3A5C%22 stroke-width=%222.5%22><path d=%22M6 9l6 6 6-6%22/></svg>')] bg-no-repeat bg-[right_12px_center] pr-8 font-semibold`;
  return (
    <SidePanel title="Nouveau rendez-vous" sub={iso ? LONG(iso, slot?.start_time) : "Choisissez une date et une heure"} onClose={onClose} testId="new-appt-panel"
      footer={<><button type="button" onClick={onClose} className={btnLine} data-testid="na-cancel">Annuler</button>
        <button type="button" onClick={() => submit()} disabled={!patient || !slot || busy} className={btnPrimary} data-testid="na-submit">{busy ? <Loader2 className="w-5 h-5 animate-spin mx-auto" /> : "Confirmer le rendez-vous"}</button></>}>
      <div><p className={lblCls}>Patient</p><PatientField patient={patient} setPatient={setPatient} doctorId={doctorId} locked={!!presetPatient} /></div>
      <label className={lblCls}>Médecin
        <select value={doctorId} onChange={(e) => { setDoctorId(e.target.value); setSlotId(""); }} className={`${sel} mt-1.5`} data-testid="na-doctor">{doctors.map((d) => <option key={d.id} value={d.id}>{titleName(d.name)}</option>)}</select></label>
      <div className="grid grid-cols-2 gap-2.5">
        <label className={lblCls}>Date<input value={date} onChange={(e) => { setDate(maskDate(e.target.value)); setSlotId(""); }} inputMode="numeric" placeholder="JJ/MM/AAAA" className={`${fieldCls} mt-1.5 font-normal`} data-testid="na-date" /></label>
        <label className={lblCls}>Heure
          <select value={slotId} onChange={(e) => setSlotId(e.target.value)} disabled={!dayFree.length} className={`${sel} mt-1.5 disabled:opacity-60`} data-testid="na-time">
            <option value="">{iso ? (dayFree.length ? "Choisir" : "Aucun créneau libre") : "Date d'abord"}</option>
            {dayFree.map((s) => <option key={s.id} value={s.id}>{hFmt(s.start_time)}</option>)}</select></label>
      </div>
      <p className="text-[13px] text-[#5B6E85]" data-testid="na-duration">Durée : {dur} min (réglée par le médecin)</p>
      <label className={lblCls}>Type<select value={type} onChange={(e) => setType(e.target.value)} className={`${sel} mt-1.5`} data-testid="na-type"><option value="SCHEDULED">Consultation</option><option value="FOLLOW_UP">Contrôle</option></select></label>
      <label className={lblCls}>Note administrative <span className="font-normal text-[#8A9AAE]">(jamais médicale)</span>
        <input value={note} onChange={(e) => setNote(e.target.value)} maxLength={200} placeholder="Ex. vient accompagné" className={`${fieldCls} mt-1.5 font-normal`} data-testid="na-note" /></label>
      <ConsentCheck state={consent} oral checked={oral} onChange={setOral} />
      <p className="rounded-xl bg-[#F4F6F9] border-l-[3px] border-[#1F5FD1] px-3.5 py-2.5 text-[13px] text-[#34506B]">Le patient reçoit une confirmation, puis un rappel la veille.</p>
      <ErrBox testId="na-fail">{fail}</ErrBox>
    </SidePanel>
  );
};
