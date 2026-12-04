import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import api from "@/lib/api";
import { useClinicMe } from "@/lib/clinic";
import { PageLoader } from "@/components/AppErrorBoundary";
import { ClinicNav } from "@/components/clinic/ClinicNav";
import { Card, RoleChip } from "@/components/clinic/ClinicUi";
import { TeamView } from "@/components/clinic/TeamView";
import { ListsEditor, MyService } from "@/components/clinic/ListsEditor";
import { ThresholdsEditor } from "@/components/clinic/VitalsCard";
import { NurseShell } from "@/components/clinic/NurseShell";
import { LabShell } from "@/components/clinic/LabShell";
import { PharmaShell } from "@/components/clinic/PharmaShell";
import { DirectorShell } from "@/components/clinic/DirectorShell";
import { OptionsView } from "@/components/clinic/OptionsView";
import { AuditView } from "@/components/clinic/AuditView";
import { VisitsView } from "@/components/clinic/VisitsView";
import { ConsultScreen, DoctorQueue } from "@/components/clinic/ConsultScreen";
import { Threads } from "@/components/clinic/ServiceQueue";
import { LabSpace } from "@/components/clinic/LabSpace";
import { NursingSpace } from "@/components/clinic/NursingSpace";
import { PharmacySpace } from "@/components/clinic/PharmacySpace";
import { DoctorAlerts } from "@/components/clinic/DoctorAlerts";
import { BillingView, Dashboard } from "@/components/clinic/VisitLoop";
import DocumentsPage from "@/components/DocumentsPage";

const Soon = ({ label }) => (
  <Card testId="clinic-soon"><p className="text-[#34506B]"><span className="font-semibold text-[#0B3A5C]">{label}</span> : écran prévu dans les prochaines étapes.</p></Card>
);

const Activity = () => <Dashboard />;

const Home = ({ me }) => (
  <div className="space-y-5">
  <Card testId="clinic-home" className="space-y-2">
    <p className="text-[#34506B]">Vous êtes connecté(e) à <span className="font-semibold text-[#0B3A5C]">{me.active.name}</span>{me.active.city && `, ${me.active.city}`}.</p>
    <div className="flex flex-wrap gap-1.5" data-testid="clinic-my-roles">{me.role_labels.map((r) => <RoleChip key={r}>{r}</RoleChip>)}{me.level && <RoleChip>{me.level === "responsable" ? "Responsable" : "Agent"}</RoleChip>}</div>
  </Card>
  {me.level === "responsable" && <MyService />}
  {me.can_lists && !me.roles.includes("directeur") && <ListsEditor />}
  {me.roles.includes("administratrice") && !me.roles.includes("directeur") && <ThresholdsEditor />}
  </div>
);

const day = (iso) => (iso ? new Date(iso).toLocaleDateString("fr-FR") : "");

// Bannière d'abonnement : 7 jours avant la fin, pendant la grâce, puis lecture seule.
const BillingBanner = ({ b }) => {
  if (!b) return null;
  const text = b.state === "grace" ? `Abonnement Clinique expiré le ${day(b.ended)} : période de grâce jusqu'au ${day(b.until)}. Tout reste utilisable, terminez et signez les visites en cours.`
    : b.state === "read_only" ? `Abonnement Clinique expiré le ${day(b.ended)} : lecture seule. Rien n'est supprimé. Renouvelez la formule Clinique depuis la page Abonnement.`
      : b.state === "active" && b.until && b.days_left < 7 ? `${b.mode === "pilot" ? "Le statut pilote" : b.mode === "trial" ? "L'essai gratuit Clinique" : "L'abonnement Clinique"} se termine le ${day(b.until)}. Pensez à renouveler pour ne rien interrompre.` : "";
  if (!text) return null;
  return <p role="status" className="mb-5 rounded-xl border-2 border-[#1F5FD1] bg-[#EEF3FC] px-4 py-3 text-sm font-semibold text-[#0B3A5C]" data-testid="clinic-billing-banner">{text}</p>;
};

const NoClinic = ({ text }) => (
  <div className="min-h-screen bg-[#F4F6F8] flex items-center justify-center p-4" data-testid="clinic-unavailable">
    <Card className="max-w-md text-center"><p className="text-[#34506B]">{text}</p></Card>
  </div>
);

export default function ClinicSpace() {
  const [me, reload] = useClinicMe();
  const [params, setParams] = useSearchParams();
  useEffect(() => { document.body.classList.add("clinic-space"); return () => document.body.classList.remove("clinic-space"); }, []);
  const [unread, setUnread] = useState(0);
  const hasThreads = !!me?.menus?.some((m) => m.key === "echanges");
  const loadUnread = () => api.get("/clinic/threads").then(({ data }) => setUnread(data.unread)).catch(() => {});
  useEffect(() => { if (!hasThreads) return undefined; loadUnread(); const t = setInterval(loadUnread, 30000); return () => clearInterval(t); }, [hasThreads]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!me) return <PageLoader testId="clinic-loading" />;
  if (!me.enabled) return <NoClinic text="Le mode Clinique n'est pas activé." />;
  if (!me.clinics?.length) return <NoClinic text={me.reason || "Vous n'êtes membre d'aucune clinique pour l'instant."} />;
  if (me.roles.length === 1 && me.roles[0] === "infirmier") return <NurseShell me={me} />;
  if (me.roles.length === 1 && me.roles[0] === "laboratoire") return <LabShell me={me} />;
  if (me.roles.length === 1 && me.roles[0] === "pharmacie") return <PharmaShell me={me} />;
  if (me.roles.length === 1 && me.roles[0] === "directeur") return <DirectorShell me={me} reloadMe={reload} />;
  if (me.roles.length === 1 && me.roles[0] === "administratrice") return <DirectorShell me={me} reloadMe={reload} />;
  const keys = me.menus.map((m) => m.key);
  const v = keys.includes(params.get("v")) ? params.get("v") : "accueil";
  const label = me.menus.find((m) => m.key === v)?.label;
  const visit = params.get("visit");
  const openVisit = (id, results) => setParams(results ? { v: "mes_patients", visit: id, step: "results" } : { v: "mes_patients", visit: id });
  const views = { accueil: <Home me={me} />, visites: <VisitsView />, activite: <Activity />, equipe: <TeamView />, options: <OptionsView onChanged={reload} />, journal: <AuditView />, facturation: <BillingView />,
    mes_patients: visit ? <ConsultScreen key={visit} visitId={visit} initialStep={params.get("step")} onExit={() => setParams({ v: "mes_patients" })} onNext={(id) => openVisit(id)} /> : <DoctorQueue onOpen={openVisit} />,
    echanges: <Threads onRead={loadUnread} />, documents: <DocumentsPage />, laboratoire: <LabSpace />, soins: <NursingSpace />, pharmacie: <PharmacySpace /> };
  return (
    <div className="min-h-screen bg-[#F4F6F8]" data-testid="clinic-space">
      <ClinicNav me={me} active={v} badges={{ echanges: unread }} onGo={(k) => setParams(k === "accueil" ? {} : { v: k })} onSwitched={reload} />
      <main className={`md:ml-64 px-3 sm:px-4 md:px-8 py-6 min-w-0 ${v === "mes_patients" ? "max-w-[1500px]" : "max-w-5xl"}`}>
        <h1 className="font-heading text-2xl sm:text-3xl font-bold text-[#0B3A5C] mb-5" data-testid="clinic-title">{v === "accueil" ? me.active.name : label}</h1>
        <BillingBanner b={me.billing} />
        {keys.includes("mes_patients") && <DoctorAlerts />}
        {views[v] || <Soon label={label} />}
      </main>
    </div>
  );
}
