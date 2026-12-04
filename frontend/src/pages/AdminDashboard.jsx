import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { CreditCard } from "lucide-react";
import api from "@/lib/api";

// Aperçu uniquement : remet les comptes de démonstration dans une journée réaliste.
const DemoPrep = () => {
  const [on, setOn] = useState(false);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!window.location.hostname.includes("preview.emergentagent.com")) return;
    api.get("/admin/demo/available").then(({ data }) => setOn(data.enabled)).catch(() => {});
  }, []);
  if (!on) return null;
  const run = async () => {
    setBusy(true);
    try { await api.post("/admin/demo/prepare"); toast.success("Démonstration prête : journée du jour recréée"); }
    catch { toast.error("Une erreur est survenue. Réessayez."); } finally { setBusy(false); }
  };
  return (
    <div className="mb-5 bg-white rounded-2xl border border-[#E3E9F0] px-5 py-4 flex flex-wrap items-center gap-3" data-testid="demo-prep">
      <p className="flex-1 min-w-[220px] text-sm text-[#34506B]">Aperçu uniquement : recrée une journée réaliste pour Dr Mariama Diallo et le secrétariat, calée sur l&apos;heure de Conakry.</p>
      <button type="button" onClick={run} disabled={busy} className="min-h-[42px] px-4 rounded-xl bg-[#1F5FD1] text-white text-sm font-semibold disabled:opacity-60" data-testid="demo-prep-btn">{busy ? "Préparation…" : "Préparer la démonstration"}</button>
    </div>
  );
};
import { Switch } from "@/components/ui/switch";
import { TeamManagement } from "@/components/TeamManagement";
import { AuditLog } from "@/components/AuditLog";
import { AdminKyb } from "@/components/AdminKyb";
import { DrugCatalogAdmin } from "@/components/DrugCatalogAdmin";
import { IcdAdmin } from "@/components/IcdAdmin";
import { AdminAi } from "@/components/AdminAi";
import { AdminPaymentHelp } from "@/components/AdminPaymentHelp";
import { AdminNotifications } from "@/components/AdminNotifications";
import { AdminSecretariat, AdminPlans, AdminManualActivation } from "@/components/AdminSecretariat";
import { ClinicsAdmin } from "@/components/ClinicsAdmin";
import { DoctorApplications } from "@/components/DoctorApplications";
import { AdminSideNav, ADMIN_NAV } from "@/components/admin/AdminSideNav";
import { AdminHome, AdminNoOnmg } from "@/components/admin/AdminHome";
import { AdminDoctorAccounts, AdminPatientAccounts } from "@/components/admin/AccountLists";
import { AdminDirectory } from "@/components/admin/AdminDirectory";
import { AdminClinicMode } from "@/components/admin/AdminClinicMode";
import { useAuth } from "@/context/AuthContext";
import SecuritySettings from "@/pages/SecuritySettings";

// Anciennes adresses ?tab= → nouvelles rubriques.
const LEGACY = { notifs: "notifs", plans: "plans", secretariat: "secretariat", payhelp: "payhelp", kyb: "all", applications: "applications", clinics: "clinics", flags: "flags", team: "team", audit: "audit", drugs: "drugs", ai: "ai" };
const LABELS = Object.fromEntries(ADMIN_NAV.flatMap(([k, l, , subs]) => (subs ? subs : [[k, l]])));

const TrialDays = ({ settings, onChange }) => {
  const [v, setV] = useState("");
  useEffect(() => { if (settings) setV(String(settings.trial_days ?? 60)); }, [settings?.trial_days]); // eslint-disable-line react-hooks/exhaustive-deps
  const n = Number(v);
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 p-3 rounded-xl border border-[#E2E8F0]" data-testid="trial-days-setting">
      <div className="flex-1 min-w-[200px]"><p className="font-medium text-[#0B3A5C]">Durée de l&apos;essai gratuit des médecins</p><p className="text-xs text-[#5B6B7A]">En jours. S&apos;applique aux nouveaux médecins ; les essais en cours gardent leur date de fin.</p></div>
      <input inputMode="numeric" value={v} onChange={(e) => setV(e.target.value.replace(/\D/g, "").slice(0, 3))} className="w-20 h-11 rounded-xl border border-[#E2E8F0] px-3 text-center" data-testid="trial-days-input" />
      <button type="button" disabled={!n || n > 365 || n === settings?.trial_days} onClick={() => onChange({ trial_days: n })} className="min-h-[44px] px-4 rounded-xl bg-[#1F5FD1] text-white text-sm font-semibold disabled:opacity-50" data-testid="trial-days-save">Enregistrer</button>
    </div>
  );
};

const Flags = ({ settings, onChange }) => (
  <div className="bg-white rounded-[14px] border border-[#E2E8F0] p-5 max-w-2xl space-y-3" data-testid="feature-flags">
    <p className="text-sm text-[#0B3A5C] bg-[#FFF4DC] rounded-lg p-3">Activez une fonctionnalité quand vous êtes prêt.</p>
    <TrialDays settings={settings} onChange={onChange} />
    <div className="flex items-center justify-between gap-4 p-3 rounded-xl border border-[#E2E8F0]">
      <div><p className="font-medium text-[#0B3A5C]">Inscription par téléphone</p><p className="text-xs text-[#5B6B7A]">Les patients créent leur compte avec leur numéro et un mot de passe, sans e-mail. Numéro non vérifié (pas de code SMS pour l&apos;instant).</p></div>
      <Switch checked={settings?.phone_signup_enabled !== false} onCheckedChange={(v) => onChange({ phone_signup_enabled: v })} data-testid="flag-phone-signup" />
    </div>
    <div className="flex items-center justify-between gap-4 p-3 rounded-xl border border-[#E2E8F0]">
      <div className="flex gap-3"><span className="w-10 h-10 rounded-xl bg-[#E8EEF9] flex items-center justify-center shrink-0"><CreditCard className="w-5 h-5 text-[#1F5FD1]" /></span>
        <div><p className="font-medium text-[#0B3A5C]">Paiement en ligne des consultations</p><p className="text-xs text-[#5B6B7A]">Disponible quand le versement direct au médecin (Djomy sous-marchands) existera.</p></div></div>
      <Switch checked={false} onCheckedChange={() => toast.error("Indisponible tant que le versement direct au médecin n'existe pas")} data-testid="flag-online-payment" />
    </div>
  </div>
);

export default function AdminDashboard() {
  const { user } = useAuth();
  const isSuper = user?.admin_role === "SUPER_ADMIN";
  const [params, setParams] = useSearchParams();
  const [settings, setSettings] = useState(null);
  const [doctors, setDoctors] = useState([]);
  const s = params.get("s") || LEGACY[params.get("tab")] || "dashboard";
  const go = (k) => { setParams(k === "dashboard" ? {} : { s: k }); window.scrollTo(0, 0); };
  useEffect(() => {
    api.get("/admin/settings").then(({ data }) => setSettings(data)).catch(() => {});
    api.get("/admin/doctors").then(({ data }) => setDoctors(data.items)).catch(() => {});
  }, []);
  const views = {
    dashboard: <AdminHome onGo={go} />, accounts: <AdminDoctorAccounts />, patients: <AdminPatientAccounts />, applications: <DoctorApplications />, all: <AdminKyb />, onmg: <AdminNoOnmg />,
    clinics: <ClinicsAdmin doctors={doctors} setDoctors={setDoctors} />, directory: <AdminDirectory />, plans: <AdminPlans />, manual: <AdminManualActivation />,
    secretariat: <AdminSecretariat />, paymethods: settings && <AdminPaymentHelp settings={settings} part="methods" />,
    payhelp: settings && <AdminPaymentHelp settings={settings} part="help" />, notifs: <AdminNotifications />,
    drugs: <><DrugCatalogAdmin /><IcdAdmin /></>, ai: <AdminAi />, flags: <Flags settings={settings} onChange={(p) => api.patch("/admin/settings", p).then(({ data }) => { setSettings(data); toast.success("Réglage enregistré"); }).catch(() => toast.error("Échec de l'enregistrement"))} />,
    clinicmode: <AdminClinicMode />, team: isSuper && <TeamManagement />, audit: isSuper && <AuditLog />, security: <SecuritySettings />,
  };
  return (
    <div data-testid="admin-dashboard">
      <AdminSideNav active={s} onGo={go} isSuper={isSuper} />
      <h1 className="font-heading text-2xl sm:text-3xl font-bold text-[#0B3A5C] mb-5" data-testid="admin-section-title">{s === "dashboard" ? "Tableau de bord" : LABELS[s]}</h1>
      {s === "dashboard" && <DemoPrep />}
      <div key={s}>{views[s] ?? views.dashboard}</div>
    </div>
  );
}
