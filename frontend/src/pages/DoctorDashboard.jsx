import { useCallback, useEffect, useRef, useState } from "react";
import api, { formatApiErrorDetail } from "@/lib/api";
import { putSecure, getSecure } from "@/lib/offlineQueue";
import { useAuth } from "@/context/AuthContext";
import { useConfig } from "@/context/ConfigContext";
import { isUpcomingAppt } from "@/lib/format";
import { Tabs, TabsContent } from "@/components/ui/tabs";
import { Link, Navigate, useSearchParams } from "react-router-dom";
import { DoctorSideNav } from "@/components/doctor/DoctorSideNav";
import { TodayView } from "@/components/doctor/TodayView";
import { CabinetView } from "@/components/doctor/CabinetView";
import { CabinetLive } from "@/components/CabinetLive";
import { MorePage } from "@/components/MorePage";
import { InAppLegal, LEGAL_TABS } from "@/components/InAppLegal";
import { TeamPage } from "@/components/doctor/TeamPage";
import { CashRegister } from "@/components/CashRegister";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { StatsView } from "@/components/doctor/StatsView";
import { ConsultationScreen } from "@/components/consult/ConsultationScreen";
import { MessagesView } from "@/components/MessagesView";
import { WalkInDialog } from "@/components/WalkInDialog";
import { WaitingRoom } from "@/components/WaitingRoom";
import { CalendarDays, Stethoscope, Video, Plus, UserPlus, BarChart3, PenLine, Clock } from "lucide-react";
import { WeekAgenda } from "@/components/WeekAgenda";
import { StaffBookingDialog } from "@/components/StaffBookingDialog";
import { AgendaCard } from "@/components/AgendaCard";
import { PendingAccount } from "@/components/PendingAccount";
import { toast } from "sonner";
import { uniquePatients } from "@/components/PatientPicker";
import { subscribe as onSync } from "@/lib/syncManager";
import { PatientFile } from "@/components/PatientFile";
import { PatientList } from "@/components/PatientList";
import { NewPatientDialog } from "@/components/NewPatientDialog";
import { useConsultDrafts, ResumeConsultCard } from "@/components/consult/ResumeCard";
import DocumentsPage from "@/components/DocumentsPage";
import { AgendaView } from "@/components/doctor/AgendaView";
import { useDoctorClinic } from "@/lib/clinic";
import { ConsultScreen } from "@/components/clinic/ConsultScreen";
import { canStart, NoVisitNotice, useClinicVisit } from "@/components/clinic/ClinicFileGate";
import { DoctorRequests } from "@/components/clinic/DoctorRequests";
import { Threads } from "@/components/clinic/ServiceQueue";
import { useLoad } from "@/components/clinic/ClinicUi";
import apiClient from "@/lib/api";

const DoctorThreads = () => {
  const { data } = useLoad(() => apiClient.get("/clinic/threads").then((r) => r.data.items), []);
  if (!data) return null;
  return data.length ? <Threads onRead={() => {}} /> : <p className="text-[#34506B]" data-testid="doctor-threads-empty">Aucun échange avec les services pour l'instant</p>;
};

export default function DoctorDashboard() {
  const { user } = useAuth();
  const { config } = useConfig();
  const [profile, setProfile] = useState(null);
  const [appts, setAppts] = useState([]);
  const [params, setParams] = useSearchParams();
  const VIEW_TO_TAB = { patients: "dmp" };
  const tab = VIEW_TO_TAB[params.get("v")] || params.get("v") || "today";
  const setTab = (t) => setParams(t === "securite" ? { v: "cabinet", s: "securite" } : { v: t === "dmp" ? "patients" : t });
  const clinic = useDoctorClinic();
  const walkInClinic = () => toast.info("Patient sans rendez-vous : l'inscription se fait à l'accueil. Le secrétariat enregistre la visite et l'envoie à l'infirmier.", { duration: 6000 });
  const [, setTick] = useState(0);
  useEffect(() => { const t = setInterval(() => setTick((n) => n + 1), 60000); return () => clearInterval(t); }, []);
  const today = new Date().toISOString().slice(0, 10);
  const yesterday = new Date(Date.now() - 864e5).toISOString().slice(0, 10);

  const [patient, setPatient] = useState({ id: "", name: "" });
  const [lastRx, setLastRx] = useState(null);
  const [booking, setBooking] = useState(false);
  const [presetSlot, setPresetSlot] = useState(null);
  const newAppt = (s = null) => { setPresetSlot(s ? { ...s, doctor_id: profile?.id } : null); setBooking(true); };
  const [walkIn, setWalkIn] = useState(false);

  const loadAppts = useCallback(() => api.get("/appointments/doctor")
    .then(({ data }) => { setAppts(data.items); putSecure("appts:doctor", data.items); })
    .catch(async () => { const c = await getSecure("appts:doctor"); if (c) setAppts(c); }), []);

  const [profileErr, setProfileErr] = useState(false);
  const loadProfile = useCallback(() => {
    setProfileErr(false);
    api.get("/doctors/me").then(({ data }) => setProfile(data)).catch(() => { setProfileErr(true); setTimeout(() => api.get("/doctors/me").then(({ data }) => { setProfile(data); setProfileErr(false); }).catch(() => {}), 2500); });
  }, []);
  useEffect(() => {
    loadAppts();
    loadProfile();
  }, [loadAppts, loadProfile]);

  useEffect(() => onSync((_s, ev) => {
    if (ev?.type !== "synced") return;
    const rx = ev.items.filter((i) => i.kind === "rx");
    if (rx.length) setLastRx(rx[rx.length - 1].prescription);
  }), []);

  const toggleTelemed = async (val) => {
    try {
      await api.patch(`/doctors/${profile.id}/telemed`, { telemed_active_by_user: val });
      setProfile({ ...profile, telemed_active_by_user: val });
      toast.success(val ? "Téléconsultation activée" : "Téléconsultation désactivée");
    } catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
  };

  const remind = async (id) => {
    try {
      const { data } = await api.post(`/appointments/${id}/remind`);
      if (data.status === "sent") toast.success("Rappel envoyé par e-mail au patient");
      else toast.error("Échec de l'envoi de l'e-mail de rappel");
    } catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
  };

  const patients = uniquePatients(appts);
  const [initStep, setInitStep] = useState("1");
  const [pendingRx, setPendingRx] = useState(null);
  const [editC, setEditC] = useState(null);
  const [consulting, setConsulting] = useState(false);
  const [origin, setOrigin] = useState(null);
  const [sigReturn, setSigReturn] = useState(false);
  const [viewAppt, setViewAppt] = useState(null);
  const [newPat, setNewPat] = useState(false);
  const [drafts, reloadDrafts] = useConsultDrafts(tab === "dmp" && !consulting);
  useEffect(() => onSync((_s, ev) => { if (ev?.type === "synced" && ev.items.some((i) => i.kind === "consult")) reloadDrafts(); }), [reloadDrafts]);
  const selectPatient = (p) => { setEditC(null); setPendingRx(null); setConsulting(false); setInitStep("1"); setPatient(p ? { id: p.id, name: p.name, phone: p.phone } : { id: "", name: "" }); };
  const openDossier = (a, step = "1", rxRef = null, editConsult = null) => {
    if (a.status === "COMPLETED" && a.id && !editConsult) { selectPatient({ id: a.patient_id, name: a.patient_name }); setConsulting(false); setViewAppt(a.id); setTab("dmp"); window.scrollTo({ top: 0, behavior: "smooth" }); return; }
    if (clinic) { setOrigin(tab); selectPatient({ id: a.patient_id, name: a.patient_name }); setTab("dmp"); window.scrollTo({ top: 0, behavior: "smooth" }); return; }
    setOrigin(tab); selectPatient({ id: a.patient_id, name: a.patient_name }); setConsulting(true); setInitStep(step); setPendingRx(rxRef); setEditC(editConsult); setTab("dmp"); window.scrollTo({ top: 0, behavior: "smooth" }); };
  const myDraft = clinic ? null : drafts.find((d) => d.patient_id === patient.id);
  const cVisit = useClinicVisit(patient.id, !!clinic);
  const startClinic = () => (cVisit.status === "en_consultation" ? Promise.resolve() : api.post(`/clinic/visits/${cVisit.id}/start`))
    .then(() => setParams({ v: "clinic-consult", visit: cVisit.id, ...(cVisit.status === "retour_medecin" ? { step: "results" } : {}) })).catch((e) => toast.error(formatApiErrorDetail(e.response?.data?.detail)));
  const pid = params.get("pid");
  useEffect(() => {
    if (!pid) return;
    selectPatient({ id: pid, name: params.get("pn") || "" });
    setParams({ v: "patients" }, { replace: true });
  }, [pid]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    const nw = () => { setPresetSlot(null); setBooking(true); };
    window.addEventListener("docsoins:new-appt", nw);
    return () => window.removeEventListener("docsoins:new-appt", nw);
  }, []);
  const visibleAppts = appts.filter((a) => a.status !== "RESCHEDULED");
  const upcomingAppts = visibleAppts.filter(isUpcomingAppt);
  const pastAppts = visibleAppts.filter((a) => !isUpcomingAppt(a)).reverse();

  if (profile && ["PENDING", "REJECTED"].includes(profile.status)) return <PendingAccount profile={profile} />;

  return (
    <div>
      <DoctorSideNav clinic={clinic} active={tab === "dmp" ? "patients" : tab === "clinic-consult" ? "today" : tab === "cabinet" && params.get("s") === "securite" ? "securite" : ["forfait", "equipe"].includes(tab) ? "cabinet" : tab} onGo={setTab} todayCount={clinic ? new Set(appts.filter((a) => a.date === today && ["CONFIRMED", "PENDING", "ARRIVED"].includes(a.status)).map((a) => a.patient_id)).size : appts.filter((a) => a.date === today && ["CONFIRMED", "PENDING", "ARRIVED"].includes(a.status)).length} />
      <div className="flex-1 min-w-0">
      {profile && <StaffBookingDialog open={booking} onOpenChange={setBooking} doctors={[profile]} onBooked={loadAppts} presetSlot={presetSlot} recent={patients} />}
      <WalkInDialog open={walkIn} onOpenChange={setWalkIn} canEmergency
        onDone={(d) => { loadAppts(); if (d.patient) openDossier({ patient_id: d.patient.id, patient_name: d.patient.name }); }} />
      <Tabs value={tab} onValueChange={setTab}>
        <TabsContent value="today" className="mt-0">
          <TodayView clinic={clinic} user={user} profile={profile} appts={appts} onOpen={openDossier} onNewAppt={() => newAppt()} onWalkIn={clinic ? walkInClinic : () => setWalkIn(true)} onChanged={loadAppts} />
        </TabsContent>

        <TabsContent value="clinic-consult" className="mt-0">
          {params.get("visit") && <ConsultScreen key={params.get("visit")} visitId={params.get("visit")} initialStep={params.get("step")} left="md:left-60"
            onExit={() => setTab("today")} onNext={(id) => setParams({ v: "clinic-consult", visit: id })} />}
        </TabsContent>
        <TabsContent value="clinic-suivi" className="mt-0"><DoctorRequests onOpen={(id) => setParams({ v: "clinic-consult", visit: id })} /></TabsContent>
        <TabsContent value="clinic-echanges" className="mt-0"><h1 className="font-heading text-2xl font-bold text-[#0B3A5C] mb-4">Échanges avec les services</h1><DoctorThreads /></TabsContent>

        <TabsContent value="caisse" className="mt-0">
          {clinic && <Navigate to="/medecin?v=today" replace />}
          {!profile && <h1 className="font-heading text-2xl font-bold text-[#0B3A5C] mb-4">Caisse</h1>}
          {profile && !clinic && <DoctorCash profile={profile} appts={appts.filter((a) => a.date === today || a.date === yesterday)} onConsult={(a) => openDossier(a, "8")} onChanged={loadAppts} sub={params.get("c") || "caisse"} setSub={(c) => setParams({ v: "caisse", ...(c === "caisse" ? {} : { c }) })} />}
        </TabsContent>

        <TabsContent value="messages" className="mt-0"><MessagesView appts={appts} onOpenPatient={(c) => { if (!c.patient_id) return; selectPatient({ id: c.patient_id, name: c.name }); setConsulting(false); setTab("dmp"); }} /></TabsContent>
        <TabsContent value="forfait" className="mt-0"><Navigate to="/medecin?v=cabinet&s=forfait" replace /></TabsContent>
        <TabsContent value="equipe" className="mt-0"><TeamPage onBack={() => setTab("cabinet")} /></TabsContent>
        <TabsContent value="cabinet" className="mt-0">
          {!profile && profileErr && <div className="bg-white rounded-2xl border border-[#E3E9F0] p-5 text-sm text-[#0B3A5C]" data-testid="cabinet-load-error">Impossible de charger votre profil pour le moment. <button type="button" onClick={loadProfile} className="font-semibold text-[#1F5FD1] underline" data-testid="cabinet-retry">Réessayer</button></div>}
          {profile && <CabinetView clinic={!!clinic} profile={profile} setProfile={setProfile} videoEnabled={!!config.video_teleconsultation_enabled} onTelemed={toggleTelemed}
            onSignatureSaved={() => { if (sigReturn && patient.id) { setSigReturn(false); setConsulting(true); setTab("dmp"); toast.success("Signature enregistrée : retour à la consultation"); } }} />}
        </TabsContent>

        <TabsContent value="agenda" className="mt-0">
          <AgendaView profile={profile} appts={appts} drafts={new Set(drafts.map((d) => d.patient_id))} onOpen={openDossier} onWalkIn={clinic ? walkInClinic : () => setWalkIn(true)} onNewAppt={newAppt} clinic={!!clinic}
            onChanged={loadAppts} onFile={(a) => (a.status === "COMPLETED" ? openDossier(a) : selectPatient({ id: a.patient_id, name: a.patient_name }) || setTab("dmp"))} />
        </TabsContent>

        <TabsContent value="dmp" className="mt-0">
          {patient.id && (!consulting || clinic) ? <>
            <PatientFile patient={patient} openAppt={viewAppt} onOpened={() => setViewAppt(null)} doctors={profile ? [profile] : []} onBack={() => selectPatient(null)} onEditConsult={clinic ? undefined : (c) => { setEditC(c); setInitStep("2"); setConsulting(true); }}
              onConsult={clinic ? (canStart(cVisit) ? startClinic : undefined) : () => { setOrigin("file"); setInitStep(myDraft?.step || "1"); setConsulting(true); }} consultLabel={clinic ? "Démarrer la consultation" : undefined} noMoney={!!clinic} onBooked={loadAppts}>
              {clinic && <NoVisitNotice v={cVisit} />}
              {myDraft && <ResumeConsultCard d={myDraft} userId={user.id} onResume={(d) => { setInitStep(d.step); setConsulting(true); }} onDropped={reloadDrafts} />}
            </PatientFile>
          </> : <>
          {!clinic && !patient.id && drafts.length > 0 && <div className="space-y-3 mb-4" data-testid="patients-drafts">{drafts.map((d) => <ResumeConsultCard key={d.patient_id} d={d} userId={user.id} onResume={(x) => openDossier({ patient_id: x.patient_id, patient_name: x.patient_name }, x.step)} onDropped={reloadDrafts} />)}</div>}
          {!patient.id ? <div data-testid="doctor-patients">
            <div className="flex items-center justify-between gap-2 mb-3"><h1 className="font-heading text-2xl font-bold text-[#0B3A5C]">Patients</h1>
              <button type="button" onClick={() => setNewPat(true)} className="min-h-[44px] px-4 rounded-xl bg-[#1F5FD1] text-white text-sm font-semibold inline-flex items-center gap-1 whitespace-nowrap" data-testid="patients-new-btn"><Plus className="w-4 h-4" /><span className="sm:hidden">Nouveau</span><span className="hidden sm:inline">Nouveau patient</span></button></div>
            <PatientList onOpen={selectPatient} onNew={() => setNewPat(true)} />
            <NewPatientDialog open={newPat} onOpenChange={setNewPat} onCreated={(p) => { setNewPat(false); selectPatient(p); }} />
          </div> :          <ConsultationScreen patients={patients} appts={appts} patientId={patient.id} patientName={patient.name} onSelectPatient={selectPatient}
            lastRx={lastRx} doctorId={profile?.id} doctorFee={profile?.consultation_fee_gnf} doctor={profile} initialStep={initStep} onFinished={() => { loadAppts(); reloadDrafts(); }} onStartNext={(a) => openDossier(a)} onHome={() => { setConsulting(false); selectPatient(null); setTab("today"); }}
            onViewConsult={(e) => { setConsulting(false); setViewAppt(e.id || e.appointmentId); }} pendingRx={pendingRx} editConsult={editC} onEditDone={() => setEditC(null)} onEditConsult={(c) => { setEditC(c); setInitStep("2"); }}
            onBack={() => { reloadDrafts(); setConsulting(false); setEditC(null); if (origin && !["file", "dmp"].includes(origin)) { selectPatient(null); setTab(origin); } }}
            onNeedSignature={() => { setSigReturn(true); setParams({ v: "cabinet", s: "signature" }); }} />}</>}
        </TabsContent>

        <TabsContent value="docs" className="mt-0"><DocumentsPage clinic={!!clinic} onConsult={(d) => openDossier({ id: d.appointment_id, patient_id: d.patient_id, patient_name: d.patient_name, status: "COMPLETED" })} /></TabsContent>
        <TabsContent value="plus" className="mt-0"><MorePage specialty={profile?.specialty} photo={profile?.photo_url} /></TabsContent>
        {LEGAL_TABS.map((k) => <TabsContent key={k} value={k} className="mt-0"><InAppLegal page={k} base="/medecin?v=" /></TabsContent>)}
        <TabsContent value="stats" className="mt-0"><StatsView profile={profile} clinic={!!clinic} /></TabsContent>
      </Tabs>
      </div>
    </div>
  );
}

function DoctorCash({ profile, appts, onChanged, sub, setSub, onConsult }) {
  const [invoices, setInvoices] = useState([]);
  const [methods, setMethods] = useState(["CASH"]);
  const [drafts] = useConsultDrafts(true);
  const today = new Date().toISOString().slice(0, 10);
  const yest = new Date(Date.now() - 864e5).toISOString().slice(0, 10);
  const load = useCallback(() => Promise.all([today, yest].map((date) => api.get("/billing/invoices", { params: { doctor_id: profile.id, date } }).then(({ data }) => data.items).catch(() => [])))
    .then(([a, b]) => setInvoices([...a, ...b])), [profile.id, today, yest]);
  useEffect(() => { load(); api.get(`/billing/methods/${profile.id}`).then(({ data }) => setMethods(data.active)).catch(() => {}); }, [load, profile.id]);
  const sent = useRef(0);
  useEffect(() => onSync((st) => { if (st.sent.length !== sent.current) { sent.current = st.sent.length; load(); onChanged(); } }), [load, onChanged]);
  return <CashRegister title="Caisse" doctorId={profile.id} doctorName={profile.name} appts={appts} invoices={invoices} methods={methods} inConsult={drafts.map((d) => d.patient_id)} onConsult={onConsult} onChanged={() => { load(); onChanged(); }} sub={sub} setSub={setSub} />;
}

