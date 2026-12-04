import { useState } from "react";
import { toast } from "sonner";
import api from "@/lib/api";
import { errText } from "@/lib/clinic";
import { titleName } from "@/lib/format";
import { Btn, ErrorText, Field, INPUT } from "@/components/clinic/ClinicUi";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { CoverageFields, EMPTY_COVERAGE } from "@/components/clinic/CoverageFields";

const newKey = () => (window.crypto?.randomUUID ? window.crypto.randomUUID() : `${Date.now()}-${Math.random().toString(36).slice(2)}`);
const hm = (t) => (t || "").slice(0, 5).replace(/^0/, "").replace(":", " h ");
const pill = (on) => `min-h-[44px] px-3 rounded-xl border-[1.5px] text-sm font-semibold transition-colors ${on ? "border-[#0E6B47] bg-[#EAF7F0] text-[#0E6B47]" : "border-[#DCE4EE] bg-white text-[#0B3A5C] hover:bg-[#F4F6F9]"}`;

const NewPatient = ({ onCreated, q, short }) => {
  const [f, setF] = useState({ name: /\d/.test(q) ? "" : q, phone: /\d/.test(q) ? q : "", birth_date: "", sex: "" });
  const [key] = useState(newKey);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const save = async () => {
    setErr(""); setBusy(true);
    try { const { data } = await api.post("/clinic/patients", { ...f, sex: f.sex || null, birth_date: f.birth_date || null, idempotency_key: key }); onCreated({ id: data.id, name: f.name }); }
    catch (e) { setErr(errText(e)); } finally { setBusy(false); }
  };
  return (
    <div className="space-y-3 border-t border-[#EEF2F6] pt-3" data-testid="visit-new-patient">
      <p className="text-sm font-semibold text-[#0B3A5C]">Nouveau patient</p>
      <div className="grid sm:grid-cols-2 gap-3">
        <Field label="Nom complet"><input className={INPUT} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} data-testid="visit-np-name" /></Field>
        <Field label="Téléphone"><input className={INPUT} inputMode="tel" value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} data-testid="visit-np-phone" /></Field>
        {!short && <Field label="Date de naissance"><input className={INPUT} type="date" value={f.birth_date} onChange={(e) => setF({ ...f, birth_date: e.target.value })} data-testid="visit-np-birth" /></Field>}
        {!short && <Field label="Sexe"><select className={INPUT} value={f.sex} onChange={(e) => setF({ ...f, sex: e.target.value })} data-testid="visit-np-sex"><option value="">Non précisé</option><option value="F">Femme</option><option value="M">Homme</option></select></Field>}
      </div>
      <ErrorText testId="visit-np-error">{err}</ErrorText>
      <Btn onClick={save} disabled={busy || f.name.length < 3 || f.phone.replace(/\D/g, "").length < 9} className="w-full sm:w-auto" data-testid="visit-np-save">Créer la fiche</Btn>
    </div>
  );
};

const DoctorPick = ({ doctors, doctor, setDoctor }) => (
  <Field label="Médecin">
    <div className="grid grid-cols-1 sm:grid-cols-3 gap-2" data-testid="visit-doctor-pick">
      {doctors.map((d) => <button key={d.user_id} type="button" onClick={() => setDoctor(d.user_id)} className={pill(doctor === d.user_id)} data-testid={`visit-doctor-${d.user_id}`}>{d.name}</button>)}
      {doctors.length > 1 && <button type="button" onClick={() => setDoctor("first")} className={pill(doctor === "first")} data-testid="visit-doctor-first">Le premier libre</button>}
    </div>
  </Field>
);

// Recherche obligatoire avant toute création, pour éviter les doublons.
export const NewVisitDialog = ({ kind, doctors, onClose, onDone }) => {
  const walk = kind === "sans_rdv";
  const [q, setQ] = useState("");
  const [res, setRes] = useState(null);
  const [pick, setPick] = useState(null);
  const [doctor, setDoctor] = useState(doctors.length === 1 ? doctors[0].user_id : "");
  const [motif, setMotif] = useState("");
  const [create, setCreate] = useState(false);
  const [cov, setCov] = useState(EMPTY_COVERAGE);
  const [key] = useState(newKey);
  const [err, setErr] = useState("");
  const [appt, setAppt] = useState(null);
  const [busy, setBusy] = useState(false);
  const search = async () => {
    setErr(""); setCreate(false);
    try { const { data } = await api.get("/clinic/patients/search", { params: { q } }); setRes(data.items); } catch (e) { setErr(errText(e)); }
  };
  const submit = async (send) => {
    setErr(""); setBusy(true);
    try {
      const { data } = await api.post("/clinic/visits", { patient_id: pick.id, kind, doctor_user_id: walk ? doctor : null, idempotency_key: key, coverage: cov, motif });
      if (send === "nurse") await api.post("/clinic/visits/send-to-nurse", { visit_id: data.id, idempotency_key: `${key}-n` });
      if (send === "doctor") await api.post(`/clinic/visits/${data.id}/to-doctor`);
      toast.success(`${send === "nurse" ? "Envoyé à l'infirmier" : send === "doctor" ? "Envoyé directement au médecin" : "Patient à l'accueil"} : n° ${data.tracking_number}`); onDone(data);
    } catch (e) {
      const d = e.response?.data?.detail;
      if (d?.code === "has_appt") setAppt(d); else setErr(errText(e));
    } finally { setBusy(false); }
  };
  const arriveAppt = () => { setBusy(true); api.post(`/clinic/visits/${appt.visit_id}/arrive`).then(({ data }) => { toast.success(`Rendez-vous marqué arrivé : n° ${data.tracking_number}`); onDone(data); }).catch((e) => setErr(errText(e))).finally(() => setBusy(false)); };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-lg max-sm:w-screen max-sm:max-w-none max-sm:h-[100dvh] max-sm:rounded-none overflow-y-auto overflow-x-hidden" data-testid="visit-dialog">
        <DialogHeader><DialogTitle className="font-heading text-[#0B3A5C]">{walk ? "Patient sans rendez-vous" : "Labo seul (ordonnance externe)"}</DialogTitle></DialogHeader>
        {!pick ? <div className="space-y-3 min-w-0">
          <Field label="Patient (nom, DS-ID ou téléphone)">
            <div className="flex flex-col sm:flex-row gap-2"><input className={INPUT} value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === "Enter" && q.trim().length > 1 && search()} data-testid="visit-search-input" />
              <Btn onClick={search} disabled={q.trim().length < 2} data-testid="visit-search-btn">Rechercher</Btn></div>
          </Field>
          {res && <div data-testid="visit-search-results">
            {res.map((u) => <button key={u.id} type="button" onClick={() => setPick(u)} className="w-full text-left px-3 py-2.5 rounded-xl hover:bg-[#EEF3FC] border-b border-[#EEF2F6] break-words" data-testid={`visit-result-${u.id}`}>
              <span className="font-semibold text-[#0B3A5C]">{titleName(u.name)}</span> <span className="text-[13px] text-[#5F7085]">· {u.ds_code} · {u.phone}{u.birth_year && ` · né(e) en ${u.birth_year}`}</span></button>)}
            {!res.length && <p className="text-sm text-[#5F7085] py-2" data-testid="visit-search-empty">Aucun patient trouvé.</p>}
            {!create && <Btn kind="ghost" className="mt-2 w-full sm:w-auto" onClick={() => setCreate(true)} data-testid="visit-create-patient">Nouveau patient</Btn>}
          </div>}
          {create && <NewPatient q={q} onCreated={setPick} short={walk} />}
        </div> : appt ? <div className="space-y-3" data-testid="visit-has-appt">
          <p className="text-sm text-[#34506B]">{appt.message} Pas de nouveau passage : marquez son rendez-vous arrivé.</p>
          <Btn onClick={arriveAppt} disabled={busy} className="w-full" data-testid="visit-arrive-appt">Marquer arrivé son rendez-vous de {hm(appt.time)}</Btn>
          <button type="button" onClick={() => { setAppt(null); setPick(null); }} className="w-full text-sm font-semibold text-[#1F5FD1]" data-testid="visit-has-appt-back">Choisir un autre patient</button>
        </div> : <div className="space-y-3 min-w-0">
          <p className="text-sm text-[#34506B] break-words" data-testid="visit-picked">Patient : <span className="font-semibold text-[#0B3A5C]">{titleName(pick.name)}</span>{pick.ds_code && ` · ${pick.ds_code}`} <button type="button" className="ml-2 text-[#1F5FD1] font-semibold" onClick={() => setPick(null)} data-testid="visit-change-patient">Changer</button></p>
          {walk && <DoctorPick doctors={doctors} doctor={doctor} setDoctor={setDoctor} />}
          {walk && <Field label="Motif (facultatif)"><input className={INPUT} value={motif} maxLength={200} onChange={(e) => setMotif(e.target.value)} placeholder="ex. renouvellement d'ordonnance" data-testid="visit-motif" /></Field>}
          <CoverageFields c={cov} setC={setCov} />
          {walk ? <>
            <div className="flex flex-col sm:flex-row gap-2">
              <button type="button" disabled={busy || !doctor} onClick={() => submit("nurse")} className="flex-1 min-h-[44px] rounded-xl bg-[#0E6B47] text-white text-sm font-semibold disabled:opacity-50" data-testid="visit-send-nurse">Envoyer à l&apos;infirmier</button>
              <button type="button" disabled={busy || !doctor} onClick={() => submit("doctor")} className="flex-1 min-h-[44px] rounded-xl border-[1.5px] border-[#0E6B47] text-[#0E6B47] bg-white text-sm font-semibold disabled:opacity-50" data-testid="visit-send-doctor">Envoyer au médecin</button>
            </div>
            <button type="button" disabled={busy || !doctor} onClick={() => submit("keep")} className="w-full text-sm font-semibold text-[#34506B] underline disabled:opacity-50" data-testid="visit-keep">Garder à l&apos;accueil pour l&apos;instant</button>
          </> : <Btn onClick={() => submit("keep")} disabled={busy} className="w-full" data-testid="visit-submit">Créer la visite et marquer arrivé</Btn>}
        </div>}
        <ErrorText testId="visit-dialog-error">{err}</ErrorText>
      </DialogContent>
    </Dialog>
  );
};
