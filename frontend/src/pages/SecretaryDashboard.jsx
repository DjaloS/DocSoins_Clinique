import { useEffect, useState, useCallback, useRef } from "react";
import { subscribe as onSync } from "@/lib/syncManager";
import { useSearchParams } from "react-router-dom";
import api from "@/lib/api";
import { titleName } from "@/lib/format";
import { SecretarySideNav } from "@/components/SecretarySideNav";
import { ScheduleEditor } from "@/components/ScheduleEditor";
import { SecAgenda } from "@/components/staff/SecAgenda";
import { SecPatients, AdminSheet } from "@/components/staff/SecPatients";
import { SecReceipts } from "@/components/staff/SecReceipts";
import { SecSecurity } from "@/components/staff/SecSecurity";
import { NewApptPanel } from "@/components/staff/NewApptPanel";
import { EncaisserPanel, toCashRow } from "@/components/CashDesk";
import { SecretaryToday } from "@/components/SecretaryToday";
import { CashRegister } from "@/components/CashRegister";
import { MessagesView } from "@/components/MessagesView";
import { WalkInPanel } from "@/components/staff/WalkInPanel";
import { SecCash } from "@/components/staff/SecCash";
import { Tabs, TabsContent } from "@/components/ui/tabs";
import { MorePage } from "@/components/MorePage";
import { OnlineAccounts } from "@/components/OnlineAccounts";
import { InAppLegal, LEGAL_TABS } from "@/components/InAppLegal";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

const CASH_TABS = ["caisse", "journal", "history"];

export default function SecretaryDashboard() {
  const [params, setParams] = useSearchParams();
  useEffect(() => { document.body.classList.add("sec-space"); return () => document.body.classList.remove("sec-space"); }, []);
  const [doctors, setDoctors] = useState([]);
  const [clinic, setClinic] = useState(null);
  const [booking, setBooking] = useState(null);
  const [adminPid, setAdminPid] = useState(null);
  const [pay, setPay] = useState(null);
  const [bump, setBump] = useState(0);
  const openBook = (preset = null, patient = null) => setBooking({ preset, patient });
  const [walkIn, setWalkIn] = useState(null);
  const [doctorId, setDoctorId] = useState("");
  const [appointments, setAppointments] = useState([]);
  const [invoices, setInvoices] = useState([]);
  const [activeMethods, setActiveMethods] = useState(["CASH"]);
  useEffect(() => { if (doctorId) api.get(`/billing/methods/${doctorId}`).then(({ data }) => setActiveMethods(data.active)).catch(() => {}); }, [doctorId]);
  const today = new Date().toISOString().slice(0, 10);

  useEffect(() => {
    api.get("/clinics/mine").then(({ data }) => {
      setDoctors(data.doctors);
      setClinic(data.clinic);
      if (data.doctors[0]) setDoctorId(data.doctors[0].id);
    });
  }, []);

  const refresh = useCallback((dId) => {
    const id = dId || doctorId;
    if (!id) return;
    api.get("/appointments/doctor", { params: { doctor_id: id, date: today } }).then(({ data }) => setAppointments(data.items)).catch(() => {});
    api.get("/billing/invoices", { params: { doctor_id: id, date: today } }).then(({ data }) => setInvoices(data.items)).catch(() => {});
  }, [doctorId, today]);

  useEffect(() => {
    if (doctorId) refresh(doctorId);
    const t = setInterval(() => { if (doctorId && document.visibilityState === "visible") refresh(doctorId); }, 15000);
    return () => clearInterval(t);
  }, [doctorId, refresh]);
  // Paiement envoyé après un passage hors ligne : la caisse se met à jour toute seule.
  const sentCount = useRef(0);
  useEffect(() => onSync((st) => { if (st.sent.length !== sentCount.current) { sentCount.current = st.sent.length; refresh(); } }), [refresh]);

  const pid = params.get("pid");
  useEffect(() => {
    if (!pid) return;
    setAdminPid(pid);
    setParams({ tab: "patients" }, { replace: true });
  }, [pid]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    const nw = () => openBook();
    window.addEventListener("docsoins:new-appt", nw);
    return () => window.removeEventListener("docsoins:new-appt", nw);
  }, []);
  const doctor = doctors.find((d) => d.id === doctorId);
  const tab = params.get("tab") || "today";
  const go = (t) => setParams(t === "today" ? {} : { tab: t });
  const navActive = CASH_TABS.includes(tab) ? "caisse" : tab === "schedule" ? "week" : tab;
  const changed = () => { refresh(); setBump((n) => n + 1); };
  const TITLES = { today: "Secrétariat", week: "Agenda", schedule: "Horaires", patients: "Patients", caisse: "Caisse", journal: "Caisse", history: "Caisse", messages: "Messages", comptes: "Comptes en ligne" };

  return (
    <div>
      <SecretarySideNav active={navActive} onGo={go} doctors={doctors} doctorId={doctorId} setDoctorId={setDoctorId} />
      {!["today", "plus", "docs", "week", "patients", "securite", ...LEGAL_TABS].includes(tab) && <div className="flex items-center justify-between flex-wrap gap-3">
        <div className={CASH_TABS.includes(tab) ? "hidden" : ""}>
          <h1 className="font-heading text-2xl sm:text-3xl font-bold text-[#0B3A5C]" data-testid="secretary-title">{TITLES[tab] || "Secrétariat"}</h1>
          <p className="text-[#5B6B7A] mt-1" data-testid="cashier-clinic-name">{clinic ? clinic.name : "Cabinet"}{doctor ? `, ${titleName(doctor.name)}` : ""}</p>
          {doctors.length === 0 && <p className="text-sm text-[#C92A2A] mt-1" data-testid="no-clinic-warning">Aucun médecin rattaché à votre cabinet. Contactez l&apos;administrateur.</p>}
        </div>
        {doctors.length > 1 && <div className="md:hidden w-full"><Select value={doctorId} onValueChange={setDoctorId}>
          <SelectTrigger className="w-full h-12" data-testid="cashier-doctor-select-mobile"><SelectValue placeholder="Médecin" /></SelectTrigger>
          <SelectContent>{doctors.map((d) => <SelectItem key={d.id} value={d.id}>{titleName(d.name)}</SelectItem>)}</SelectContent>
        </Select></div>}
      </div>}

      {booking && <NewApptPanel key={JSON.stringify(booking.preset)} doctors={doctors} doctorId={doctorId} preset={booking.preset} presetPatient={booking.patient} onClose={() => setBooking(null)} onBooked={changed} />}
      {adminPid && !booking && !pay && <AdminSheet pid={adminPid} doctor={doctor} refreshKey={bump} onClose={() => setAdminPid(null)} onBook={(p) => openBook(null, p)} onPay={(row) => setPay(row)} />}
      {pay && doctorId && <EncaisserPanel row={pay} doctorId={doctorId} methods={activeMethods} onClose={() => setPay(null)} onPaid={() => { setPay(null); changed(); }} />}
      {walkIn && doctorId && <WalkInPanel doctorId={doctorId} onClose={() => setWalkIn(null)} onDone={() => changed()} />}

      {tab === "caisse" ? <SecCash doctor={doctor} clinicName={clinic?.name} demo={doctors.some((d) => d.is_demo)} methods={activeMethods} tick={appointments} onChanged={changed} />
      : CASH_TABS.includes(tab) ? (
        <div className="mt-2">{doctorId && <CashRegister title="Caisse" subtitle={`${clinic ? clinic.name : "Cabinet"}${doctor ? `, ${titleName(doctor.name)}` : ""}`} doctorId={doctorId} doctorName={doctor?.name} appts={appointments} invoices={invoices} methods={activeMethods} onChanged={() => refresh()} sub={tab} setSub={go} />}</div>
      ) : (
        <Tabs value={tab} onValueChange={go} className="mt-6">
          <TabsContent value="patients" className="mt-0"><SecPatients doctor={doctor} demo={doctors.some((d) => d.is_demo)} refreshKey={bump} onOpen={setAdminPid} onBookNew={(p) => openBook(null, p)} /></TabsContent>
          <TabsContent value="securite" className="mt-0"><SecSecurity /></TabsContent>
          <TabsContent value="plus"><MorePage /></TabsContent>
          <TabsContent value="docs" className="mt-0"><SecReceipts key={bump} /></TabsContent>
          <TabsContent value="comptes"><OnlineAccounts /></TabsContent>
          {LEGAL_TABS.map((k) => <TabsContent key={k} value={k}><InAppLegal page={k} base="/caisse?tab=" /></TabsContent>)}
          <TabsContent value="messages"><MessagesView appts={appointments} onOpenPatient={() => setParams({})} /></TabsContent>
          <TabsContent value="week" className="mt-0">{doctor && <SecAgenda doctor={doctor} doctors={doctors} setDoctorId={setDoctorId} clinicName={clinic?.name} demo={doctors.some((d) => d.is_demo)} todayAppts={appointments}
            preset={booking?.preset} onBook={(p) => openBook(p)} onPay={(a, invs) => setPay(toCashRow(a, invs))} onChanged={changed} />}
            <button type="button" onClick={() => go("schedule")} className="mt-4 min-h-[44px] px-4 rounded-xl border border-[#E2E8F0] text-sm font-semibold text-[#0B3A5C]" data-testid="secretary-open-schedule">Modifier les horaires</button></TabsContent>
          <TabsContent value="schedule">{doctorId && <ScheduleEditor key={doctorId} doctorId={doctorId} />}</TabsContent>
          <TabsContent value="today">
            <SecretaryToday appts={appointments} invoices={invoices} doctor={doctor} methods={activeMethods} demo={doctors.some((d) => d.is_demo)} multi={doctors.length > 1} clinicName={clinic?.name} onAgenda={() => go("week")} onWalkIn={() => setWalkIn({})} onBook={() => openBook()} onChanged={changed} />
          </TabsContent>
        </Tabs>
      )}
    </div>
  );
}
