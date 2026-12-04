import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { AlertTriangle } from "lucide-react";
import api, { formatApiErrorDetail } from "@/lib/api";
import { toast } from "sonner";
import { useAuth } from "@/context/AuthContext";
import { formatDateFr, formatGNF, hFmt, titleName, statusText } from "@/lib/format";
import { ageOf } from "@/components/BirthDateField";
import { StaffApptActions } from "@/components/StaffApptActions";
import { StaffBookingDialog } from "@/components/StaffBookingDialog";
import { MedicalSummary, card } from "@/components/patient/MedicalSummary";
import { ConsultReadOnly } from "@/components/consult/ConsultReadOnly";
import DocumentsPage, { ApptDocsPanel } from "@/components/DocumentsPage";
import { RescheduleDialog } from "@/components/RescheduleDialog";

const initials = (n) => titleName(n).split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join("") || "P";
const TYPE = (a) => (a.type === "WALK_IN" ? "Sans rendez-vous" : a.mode === "VIDEO" ? "Téléconsultation" : "Consultation");
const PAST_BADGE = { CANCELLED: ["Annulé", "bg-[#EEF2F6] text-[#4E6178]"], NO_SHOW: ["Non venu", "bg-white text-[#5B6E85] border border-dashed border-[#9AA9BA]"], COMPLETED: ["✓ Terminé", "bg-[#E8EEF9] text-[#0B3A5C]"] };
const SEX = { F: "Femme", M: "Homme" };
const MON = ["JANV.", "FÉVR.", "MARS", "AVR.", "MAI", "JUIN", "JUIL.", "AOÛT", "SEPT.", "OCT.", "NOV.", "DÉC."];
const ageTxt = (b) => { const a = ageOf(b); return a === null ? "" : `${a} an${a > 1 ? "s" : ""}`; };

export const ApptTabs = ({ tab, setTab, counts, testId = "appt-tabs" }) => (
  <div className="flex gap-1 border-b border-[#E2E8F0] mb-3" role="tablist" data-testid={testId}>
    {[["up", "À venir"], ["past", "Passés"]].map(([k, l]) => (
      <button key={k} type="button" role="tab" aria-selected={tab === k} onClick={() => setTab(k)} data-testid={`${testId}-${k}`}
        className={`min-h-[44px] px-4 -mb-px border-b-2 text-sm font-semibold transition-colors ${tab === k ? "border-[#1F5FD1] text-[#1F5FD1]" : "border-transparent text-[#5F7085] hover:text-[#0B3A5C]"}`}>{l} ({counts[k]})</button>))}
  </div>
);

const dmy = (iso) => `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}`;
const Row = ({ a, past, onChanged, onDocs }) => {
  const b = a.status === "ARRIVED" && a.date < new Date().toISOString().slice(0, 10) ? ["Arrivé, non consulté", "bg-[#EEF2F6] text-[#4E6178]"] : PAST_BADGE[a.status];
  const paid = a.status === "COMPLETED" && (a.payment_status === "PAID" ? ["Payé", "bg-[#E8EEF9] text-[#1A52B8]"] : ["Non payé", "bg-[#FFF4DC] text-[#6E5110]"]);
  const chip = "text-xs font-semibold rounded-full px-2.5 py-1 whitespace-nowrap";
  return (
    <li className="flex items-center gap-x-3 py-3 min-w-0" data-testid={`file-appt-${a.id}`}>
      <div className="appt-main flex-1 min-w-0 flex flex-col gap-x-3 gap-y-1.5">
        <p className="text-sm min-w-0"><b className="font-semibold whitespace-nowrap">{dmy(a.date)}</b> <span className="text-[#5B6E85] whitespace-nowrap">{hFmt(a.start_time)},</span> <span className="text-[#5B6E85] whitespace-nowrap">{TYPE(a)}</span></p>
        <div className="appt-badges flex gap-1.5 shrink-0">
          <span className={`${chip} ${past && b ? b[1] : "bg-[#EEF1F5] text-[#5F7085]"}`} data-testid={`file-appt-status-${a.id}`}>{past && b ? b[0] : statusText(a)}</span>
          {past && paid && <span className={`${chip} ${paid[1]}`} data-testid={`file-appt-paid-${a.id}`}>{paid[0]}</span>}</div></div>
      <div className="flex gap-1 shrink-0">{past ? a.status === "COMPLETED" && <button type="button" onClick={() => onDocs(a)} className="min-h-[32px] text-sm font-semibold text-[#1F5FD1] whitespace-nowrap" data-testid={`file-appt-docs-${a.id}`}>Documents</button> : <StaffApptActions appt={a} onChanged={onChanged} />}</div>
    </li>
  );
};

const Appts = ({ data, load, onDocs }) => {
  const [tab, setTab] = useState(data.upcoming.length ? "up" : "past");
  const [all, setAll] = useState(false);
  const full = tab === "up" ? data.upcoming : data.past;
  const list = all ? full : full.slice(0, 4);
  return (
    <section className={`${card} px-5 py-[18px] min-w-0 appt-card`} data-testid="patient-file-appts">
      <h3 className="text-base font-semibold mb-2">Rendez-vous</h3>
      <ApptTabs tab={tab} setTab={setTab} counts={{ up: data.upcoming.length, past: data.past.length }} testId="patient-file-tabs" />
      {list.length === 0 ? <p className="text-sm text-[#5F7085] py-3" data-testid="patient-file-empty">{tab === "up" ? "Aucun rendez-vous à venir." : "Aucun rendez-vous passé."}</p>
        : <ul className="divide-y divide-[#EEF1F5]">{list.map((a) => <Row key={a.id} a={a} past={tab === "past"} onChanged={load} onDocs={onDocs} />)}</ul>}
      {full.length > 4 && <button type="button" onClick={() => setAll(!all)} className="mt-1 text-[13.5px] font-semibold text-[#1F5FD1] min-h-[36px]" data-testid="patient-file-appts-more">{all ? "Afficher moins" : `Voir les ${full.length} rendez-vous ${tab === "up" ? "à venir" : "passés"}`}</button>}
    </section>
  );
};

const longD = (iso) => new Date(`${iso}T12:00:00Z`).toLocaleDateString("fr-FR", { weekday: "short", day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }).replace(/^./, (c) => c.toUpperCase());
const NextAppt = ({ a, onChanged, onBook }) => {
  const [moving, setMoving] = useState(false);
  if (!a) return (
    <div className={`${card} px-5 py-4 flex items-center gap-3 shadow-[inset_4px_0_0_#1F5FD1]`} data-testid="patient-next-appt">
      <p className="flex-1 text-sm text-[#5B6E85]">Aucun rendez-vous à venir</p>
      <button type="button" onClick={onBook} className="text-sm font-semibold text-[#1F5FD1] min-h-[36px]" data-testid="patient-next-book">Prendre rendez-vous</button></div>);
  return (
    <div className={`${card} px-5 py-4 flex flex-wrap items-center gap-3.5 shadow-[inset_4px_0_0_#1F5FD1]`} data-testid="patient-next-appt">
      <div className="w-[52px] rounded-xl bg-[#E8EEF9] text-center py-1.5 shrink-0"><p className="text-[10.5px] font-bold text-[#1F5FD1]">{MON[Number(a.date.slice(5, 7)) - 1]}</p><p className="text-lg font-semibold leading-none">{Number(a.date.slice(8, 10))}</p></div>
      <div className="flex-1 min-w-[150px]"><p className="text-[12.5px] text-[#5B6E85]">Prochain rendez-vous</p><p className="font-semibold" data-testid="patient-next-when">{longD(a.date)} à {hFmt(a.start_time)}</p><p className="text-[12.5px] text-[#5B6E85]">{a.type === "FOLLOW_UP" ? "Contrôle" : TYPE(a)}</p></div>
      <button type="button" onClick={() => setMoving(true)} className="w-full sm:w-auto text-sm font-semibold text-[#1F5FD1] min-h-[36px]" data-testid="patient-next-move">Déplacer</button>
      <RescheduleDialog appt={moving ? a : null} staff onClose={() => setMoving(false)} onDone={() => { setMoving(false); onChanged(); }} />
    </div>
  );
};

const Timeline = ({ items, onOpen }) => {
  const navigate = useNavigate();
  const open = (c) => (c.clinic_visit ? navigate(`/medecin?v=clinic-consult&visit=${c.id}`) : onOpen(c));
  return (
  <div className={`${card} px-5 py-[18px] min-w-0`} data-testid="care-timeline">
    <h3 className="text-base font-semibold mb-3">Parcours de soins</h3>
    {!items.length && <p className="text-sm text-[#5B6E85]">Aucune visite pour le moment.</p>}
    <ol className="relative">
      {items.map((c, i) => (
        <li key={c.id} className="relative pl-6 pb-4 last:pb-0" data-testid={`timeline-${c.id}`}>
          {i < items.length - 1 && <span className="absolute left-[5px] top-3 bottom-0 w-px bg-[#C4D2E4]" />}
          <span className="absolute left-0 top-1.5 w-[11px] h-[11px] rounded-full border-2 border-[#1F5FD1] bg-white" />
          <div className="flex items-start gap-2"><div className="flex-1 min-w-0">
            <p className="text-[12.5px] text-[#5B6E85]" data-testid={`timeline-date-${c.id}`}>{formatDateFr((c.date || c.finished_at || "").slice(0, 10))}{c.kind === "sans_rdv" ? " · Sans rendez-vous" : ""}{c.status_label && <span className="ml-1.5 rounded-full bg-[#EEF2F6] text-[#34506B] px-2 py-0.5 text-[11.5px] font-semibold" data-testid={`timeline-status-${c.id}`}>{c.status_label}</span>}</p>
            <p className="font-semibold text-sm" data-testid={`timeline-motif-${c.id}`}>{c.motif || "Motif non précisé"}</p>{c.diagnosis && <p className="text-[13px] text-[#5B6E85]">{c.diagnosis}</p>}
            {c.documents?.length > 0 && <div className="flex flex-wrap gap-1.5 mt-1.5">{c.documents.map((d) => <span key={d} className="rounded-md border border-[#DCE4EE] bg-[#F8FAFC] text-[11.5px] px-2 py-0.5">{d}</span>)}</div>}</div>
            <button type="button" onClick={() => open(c)} className="text-sm font-semibold text-[#1F5FD1] min-h-[36px]" data-testid={`timeline-open-${c.id}`}>Ouvrir</button></div>
        </li>
      ))}
    </ol>
  </div>
  );
};

const Payments = ({ invoices }) => (
  <div className={`${card} px-5 py-[18px]`} data-testid="patient-payments">
    {!invoices.length && <p className="text-sm text-[#5B6E85]">Aucun paiement enregistré.</p>}
    {invoices.map((i) => <div key={i.id} className="flex flex-wrap items-center gap-3 py-2.5 border-t border-[#EEF2F6] first:border-t-0 text-sm">
      <span className="flex-1 min-w-[120px] font-semibold">{formatDateFr((i.paid_at || i.date || "").slice(0, 10))}</span><span className="text-[#5B6E85]">{i.reference}</span>
      <span className="font-semibold">{formatGNF(i.amount_gnf)}</span>
      <span className={`text-xs font-semibold rounded-full px-2.5 py-1 ${i.status === "SUCCESSFUL" ? "bg-[#E8EEF9] text-[#1A52B8]" : "bg-[#FFF4DC] text-[#6E5110]"}`}>{i.status === "SUCCESSFUL" ? "Payé" : "En attente"}</span></div>)}
  </div>
);

const useFile = (pid, doctorId, doc) => {
  const [appts, setAppts] = useState({ upcoming: [], past: [] });
  const [id, setId] = useState(null);
  const [rec, setRec] = useState(null);
  const [cons, setCons] = useState([]);
  const load = useCallback(() => {
    api.get(`/appointments/patient/${pid}`, { params: doctorId ? { doctor_id: doctorId } : {} }).then(({ data }) => setAppts(data)).catch(() => {});
    api.get(`/patients/${pid}/identity`).then(({ data }) => setId(data)).catch(() => {});
    if (doc) {
      api.get(`/records/${pid}`).then(({ data }) => setRec(data)).catch(() => setRec({ limited: true, allergies: [] }));
      api.get(`/consultations/patient/${pid}`).then(({ data }) => setCons(data.items)).catch(() => setCons([]));
    }
  }, [pid, doctorId, doc]);
  useEffect(() => { load(); }, [load]);
  return { appts, id, rec, cons, load };
};

const MyConsults = ({ items, onOpen, patientId }) => (
  <section className="bg-white rounded-2xl border border-[#E3E9F0] p-5" data-testid="my-consults">
    <h3 className="text-base font-semibold mb-1">Mes consultations avec ce patient</h3>
    {items.length === 0 && <p className="text-sm text-[#5B6E85] py-2">Aucune consultation terminée pour l&apos;instant.</p>}
    {items.map((c) => (
      <div key={c.id} className="flex flex-wrap items-center gap-3 py-3 border-t border-[#EEF2F6] first-of-type:border-t-0" data-testid={`my-consult-${c.id}`}>
        <div className="flex-1 min-w-[10rem]"><p className="text-sm font-semibold">{new Date(`${(c.date || c.finished_at || "").slice(0, 10)}T12:00:00`).toLocaleDateString("fr-FR", { day: "numeric", month: "long", year: "numeric" })}</p>
          <p className="text-[12.5px] text-[#5B6E85]">{c.diagnosis || c.motif || "Sans diagnostic"}</p></div>
        <span className="rounded-full bg-[#0B3A5C] text-white text-[11.5px] font-semibold px-2.5 py-1">{c.status_label || "Terminée"}</span>
        {c.clinic_visit ? <span className="text-[12.5px] text-[#5B6E85]" data-testid={`my-consult-clinic-${c.id}`}>Consultation en clinique</span>
          : <button type="button" onClick={() => onOpen(c)} className="text-sm font-semibold text-[#1F5FD1] min-h-[40px]" data-testid={`my-consult-open-${c.id}`}>Voir la consultation</button>}
      </div>))}
    <div className="flex flex-wrap items-center gap-3 pt-3 border-t border-[#EEF2F6] text-[#5B6E85]" data-testid="other-consults-locked">
      <div className="flex-1 min-w-[10rem]"><p className="text-sm font-semibold">Consultations avec d&apos;autres médecins</p><p className="text-[12.5px]">Visibles avec l&apos;accord du patient</p></div>
      <button type="button" onClick={() => api.post("/care/code/request", { patient_id: patientId }).then(() => toast.success("Code envoyé au patient")).catch((e) => toast.error(formatApiErrorDetail(e.response?.data?.detail)))} className="text-sm font-semibold text-[#1F5FD1] min-h-[40px]" data-testid="other-consults-code">Demander un code</button>
    </div>
  </section>
);

// Fiche patient : identité, allergie, onglets. Secrétaire : identité, rendez-vous et paiements seulement.
export const PatientFile = ({ patient, doctors, doctorId, onConsult, consultLabel = "Démarrer une consultation", noMoney = false, onBooked, onBack, onEditConsult, openAppt, onOpened, children }) => {
  const { user } = useAuth();
  const doc = user?.role === "doctor";
  const { appts, id, rec, cons, load } = useFile(patient.id, doctorId, doc);
  const [tab, setTab] = useState("syn");
  const [booking, setBooking] = useState(false);
  const [open, setOpen] = useState(null);
  const [docsN, setDocsN] = useState(0);
  const [docsAppt, setDocsAppt] = useState(null);
  // Consultation terminée rouverte (agenda, écran de fin) : toujours en lecture seule.
  useEffect(() => {
    if (!openAppt) return;
    const c = cons.find((x) => x.appointment_id === openAppt || x.id === openAppt);
    if (c) { setOpen(c); onOpened?.(); }
  }, [openAppt, cons]); // eslint-disable-line react-hooks/exhaustive-deps
  const name = id?.name || patient.name;
  const full = doc && rec && !rec.limited;
  const allergies = doc ? rec?.allergies || [] : [];
  const vit = [...(rec?.vitals_history || [])].reverse()[0] || rec?.vitals || {};
  if (open) return <ConsultReadOnly item={open} patientName={name} onBack={() => setOpen(null)} onEdit={(c) => onEditConsult?.({ ...open, ...c })} />;
  const invoices = id?.invoices || [];
  const tabs = [["syn", "Synthèse"], full && ["cons", "Consultations", cons.length], full && ["docs", "Documents", docsN], !noMoney && ["pay", "Paiements", invoices.length]].filter(Boolean);
  const cols = [["Âge", ageTxt(id?.birth_date)], ["Né(e) le", id?.birth_date ? `${id.birth_date.slice(8, 10)}/${id.birth_date.slice(5, 7)}/${id.birth_date.slice(0, 4)}` : ""],
    ["Sexe", SEX[id?.sex] || "Non renseigné"], full && ["Poids", vit.poids ? `${vit.poids} kg` : "–"], ["Téléphone", id?.phone || "Non renseigné"]].filter(Boolean);
  return (
    <div className="flex flex-col gap-4 text-[#0B3A5C]" data-testid="patient-file">
      {onBack && <button type="button" onClick={onBack} className="self-start text-sm font-semibold text-[#1F5FD1] min-h-[36px]" data-testid="patient-file-back">← Patients</button>}
      <div className={`${card} p-5 md:px-6 flex flex-wrap items-center gap-4 md:gap-5`}>
        <span className="w-16 h-16 rounded-full bg-[#1F5FD1] text-white text-xl font-semibold flex items-center justify-center shrink-0">{initials(name)}</span>
        <div className="flex-[1_1_100%] md:flex-1 min-w-0 md:min-w-[470px]">
          <h1 className="text-2xl md:text-[26px] font-semibold break-words md:truncate" title={titleName(name)} data-testid="patient-file-name">{titleName(name)}</h1>
          <div className="grid grid-cols-2 sm:grid-cols-4 md:flex md:flex-wrap gap-x-6 gap-y-2.5 mt-2 min-w-0 [&>*]:min-w-0 [&>*]:break-words" data-testid="patient-file-identity">
            {cols.map(([k, val]) => <div key={k} className={k === "Téléphone" ? "col-span-4 md:col-span-1" : ""}><p className="text-xs text-[#5B6E85]">{k}</p><p className="text-sm font-semibold whitespace-nowrap">{val || "–"}</p></div>)}
          </div>
        </div>
        <div className="flex flex-col-reverse md:flex-row gap-2.5 w-full md:w-auto md:ml-auto">
          <button type="button" onClick={() => setBooking(true)} className="min-w-0 min-h-[44px] px-3 md:px-4 rounded-xl border-[1.5px] border-[#C4D2E4] bg-white text-[13px] md:text-sm font-semibold" data-testid="patient-file-book">Nouveau RDV</button>
          {doc && onConsult && <button type="button" onClick={onConsult} className="min-w-0 min-h-[44px] px-3 md:px-4 rounded-xl bg-[#1F5FD1] text-white text-[13px] md:text-sm font-semibold shadow-[0_6px_14px_rgba(31,95,209,.25)] leading-tight" data-testid="patient-file-consult">{consultLabel}</button>}
        </div>
      </div>
      {allergies.length > 0 && <div className="flex items-center gap-2.5 rounded-xl border border-[#F2C86A] bg-[#FFF4DC] shadow-[inset_4px_0_0_#F2A516] px-4 py-3 text-sm font-semibold text-[#5C4510]" data-testid="patient-allergy-banner"><AlertTriangle className="w-[18px] h-[18px] text-[#B7791F]" />Allergie : {allergies.join(", ").toLowerCase()}</div>}
      {doc && rec && !allergies.length && <div className="rounded-xl border border-[#E3E9F0] bg-white px-4 py-2.5 text-sm text-[#5B6E85]" data-testid="patient-no-allergy">{rec.no_known_allergy ? "Aucune allergie connue" : "Allergies non renseignées"}</div>}
      {children}
      <div className="flex gap-5 overflow-x-auto no-scrollbar border-b border-[#E3E9F0]" role="tablist" data-testid="patient-file-tabs-main">
        {tabs.map(([k, l, n]) => <button key={k} type="button" role="tab" aria-selected={tab === k} onClick={() => setTab(k)} className={`min-h-[44px] -mb-px border-b-2 text-sm font-semibold whitespace-nowrap ${tab === k ? "border-[#0B3A5C] text-[#0B3A5C]" : "border-transparent text-[#5B6E85]"}`} data-testid={`patient-tab-${k}`}>{l}{n ? <span className="font-normal text-[#8A9AAE]"> ({n})</span> : ""}</button>)}
      </div>
      {tab === "syn" && <>
        {false && doc && rec?.limited && <div className="rounded-2xl border border-[#C4D2E4] bg-[#F4F8FF] px-5 py-4 text-sm" data-testid="patient-no-share"><b>Ce patient n&apos;a pas encore partagé son dossier avec vous.</b>
          <p className="text-[#5B6E85] mt-1">Demandez-lui d&apos;autoriser votre accès depuis son espace DocSoins (Profil, puis Accès à mon dossier), ou demandez-lui le code d&apos;accès à usage unique lors de sa venue.</p></div>}
        <div className="grid grid-cols-1 lg:grid-cols-2 lg:grid-rows-[auto_1fr] gap-4 items-start" data-testid="patient-synthese">
          <div className="min-w-0 lg:col-start-2 lg:row-start-1"><NextAppt a={appts.upcoming[0]} onChanged={load} onBook={() => setBooking(true)} /></div>
          <div className="min-w-0 flex flex-col gap-4 lg:col-start-1 lg:row-start-1 lg:row-span-2">
            {full && <MedicalSummary record={rec} sex={id?.sex} patientId={patient.id} onSaved={load} />}
            <Appts key={`${appts.upcoming.length}-${appts.past.length}`} data={appts} load={load} onDocs={setDocsAppt} />
          </div>
          <div className="min-w-0 flex flex-col gap-4 lg:col-start-2 lg:row-start-2">
            {full && <Timeline items={cons} onOpen={setOpen} />}
            {doc && rec?.limited && <MyConsults items={cons} onOpen={setOpen} patientId={patient.id} />}
            {doc && <DocumentsPage patientId={patient.id} clinic={noMoney} compact onCount={setDocsN} onAll={() => setTab("docs")} />}
          </div>
        </div>
      </>}
      {tab === "cons" && <Timeline items={cons} onOpen={setOpen} />}
      {tab === "docs" && <DocumentsPage patientId={patient.id} clinic={noMoney} />}
      {tab === "pay" && !noMoney && <Payments invoices={invoices} />}
      {docsAppt && <ApptDocsPanel appt={docsAppt} patientName={name} onClose={() => setDocsAppt(null)} />}
      <StaffBookingDialog open={booking} onOpenChange={setBooking} doctors={doctors} presetPatient={{ id: patient.id, name }} onBooked={() => { load(); onBooked?.(); }} />
    </div>
  );
};
