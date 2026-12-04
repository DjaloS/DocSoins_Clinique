import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Plus, CalendarDays, Users, Wallet, PenLine, Clock, UserRound, Pause } from "lucide-react";
import api from "@/lib/api";
import { formatGNF, titleName, dateDMY, formatDateFr, hFmt, fmtDur } from "@/lib/format";
import { subscribe as onSync } from "@/lib/syncManager";
import { VisibilityNotice } from "@/components/doctor/VisibilityNotice";
import { MfaNudge } from "@/components/doctor/MfaNudge";
import { CabinetLive } from "@/components/CabinetLive";
import { useConsultDrafts, ResumeConsultCard } from "@/components/consult/ResumeCard";
import { RescheduleDialog } from "@/components/RescheduleDialog";
import { toast } from "sonner";
import { useNavInfo, useUnread } from "@/components/doctor/DoctorSideNav";
import { clinicDate } from "@/lib/clinic";
import { ClipboardList, FlaskConical, Stethoscope } from "lucide-react";
import { useClinicToday, clinicSummary, DayAppts, waitingOf } from "@/components/doctor/ClinicDay";

const card = "bg-white border border-[#E3E9F0] rounded-2xl shadow-[0_1px_2px_rgba(11,58,92,.04),0_6px_18px_rgba(11,58,92,.04)]";
const btnPri = "inline-flex items-center justify-center gap-2 min-h-[38px] px-3.5 rounded-xl bg-[#1F5FD1] text-white text-[13px] font-semibold shadow-[0_6px_14px_rgba(31,95,209,.25)] hover:bg-[#1A52B8] transition-colors whitespace-nowrap";
const btnGhost = "inline-flex items-center justify-center gap-2 min-h-[38px] px-3.5 rounded-xl border-[1.5px] border-[#C4D2E4] bg-white text-[#0B3A5C] text-[13px] font-semibold hover:border-[#1F5FD1] transition-colors whitespace-nowrap";
const initials = (n) => titleName(n).replace(/^Dr\s+/, "").split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join("");
const hm = (t) => hFmt((t || "").slice(0, 5));
const mins = (a) => { const [h1, m1] = a.start_time.split(":").map(Number); const [h2, m2] = (a.end_time || a.start_time).split(":").map(Number); return (h2 * 60 + m2) - (h1 * 60 + m1) || 30; };
const pad = (n) => String(n).padStart(2, "0");
export const localDay = (d = new Date()) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const lateMin = (a, now) => { const [h, m] = a.start_time.split(":").map(Number); return now.getHours() * 60 + now.getMinutes() - (h * 60 + m); };
const dayWord = (iso, today) => {
  const d = new Date(`${iso}T12:00:00`);
  const diff = Math.round((d - new Date(`${today}T12:00:00`)) / 86400000);
  const long = d.toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" });
  return diff === 1 ? `Demain, ${long}` : long.charAt(0).toUpperCase() + long.slice(1);
};
const minutesSince = (iso) => Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
const arrivedAt = (a) => a.arrived_at || (a.type === "WALK_IN" && a.created_at) || `${a.date}T${a.start_time}:00`;
const avgWait = (w) => { if (!w.length) return "aucune"; const m = Math.round(w.map((a) => minutesSince(arrivedAt(a))).reduce((s, x) => s + x, 0) / w.length); return m < 1 ? "moins d'1 min" : fmtDur(m); };
const pl = (n, w) => `${n} ${w}${n > 1 ? "s" : ""}`;
const planLabel = (p) => ({ ESSAI: "Essai", INDEPENDANT: "Indépendant", CABINET: "Cabinet", CLINIQUE: "Clinique" }[(p || "").toUpperCase()] || titleName(p));
export { planLabel };

const useTodayData = (doctorId, clinic) => {
  const [cash, setCash] = useState({ total: 0, count: 0 });
  const [sub, setSub] = useState(null);
  const [rxItems, setRxItems] = useState([]);
  const [hasSignature, setHasSignature] = useState(true);
  useEffect(() => {
    if (!doctorId) return;
    if (!clinic) api.get("/billing/journal", { params: { doctor_id: doctorId } }).then(({ data }) => setCash({ total: data.total_gnf || 0, count: data.count || 0 })).catch(() => {});
    api.get("/v1/subscriptions/me").then(({ data }) => setSub(data.subscription)).catch(() => {});
    api.get("/doctors/me/signature").then(({ data }) => setHasSignature(!!data?.data_url)).catch(() => {});
  }, [doctorId, clinic]);
  useEffect(() => onSync((st) => setRxItems(st.items.filter((i) => i.kind === "rx"))), []);
  return { cash, sub, rxPending: rxItems.length, hasSignature };
};

const PlanReminder = ({ sub }) => {
  if (!sub?.expires_at) return null;
  const left = (new Date(sub.expires_at).getTime() - Date.now()) / 86400000;
  if (left > 7) return null;
  const dm = dateDMY(sub.expires_at).slice(0, 5);
  const trial = sub.plan_name === "ESSAI";
  const text = left <= 0 ? (trial ? `Essai terminé le ${dm}.` : `Forfait expiré le ${dm}.`) : `${trial ? "Votre essai gratuit" : `Votre forfait ${planLabel(sub.plan_name)}`} se termine ${left <= 1 ? "demain" : `dans ${Math.ceil(left)} jours`}, le ${dm}.`;
  return (
    <div className={`flex flex-wrap items-center justify-between gap-3 rounded-[14px] border px-4 py-2.5 ${left <= 0 ? "border-[#F2A516] bg-[#FFF4DC]" : "border-[#F2A516] bg-[#FFF8E8]"}`} data-testid="plan-reminder">
      <p className="text-sm text-[#5C4510] font-semibold" data-testid="plan-reminder-text">{text}</p>
      <Link to="/medecin?v=cabinet&s=forfait" className="inline-flex items-center min-h-[40px] px-4 rounded-xl bg-[#1F5FD1] text-white text-sm font-semibold whitespace-nowrap" data-testid="plan-reminder-link">Choisir ma formule</Link>
    </div>
  );
};

const Kpi = ({ label, short, value, sub, Icon, sun, testId, onClick, center }) => center ? (
  <div className={`${card} px-3 py-4 min-w-0 text-center`} data-testid={testId}>
    <p className="text-[13px] text-[#5B6E85]"><span className="md:hidden">{short || label}</span><span className="hidden md:inline">{label}</span></p>
    <p className="text-[28px] font-semibold leading-tight">{value}</p>
    <p className="text-[12.5px] text-[#5B6E85]">{sub}</p>
  </div>
) : (
  <div className={`${card} px-[18px] py-4 min-w-0 ${onClick ? "cursor-pointer !border-[#1F5FD1] hover:shadow-[0_6px_18px_rgba(31,95,209,.15)] transition-shadow" : ""}`} data-testid={testId} onClick={onClick || undefined} role={onClick ? "button" : undefined} tabIndex={onClick ? 0 : undefined} onKeyDown={onClick ? (e) => { if (e.key === "Enter") onClick(); } : undefined}>
    <div className="flex items-center justify-between gap-2"><p className="text-[13px] text-[#5B6E85]"><span className="md:hidden">{short || label}</span><span className="hidden md:inline">{label}</span></p>
      <span className={`w-7 h-7 md:w-9 md:h-9 rounded-[9px] md:rounded-[11px] flex items-center justify-center shrink-0 ${sun ? "bg-[#FFF4DC] text-[#B7791F]" : "bg-[#E8EEF9] text-[#1F5FD1]"}`}><Icon className="w-4 h-4 md:w-[18px] md:h-[18px]" /></span></div>
    <p className={`${String(value).length > 9 ? "text-lg md:text-xl" : "text-[28px]"} font-semibold leading-tight break-words`}>{value}</p>
    <p className="text-[12.5px] text-[#5B6E85]">{sub}</p>
  </div>
);

const STATE = {
  consult: ["En consultation", "bg-[#0B3A5C] text-white"], ARRIVED: ["En salle d'attente", "bg-[#FFF4DC] text-[#6E5110]"],
  CONFIRMED: ["Confirmé", "bg-[#E8EEF9] text-[#1A52B8]"], PENDING: ["Confirmé", "bg-[#E8EEF9] text-[#1A52B8]"],
  COMPLETED: ["Terminé", "bg-[#EEF2F6] text-[#4E6178]"], CANCELLED: ["Annulé", "bg-[#EEF2F6] text-[#4E6178]"], NO_SHOW: ["Absent", "bg-[#EEF2F6] text-[#4E6178]"],
};

const DayRow = ({ a, draft, onOpen, onFile, late, onAbsent, onMove }) => {
  const st = draft && a.status !== "COMPLETED" ? "consult" : a.status;
  const reason = a.reason && a.reason !== "Sans rendez-vous" ? a.reason : a.type === "WALK_IN" ? "Sans rendez-vous" : "";
  const [label, cls] = late ? [`En retard, ${fmtDur(late)}`, "bg-[#FFF4DC] text-[#6E5110] shadow-[inset_0_0_0_1px_#F2C86A]"] : STATE[st] || STATE.CONFIRMED;
  const act = st === "consult" ? ["Reprendre", btnPri, () => onOpen(a, draft.step)] : st === "ARRIVED" || late ? [late ? "Démarrer la consultation" : "Démarrer", btnPri, () => onOpen(a)]
    : st === "COMPLETED" ? ["Voir", btnGhost, () => onFile(a)] : ["Fiche", btnGhost, () => onFile(a)];
  return (
    <div className={`flex flex-wrap ${late ? "" : "md:flex-nowrap"} items-center gap-x-3 gap-y-2 px-3.5 md:px-5 py-[11px] border-b border-[#EEF2F6] ${st === "consult" ? "bg-[#F4F8FF]" : ""}`} data-testid={`today-appt-${a.id}`}>
      <div className="w-[70px] shrink-0"><b className="text-sm">{hm(a.start_time)}</b><p className="text-xs text-[#5B6E85]">{fmtDur(mins(a))}</p></div>
      <div className="flex-[1_1_calc(100%-82px)] md:flex-1 flex items-center gap-2.5 min-w-0">
        <span className="w-[34px] h-[34px] rounded-full bg-[#E8EEF9] text-[#1A52B8] text-xs font-semibold flex items-center justify-center shrink-0">{initials(a.patient_name)}</span>
        <div className="min-w-0"><button type="button" onClick={() => onFile(a)} className="text-sm font-semibold text-left hover:text-[#1F5FD1]" data-testid={`today-open-${a.id}`}>{titleName(a.patient_name)}</button>
          {reason && <p className="text-[12.5px] text-[#5B6E85] truncate">{reason}</p>}</div>
      </div>
      <span className="md:w-[150px]"><span className={`inline-flex rounded-full px-2.5 py-1 text-[12.5px] font-semibold whitespace-nowrap ${cls}`} data-testid={late ? `today-late-${a.id}` : undefined}>{label}</span></span>
      <span className={`ml-auto ${late ? "basis-full" : "md:w-[120px]"} flex flex-wrap justify-end gap-2`}>
        {late > 0 && <><button type="button" onClick={() => onAbsent(a)} className={btnGhost} data-testid={`today-absent-${a.id}`}>Patient absent</button>
          <button type="button" onClick={() => onMove(a)} className={btnGhost} data-testid={`today-move-${a.id}`}>Déplacer</button></>}
        <button type="button" onClick={act[2]} className={act[1]} data-testid={`today-action-${a.id}`}>{act[0]}</button></span>
    </div>
  );
};

const TodoRow = ({ n, title, sub, onClick, sun, testId }) => (
  <button type="button" onClick={onClick} className="w-full flex items-center gap-3 text-left py-2.5 border-t border-[#EEF2F6] first:border-t-0" data-testid={testId}>
    <span className={`w-9 h-9 rounded-[10px] flex items-center justify-center font-bold shrink-0 ${sun ? "bg-[#FFF4DC] text-[#6E5110]" : "bg-[#E8EEF9] text-[#1F5FD1]"}`}>{n}</span>
    <span className="flex-1 min-w-0"><b className="block text-sm font-semibold">{title}</b>{sub && <span className="block text-[12.5px] text-[#5B6E85]">{sub}</span>}</span><span className="text-[#5B6E85]">›</span>
  </button>
);

// Tuiles du médecin en mode clinique : aucun montant.
const ClinicKpis = ({ data }) => {
  const d = data || {};
  const v = (n) => (data ? n : "…");
  return <div className="grid grid-cols-2 lg:grid-cols-5 gap-3.5" data-testid="clinic-kpis">
    <Kpi center label="En salle d'attente" short="Salle d'attente" value={v(waitingOf(data))} sub="Prêts ou retour des services" Icon={Users} sun testId="kpi-waiting" />
    <Kpi center label="Patients vus" value={v(d.seen)} sub="aujourd'hui" Icon={UserRound} testId="kpi-seen" />
    <Kpi center label="Résultats à lire" short="Résultats" value={v(d.results)} sub="retours des services" Icon={FlaskConical} testId="kpi-results" />
    <Kpi center label="Demandes en cours" short="Demandes" value={v(d.in_progress)} sub="aux services" Icon={ClipboardList} testId="kpi-requests" />
    <Kpi center label="Mes actes du jour" short="Mes actes" value={v(d.acts)} sub="sans montant" Icon={Stethoscope} testId="kpi-acts" />
  </div>;
};

// Écran d'accueil « Aujourd'hui » de l'espace médecin.
export const TodayView = ({ user, profile, appts, onOpen, onNewAppt, onWalkIn, onChanged, clinic }) => {
  const navigate = useNavigate();
  const { cash, sub, rxPending, hasSignature } = useTodayData(profile?.id, !!clinic);
  const info = useNavInfo();
  const unread = useUnread();
  const [drafts, reloadDrafts] = useConsultDrafts(!!profile);
  const draftOf = Object.fromEntries(drafts.map((d) => [d.patient_id, d]));
  const [tab, setTab] = useState("todo");
  const [delay, setDelay] = useState(false);
  const [moving, setMoving] = useState(null);
  const [demo, setDemo] = useState(false);
  useEffect(() => { api.get("/doctors/visibility/me").then(({ data }) => setDemo(!!data.demo)).catch(() => {}); }, []);
  const { data: cday } = useClinicToday([appts], !!clinic);
  const [, tick] = useState(0);
  useEffect(() => { const t = setInterval(() => tick((n) => n + 1), 60000); return () => clearInterval(t); }, []);
  const now = new Date();
  const today = localDay(now);
  const nowHM = `${pad(now.getHours())}:${pad(now.getMinutes())}`;
  const list = appts.filter((a) => a.date === today && a.status !== "RESCHEDULED").sort((x, y) => x.start_time.localeCompare(y.start_time));
  const live = list.filter((a) => a.status !== "CANCELLED");
  const done = list.filter((a) => a.status === "COMPLETED");
  const waiting = list.filter((a) => a.status === "ARRIVED");
  const toReceive = list.filter((a) => ["CONFIRMED", "PENDING", "ARRIVED"].includes(a.status));
  const future = appts.filter((a) => ["CONFIRMED", "PENDING"].includes(a.status) && a.date > today)
    .sort((x, y) => `${x.date}${x.start_time}`.localeCompare(`${y.date}${y.start_time}`));
  const nextAppt = future[0];
  const todayNext = toReceive.find((a) => a.status !== "ARRIVED" && a.start_time >= nowHM);
  const lateOf = (a) => { if (!["CONFIRMED", "PENDING"].includes(a.status) || draftOf[a.patient_id]) return 0; const m = lateMin(a, now); return m > 15 ? m : 0; };
  const summary = !live.length ? "Aucun rendez-vous aujourd'hui."
    : `${live.length} rendez-vous aujourd'hui, ${waiting.length ? `${waiting.length} en salle d'attente` : toReceive.length ? `${toReceive.length} à recevoir` : done.length === live.length ? (done.length > 1 ? "tous terminés" : "terminé") : `${pl(done.length, "terminé")}`}.`;
  const rows = { todo: toReceive, wait: waiting, all: list, done }[tab];
  const tabs = [["todo", "À recevoir", toReceive.length], ["wait", "En salle d'attente", waiting.length], ["done", "Terminés", done.length], ["all", "Tous", null]];
  const absent = async (a) => {
    try { await api.patch(`/appointments/${a.id}/status`, { status: "NO_SHOW" }); toast.success(`${titleName(a.patient_name)} noté absent`); onChanged?.(); }
    catch { toast.error("Impossible de modifier ce rendez-vous"); }
  };
  const openSign = async () => {
    try {
      const { data } = await api.get("/documents");
      const drafts = data.items.filter((d) => d.state === "draft");
      navigate(drafts.length === 1 ? `/medecin?v=docs&doc=${encodeURIComponent(drafts[0].id)}` : "/medecin?v=docs&f=todo");
    } catch { navigate("/medecin?v=docs&f=todo"); }
  };
  const toCash = list.filter((a) => a.status === "COMPLETED" && a.payment_status !== "PAID");
  const openFile = (a) => navigate(`/medecin?v=patients&pid=${a.patient_id}&pn=${encodeURIComponent(a.patient_name || "")}`);
  const name = titleName(user.name).replace(/^Dr\s*/, "");
  const next = waiting[0] || todayNext;
  const todo = [
    info.todo > 0 && <TodoRow key="d" n={info.todo} title={`${info.todo > 1 ? "Documents" : "Document"} à signer`} sub={`${info.todo > 1 ? "comptes rendus" : "compte rendu"} en brouillon`} onClick={openSign} testId="todo-docs" />,
    rxPending > 0 && <TodoRow key="r" n={rxPending} title="Ordonnances à signer" sub="en attente sur cet appareil" onClick={() => navigate("/medecin?v=patients")} testId="todo-rx" />,
    ...(clinic ? [...(cday?.appts || []), ...(cday?.walkins || [])].filter((a) => a.state === "retour" || a.partial_ready).map((a) => <TodoRow key={`res-${a.visit_id}`} n="1" title={a.state === "retour" ? "Résultats à lire" : "Premiers retours des services"} sub={`${titleName(a.patient_name)}${a.services ? ` : ${a.services}` : ""}`} onClick={() => navigate(`/medecin?v=clinic-consult&visit=${a.visit_id}&step=results`)} testId={`todo-results-${a.visit_id}`} />) : []),
    !clinic && toCash.length > 0 && <TodoRow key="c" n={toCash.length} sun title="Règlements à encaisser" sub={formatGNF(toCash.reduce((s, a) => s + (a.fee_gnf || 0), 0))} onClick={() => navigate("/medecin?v=caisse")} testId="todo-cash" />,
    unread.enabled && unread.count > 0 && <TodoRow key="m" n={unread.count} title="Messages de la secrétaire" onClick={() => navigate("/medecin?v=messages")} testId="todo-messages" />,
    profile && !hasSignature && <TodoRow key="s" n="!" sun title="Ajouter votre signature" sub="pour signer vos ordonnances" onClick={() => navigate("/medecin?v=cabinet&s=signature")} testId="todo-signature-link" />,
  ].filter(Boolean);

  return (
    <div className="flex flex-col gap-[18px] text-[#0B3A5C]" data-testid="doctor-today">
      <PlanReminder sub={sub} />
      <MfaNudge />
      <div className="flex flex-wrap items-end gap-3">
        <div className="flex-[1_1_240px]">
          <p className="text-sm text-[#5B6E85] first-letter:uppercase" data-testid="today-date">{clinic ? clinicDate() : new Date().toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" })}</p>
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1"><h1 className="text-2xl md:text-[28px] font-semibold tracking-[-0.4px]" data-testid="today-greeting">Bonjour Dr {name}</h1>
            {demo && <span className="rounded-full bg-[#E8EEF9] text-[#1F5FD1] text-xs font-semibold px-2.5 py-1" data-testid="today-demo-chip">Compte de démonstration</span>}</div>
          <p className="text-[14.5px] text-[#34506B] mt-1" data-testid="today-summary">{clinic ? clinicSummary(cday) : summary}</p>
        </div>
        <div className={`grid ${!clinic && toReceive.length > 0 ? "grid-cols-3" : "grid-cols-2"} md:flex gap-2 md:gap-2.5 w-full md:w-auto min-w-0 [&>button]:min-w-0 [&>button]:px-1.5 md:[&>button]:px-4 [&>button]:text-[12.5px] md:[&>button]:text-sm [&>button]:gap-1 md:[&>button]:gap-2 [&_svg]:w-3.5 [&_svg]:h-3.5 md:[&_svg]:w-[17px] md:[&_svg]:h-[17px]`}>
          {!clinic && toReceive.length > 0 && <button type="button" onClick={() => setDelay(!delay)} className={`${btnGhost} min-h-[44px]`} data-testid="today-delay-btn"><Clock className="w-[17px] h-[17px] shrink-0" />Retard</button>}
          {<button type="button" onClick={onWalkIn} disabled={!profile} className={`${btnGhost} min-h-[44px]`} data-testid="doctor-walkin-btn"><UserRound className="hidden md:block shrink-0" />Sans RDV</button>}
          <button type="button" onClick={onNewAppt} disabled={!profile} className={`${btnPri} min-h-[44px]`} data-testid="doctor-new-appt-btn"><Plus className="hidden md:block shrink-0" />Nouveau RDV</button>
        </div>
      </div>
      {delay && profile && <div className={`${card} p-4`} data-testid="today-delay-panel"><CabinetLive doctorId={profile.id} testId="doctor-live" startOpen /></div>}
      {profile && !demo && !clinic && <VisibilityNotice doctorId={profile.id} />}
      {!clinic && drafts.map((d) => <ResumeConsultCard key={d.patient_id} d={d} userId={user.id} onResume={(x) => onOpen({ patient_id: x.patient_id, patient_name: x.patient_name }, x.step)} onDropped={reloadDrafts} />)}
      {clinic ? <ClinicKpis data={cday} /> : <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
        <Kpi label="Rendez-vous" value={live.length} sub={[toReceive.length && `${toReceive.length} à recevoir`, done.length && pl(done.length, "terminé")].filter(Boolean).join(", ") || "Aucun rendez-vous aujourd'hui"} Icon={CalendarDays} testId="kpi-appts" />
        <Kpi label="En salle d'attente" short="Salle d'attente" value={waiting.length} sub={waiting.length ? `attente moyenne ${avgWait(waiting)}` : "Personne en attente"} Icon={Users} sun testId="kpi-waiting" />
        <Kpi label="Encaissé aujourd'hui" short="Encaissé" value={formatGNF(cash.total)} sub={cash.count ? pl(cash.count, "paiement") : "Aucun paiement aujourd'hui"} Icon={Wallet} testId="kpi-cash" />
        <Kpi label="À signer" value={info.todo} sub={info.todo ? `${info.todo > 1 ? "comptes rendus" : "compte rendu"} en brouillon` : "Aucun document à signer"} Icon={PenLine} testId="kpi-sign" onClick={info.todo ? openSign : null} />
      </div>}
      <div className="grid grid-cols-1 lg:grid-cols-[minmax(0,1fr)_320px] gap-4 items-start">
        {clinic ? <section className="min-w-0 flex flex-col gap-4" data-testid="today-clinic-queue"><DayAppts items={cday?.appts} walkins={cday?.walkins} onFile={openFile} /></section> : <section className={`${card} pt-[18px] pb-1.5 min-w-0`} data-testid="today-appts">
          <div className="flex flex-wrap items-center gap-2.5 px-3.5 md:px-5 pb-3">
            <div className="flex-[1_1_200px]"><h2 className="text-[17px] font-semibold">Votre journée</h2><p className="text-[13px] text-[#5B6E85]">Rendez-vous et salle d&apos;attente, mis à jour en direct</p></div>
            <Link to="/medecin?v=agenda" className="text-sm font-semibold text-[#1F5FD1] min-h-[36px] inline-flex items-center" data-testid="today-see-agenda">Voir l&apos;agenda</Link>
          </div>
          <div className="flex gap-1.5 overflow-x-auto px-3.5 md:px-5 pb-3" data-testid="today-tabs">
            {tabs.map(([k, l, n]) => <button key={k} type="button" onClick={() => setTab(k)} className={`min-h-[40px] px-[15px] rounded-full border text-[13.5px] font-semibold whitespace-nowrap transition-colors ${tab === k ? "bg-[#0B3A5C] border-[#0B3A5C] text-white" : "bg-white border-[#DCE4EE]"}`} data-testid={`today-tab-${k}`}>{l}{n !== null && <span className="font-normal"> ({n})</span>}</button>)}
          </div>
          <div className="hidden md:flex gap-3 px-5 py-2 text-[12.5px] text-[#5B6E85] bg-[#F8FAFC] border-y border-[#EEF2F6]"><span className="w-[70px]">Heure</span><span className="flex-1">Patient et motif</span><span className="w-[150px]">Statut</span><span className="w-[120px] text-right">Action</span></div>
          {!list.length ? <div className="px-5 py-7 text-center" data-testid="today-empty"><p className="font-semibold">Aucun rendez-vous aujourd&apos;hui</p><p className="text-[13px] text-[#5B6E85]">Un patient se présente ? Ajoutez-le en un clic.</p>
            <div className="flex justify-center gap-2 mt-3"><button type="button" onClick={onWalkIn} className={btnGhost} data-testid="today-empty-walkin">Sans RDV</button><button type="button" onClick={onNewAppt} className={btnPri} data-testid="today-empty-new"><Plus className="w-4 h-4" />Nouveau RDV</button></div></div>
            : rows.map((a) => <DayRow key={a.id} a={a} draft={draftOf[a.patient_id]} late={lateOf(a)} onAbsent={absent} onMove={setMoving} onOpen={onOpen} onFile={openFile} />)}
          {!list.length && future.length > 0 && <div className="px-3.5 md:px-5 pb-3" data-testid="today-upcoming"><p className="text-sm font-semibold mb-1">Vos prochains rendez-vous</p>
            {future.slice(0, 3).map((a) => <div key={a.id} className="flex items-center gap-3 py-2.5 border-t border-[#EEF2F6] first:border-t-0"><span className="w-[150px] shrink-0 text-[13px]"><b className="block">{dayWord(a.date, today).split(",")[0]}</b><span className="text-[#5B6E85]">{dateDMY(a.date).slice(0, 5)}, {hm(a.start_time)}</span></span>
              <span className="flex-1 min-w-0"><b className="block text-sm truncate">{titleName(a.patient_name)}</b><span className="block text-[12.5px] text-[#5B6E85] truncate">{a.reason || "Consultation"}</span></span>
              <button type="button" onClick={() => openFile(a)} className="text-sm font-semibold text-[#1F5FD1] min-h-[36px]" data-testid={`today-upcoming-${a.id}`}>Voir</button></div>)}</div>}
          {!!list.length && !rows.length && <p className="px-5 py-6 text-center text-sm text-[#5B6E85]">Aucun patient dans cette liste pour le moment.</p>}
          {!!list.length && <div className="flex flex-wrap justify-between gap-2 px-3.5 md:px-5 pt-2.5 pb-1.5 text-[12.5px] text-[#5B6E85]"><span>{live.length} rendez-vous, {pl(done.length, "terminé")}</span><span>Créneaux de {mins(list[0])} min</span></div>}
        </section>}
        <aside className="flex flex-col gap-4">
          {!clinic && <div className={`${card} p-[18px] flex flex-col gap-2.5`} data-testid="next-patient-card">
            <p className="text-[13px] font-semibold text-[#5B6E85]" data-testid="next-card-title">{next ? "Patient suivant" : "Prochain rendez-vous"}</p>
            {next || nextAppt ? <div className="flex items-center gap-3">
              <span className="w-12 h-12 rounded-full bg-[#1F5FD1] text-white font-semibold flex items-center justify-center shrink-0">{initials((next || nextAppt).patient_name)}</span>
              <div className="min-w-0"><p className="text-[17px] font-semibold break-words" data-testid="next-patient-name">{titleName((next || nextAppt).patient_name)}</p>
                <p className="text-[13px] text-[#5B6E85]" data-testid="next-patient-when">{next ? (next.status === "ARRIVED" ? `${hm(next.start_time)}, arrivée à ${hm(new Date(arrivedAt(next)).toTimeString())}` : `Aujourd'hui à ${hm(next.start_time)}`) : `${dayWord(nextAppt.date, today)} à ${hm(nextAppt.start_time)}`}</p></div>
            </div> : <p className="text-sm text-[#5B6E85]" data-testid="next-none">Aucun rendez-vous à venir</p>}
            {next ? <button type="button" onClick={() => onOpen(next, draftOf[next.patient_id]?.step)} className={`${btnPri} min-h-[44px] text-sm`} data-testid="next-patient-start">{draftOf[next.patient_id] ? <><Pause className="w-4 h-4" />Reprendre la consultation</> : "Démarrer la consultation"}</button>
              : nextAppt && <Link to="/medecin?v=agenda" className={`${btnGhost} min-h-[44px] text-sm`} data-testid="next-appt-see">Voir le rendez-vous</Link>}
          </div>}
          <div className={`${card} p-[18px]`} data-testid="todo-card">
            <p className="text-base font-semibold mb-1">À traiter</p>
            {todo.length ? todo : <p className="text-sm text-[#5B6E85]">Rien à traiter pour le moment.</p>}
          </div>
        </aside>
      </div>
      <RescheduleDialog appt={moving} staff onClose={() => setMoving(null)} onDone={() => { setMoving(null); onChanged?.(); }} />
    </div>
  );
};
