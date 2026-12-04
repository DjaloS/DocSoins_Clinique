import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ArrowLeft, ShieldCheck } from "lucide-react";
import api from "@/lib/api";
import { putSecure, getSecure } from "@/lib/offlineQueue";
import { formatDateFr } from "@/lib/format";
import { useAuth } from "@/context/AuthContext";
import { CareAccess, AccessHistory, ClaimBanner } from "@/components/CareAccess";
import { MyAppointments } from "@/components/MyAppointments";
import { MyDocuments } from "@/components/MyDocuments";
import { ProfileForm } from "@/components/ProfileForm";
import { VersionBadge, VersionHistoryLink } from "@/components/consult/ConsultVersions";
import { PresenceCode } from "@/components/PresenceCode";
import { PatientReports } from "@/components/PatientReports";
import PatientHome from "@/components/patient/PatientHome";
import RxScreen from "@/components/patient/RxScreen";
import DeleteAccount from "@/components/patient/DeleteAccount";
import ClaimSlot from "@/components/patient/ClaimSlot";
import { ProfileMenu } from "@/components/patient/ProfileMenu";
import { TwoFactorCard } from "@/components/TwoFactorCard";
import { InAppLegal, LEGAL_TABS } from "@/components/InAppLegal";
import { AddEmail } from "@/components/patient/AccountExtras";

const TITLES = { appointments: "Mes rendez-vous", documents: "Mes documents", prescriptions: "Mes documents", dmp: "Mon dossier médical", access: "Qui peut voir mon dossier", history: "Qui peut voir mon dossier", profile: "Mon profil", delete: "Supprimer mon compte", infos: "Mes informations", securite: "Double authentification", email: "Ajouter un e-mail" };
const FROM_PROFILE = ["infos", "securite", "delete", "access", "history", "email"];

const Page = ({ title, back, action, children }) => (
  <div data-testid="patient-subpage">
    {back ? <Link to="/patient?tab=profile" className="inline-flex items-center gap-1.5 min-h-[44px] text-sm font-medium text-[#1F5FD1]" data-testid="patient-back-profile"><ArrowLeft className="w-4 h-4" />Profil</Link>
      : <Link to="/patient" className="hidden md:inline-flex items-center gap-1.5 min-h-[44px] text-sm font-medium text-[#1F5FD1]" data-testid="patient-back-home"><ArrowLeft className="w-4 h-4" />Mon espace</Link>}
    <div className="flex items-center justify-between gap-3 mb-4"><h1 className="font-heading text-[21px] sm:text-3xl font-bold text-[#0B3A5C]" data-testid="patient-page-title">{title}</h1>{action}</div>
    {children}
  </div>
);

export default function PatientDashboard() {
  const [params] = useSearchParams();
  const tab = params.get("tab") || "home";
  const rx = params.get("rx");
  if (rx) return <RxScreen id={rx} />;
  if (tab === "home") return <><ClaimBanner /><PresenceCode /><PatientHome /></>;
  if (tab === "profile") return <ProfileMenu />;
  if (LEGAL_TABS.includes(tab)) return <InAppLegal page={tab} base="/patient?tab=" />;
  const body = { appointments: <MyAppointments />, documents: <MyDocuments />, prescriptions: <MyDocuments />, dmp: <Dmp />, infos: <ProfileForm />,
    securite: <div className="max-w-xl"><TwoFactorCard /></div>, email: <AddEmail />, access: <AccessPage />, history: <AccessPage />, delete: <DeleteAccount />, creneau: <ClaimSlot /> }[tab] || <MyAppointments />;
  const isAppts = !body.type || body.type === MyAppointments;
  const action = isAppts && <Link to="/annuaire" className="hidden md:inline-flex items-center min-h-[44px] px-5 rounded-xl bg-[#1F5FD1] hover:bg-[#184FB0] text-white text-sm font-semibold whitespace-nowrap" data-testid="appts-book-btn">+ Prendre rendez-vous</Link>;
  return <Page title={TITLES[tab] || "Mes rendez-vous"} back={FROM_PROFILE.includes(tab)} action={action}>{body}</Page>;
}

const AccessPage = () => (
  <div className="space-y-4 max-w-3xl">
    <p className="text-sm text-[#5F7085]" data-testid="access-intro">Un médecin voit votre dossier complet seulement avec votre accord : à la réservation, au cabinet ou par code. Vous pouvez retirer un accès à tout moment.</p>
    <CareAccess /><AccessHistory />
  </div>
);

function Dmp() {
  const { user } = useAuth();
  const [record, setRecord] = useState(null);
  useEffect(() => {
    api.get(`/records/${user.id}`).then(({ data }) => { setRecord(data); putSecure(`record:${user.id}`, data); })
      .catch(async () => { const c = await getSecure(`record:${user.id}`); if (c) setRecord(c); });
  }, [user.id]);
  if (!record) return <div className="h-40 rounded-2xl bg-[#EEF1F5] animate-pulse" />;
  return (
    <div className="bg-white rounded-2xl border border-[#E2E8F0] p-6 max-w-2xl" data-testid="patient-dmp">
      <div className="flex items-center gap-2 text-[#1F5FD1] text-sm mb-4" data-testid="dmp-secure-note"><ShieldCheck className="w-4 h-4" />Votre dossier est protégé et chiffré.</div>
      <div className="grid sm:grid-cols-2 gap-4 text-sm">
        <Field label="Groupe sanguin" value={record.blood_type || "Non renseigné"} />
        <Field label="Allergies" value={(record.allergies || []).length ? record.allergies.join(", ") : "Aucune renseignée"} />
        <div className="sm:col-span-2"><Field label="Antécédents" value={record.antecedents || "Aucun renseigné"} /></div>
      </div>
      {record.vitals && Object.values(record.vitals).some(Boolean) && (
        <div className="mt-4 pt-4 border-t border-[#E2E8F0]">
          <div className="text-xs font-semibold text-[#5F7085] mb-2">SIGNES VITAUX</div>
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
            {[["Tension", "tension"], ["Pouls", "pouls"], ["Temp.", "temperature"], ["Poids", "poids"], ["SpO₂", "spo2"], ["Glycémie", "glycemie"]].map(([l, k]) => <Vital key={k} label={l} value={record.vitals[k]} />)}
          </div>
        </div>
      )}
      <div className="mt-4 pt-4 border-t border-[#E2E8F0]">
        <div className="text-xs font-semibold text-[#5F7085] mb-2">NOTES DE CONSULTATION</div>
        {(record.clinical_notes || []).length === 0 ? <p className="text-sm text-[#5F7085]">Aucune note.</p> :
          record.clinical_notes.map((n) => (
            <div key={n.id} className="text-sm border-l-2 border-[#1F5FD1] pl-3 py-1 mb-2">
              <p className="text-xs text-[#5F7085] flex flex-wrap items-center gap-2">{formatDateFr(n.date)} · {n.doctor_name} <VersionBadge version={n.version} modifiedAt={n.modified_at} testId={`patient-note-version-${n.id}`} /></p>
              {n.motif && <p className="text-xs text-[#5F7085]">Motif : {n.motif}</p>}
              {n.diagnosis && <p className="font-medium">{n.diagnosis}</p>}
              <p>{n.note}</p>
              {n.version > 1 && n.consultation_id && <VersionHistoryLink consultId={n.consultation_id} />}
            </div>
          ))}
      </div>
      <PatientReports patientId={user.id} />
    </div>
  );
}

function Field({ label, value }) {
  return (<div><div className="text-xs text-[#5F7085]">{label}</div><div className="font-medium text-[#0B3A5C]">{value}</div></div>);
}
function Vital({ label, value }) {
  return (<div className="bg-[#F4F6F8] rounded-lg p-2 text-center"><div className="text-[10px] text-[#5F7085]">{label}</div><div className="font-mono-num font-bold text-sm text-[#0B3A5C]">{value || "Aucune"}</div></div>);
}
