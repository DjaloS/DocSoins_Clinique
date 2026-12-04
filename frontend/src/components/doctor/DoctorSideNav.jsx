import { Link, useNavigate } from "react-router-dom";
import { useEffect, useState } from "react";
import { LayoutGrid, CalendarDays, Users, Wallet, BarChart3, Home, LogOut, MessageSquare, FileText, HelpCircle, Building2, ShieldCheck, ClipboardList, MessagesSquare } from "lucide-react";
import api from "@/lib/api";
import { useClinicMe } from "@/lib/clinic";
import { useAuth } from "@/context/AuthContext";
import { DocSoinsLogo, DOCSOINS_DARK } from "@/components/DocSoinsLogo";
import { countPendingAll } from "@/lib/offlineQueue";

export const DOCTOR_SECTIONS = [
  ["today", "Aujourd'hui", LayoutGrid], ["agenda", "Agenda", CalendarDays], ["patients", "Patients", Users],
  ["caisse", "Caisse", Wallet], ["messages", "Messages", MessageSquare], ["stats", "Statistiques", BarChart3], ["cabinet", "Mon cabinet", Home],
];

// Non-lus de la messagerie (option Secrétariat active uniquement).
export const useUnread = () => {
  const [st, setSt] = useState({ enabled: false, count: 0 });
  useEffect(() => {
    const load = () => api.get("/messages/unread").then(({ data }) => setSt(data)).catch(() => {});
    load();
    const t = setInterval(load, 20000);
    window.addEventListener("docsoins:messages-read", load);
    return () => { clearInterval(t); window.removeEventListener("docsoins:messages-read", load); };
  }, []);
  return st;
};

export const usePresence = (on) => {
  useEffect(() => {
    if (!on) return undefined;
    const ping = () => { if (document.visibilityState === "visible") api.post("/messages/ping").catch(() => {}); };
    ping();
    const t = setInterval(ping, 60000);
    document.addEventListener("visibilitychange", ping);
    return () => { clearInterval(t); document.removeEventListener("visibilitychange", ping); };
  }, [on]);
};

// Carte du cabinet et nombre de brouillons à signer.
export const useNavInfo = () => {
  const [st, setSt] = useState({ todo: 0, cabinet_name: "", district: "", city: "" });
  useEffect(() => {
    const load = () => api.get("/documents/nav").then(({ data }) => setSt(data)).catch(() => {});
    load();
    const t = setInterval(load, 60000);
    window.addEventListener("docsoins:docs-changed", load);
    return () => { clearInterval(t); window.removeEventListener("docsoins:docs-changed", load); };
  }, []);
  return st;
};

export const useStaffLogout = () => {
  const { logout } = useAuth();
  const navigate = useNavigate();
  return async () => {
    const n = await countPendingAll();
    if (n && !window.confirm(`${n} action(s) pas encore envoyée(s) seront effacées de cet appareil. Se déconnecter quand même ?`)) return;
    await logout(); navigate("/login", { replace: true });
  };
};

// Liens d'aide et légaux en petit (utilisé ailleurs).
export const SideLegal = () => (
  <p className="mt-3 px-3 text-[11px] leading-5 text-white/60" data-testid="side-legal">
    <Link to="/aide" className="hover:text-white">Aide</Link> · <Link to="/conditions-utilisation" className="hover:text-white">Conditions</Link> · <Link to="/politique-confidentialite" className="hover:text-white">Confidentialité</Link><br />© 2026 DocSoins
  </p>
);

const NAV_CLS = "flex items-center gap-[11px] w-full px-3 py-2.5 min-h-[44px] rounded-[10px] text-sm text-left transition-colors";
export const SideBtn = ({ k, label, Icon, active, onClick, badge, sun, testId }) => (
  <button type="button" onClick={onClick} aria-current={active ? "page" : undefined}
    className={`${NAV_CLS} ${active ? "bg-[#7FA6F0]/[.18] text-white font-semibold shadow-[inset_3px_0_0_#F2A516]" : "text-[#C7D5E8] hover:bg-[#7FA6F0]/10 hover:text-white"}`} data-testid={testId || `doctor-nav-${k}`}>
    <Icon className="w-[19px] h-[19px] shrink-0" /><span className="flex-1">{label}</span>
    {badge > 0 && <span className={`rounded-full px-2 py-px text-[11.5px] font-semibold ${sun ? "bg-[#F2A516] text-[#0B3A5C] font-bold" : "bg-[#7FA6F0]/[.22] text-white"}`} data-testid={`${testId || `doctor-nav-${k}`}-count`}>{badge}</span>}
  </button>
);

export const CabinetCard = ({ info }) => {
  const ini = (info.cabinet_name || "C").replace(/^Cabinet\s+/i, "C ").split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join("");
  return (
    <div className="flex items-center gap-2.5 p-2.5 mb-[18px] rounded-xl border border-white/[.14] text-white" data-testid="side-cabinet-card">
      <div className="w-[34px] h-[34px] rounded-[9px] bg-[#7FA6F0]/[.22] flex items-center justify-center font-bold text-[13px] shrink-0">{ini}</div>
      <div className="leading-[1.3] min-w-0"><p className="text-[13.5px] font-semibold line-clamp-2" title={info.cabinet_name} data-testid="side-cabinet-name">{info.cabinet_name}</p>
        <p className="text-xs text-[#C7D5E8] truncate" data-testid="side-cabinet-place">{[info.district, info.city].filter(Boolean).join(", ")}</p></div>
    </div>
  );
};

// Lien vers l'espace clinique : seulement si le mode Clinique est activé et que l'utilisateur est membre.
const ClinicLink = () => {
  const [me] = useClinicMe();
  if (!me?.enabled || !me.clinic_access || !me.clinics?.length) return null;
  return <Link to="/clinique" className={`${NAV_CLS} text-[#C7D5E8] hover:bg-[#7FA6F0]/10 hover:text-white`} data-testid="side-nav-clinic"><Building2 className="w-[19px] h-[19px]" />Espace clinique</Link>;
};

export const SideBottom = ({ clinicLink = true }) => {
  const out = useStaffLogout();
  return (
    <div className="mt-auto pt-4">
      {clinicLink && <ClinicLink />}
      <button type="button" onClick={() => window.dispatchEvent(new Event("docsoins:help"))} className={`${NAV_CLS} text-[#C7D5E8] hover:bg-[#7FA6F0]/10 hover:text-white`} data-testid="side-nav-help"><HelpCircle className="w-[19px] h-[19px]" />Aide et raccourcis</button>
      <button type="button" onClick={out} className={`${NAV_CLS} mt-1.5 pt-3.5 rounded-t-none border-t border-white/10 text-[#C7D5E8] hover:bg-[#7FA6F0]/10 hover:text-white`} data-testid="side-nav-logout"><LogOut className="w-[19px] h-[19px]" />Déconnexion</button>
    </div>
  );
};

const Group = ({ title }) => <p className="text-xs text-[#9FB4CF] px-3 pb-1.5 pt-4 first:pt-0">{title}</p>;

// Menu latéral de l'espace médecin (ordinateur). Sur téléphone : barre du bas (Layout).
export const DoctorSideNav = ({ active, onGo, todayCount, clinic }) => {
  const unread = useUnread();
  const info = useNavInfo();
  const S = Object.fromEntries(DOCTOR_SECTIONS.map(([k, l, I]) => [k, [l, I]]));
  const btn = (k, extra = {}) => <SideBtn key={k} k={k} label={S[k][0]} Icon={S[k][1]} active={active === k} onClick={() => onGo(k)} {...extra} />;
  if (clinic) return (
    <nav className="hidden md:flex flex-col fixed inset-y-0 left-0 z-40 w-60 bg-[#0B3A5C] px-3 py-[22px] gap-[3px] overflow-y-auto no-print" aria-label="Navigation principale" data-testid="doctor-side-nav">
      <Link to="/medecin?v=today" onClick={() => onGo("today")} className="text-[25px] ml-2.5 mb-[18px]" data-testid="side-nav-logo"><DocSoinsLogo size="1em" {...DOCSOINS_DARK} /></Link>
      <CabinetCard info={{ cabinet_name: clinic.active?.name, district: clinic.active?.district, city: clinic.active?.district ? "" : clinic.active?.city }} />
      <Group title="Mon activité" />
      {btn("today")}{btn("agenda", { badge: todayCount })}{btn("patients")}{btn("stats")}
      <Group title="Ma clinique" />
      <SideBtn k="docs" label="Documents" Icon={FileText} active={active === "docs"} onClick={() => onGo("docs")} badge={info.todo} />
      {unread.enabled && btn("messages", { badge: unread.count, sun: true })}
      <SideBtn k="cabinet" label="Mon profil" Icon={Home} active={active === "cabinet"} onClick={() => onGo("cabinet")} testId="doctor-nav-profile" />
      <SideBtn k="securite" label="Sécurité" Icon={ShieldCheck} active={active === "securite"} onClick={() => onGo("securite")} testId="doctor-nav-security" />
      <Group title="CLINIQUE" />
      <SideBtn k="clinic-suivi" label="Suivi des demandes" Icon={ClipboardList} active={active === "clinic-suivi"} onClick={() => onGo("clinic-suivi")} testId="doctor-nav-clinic-suivi" />
      <SideBtn k="clinic-echanges" label="Échanges avec les services" Icon={MessagesSquare} active={active === "clinic-echanges"} onClick={() => onGo("clinic-echanges")} testId="doctor-nav-clinic-echanges" />
      <SideBottom clinicLink={false} />
    </nav>
  );
  return (
    <nav className="hidden md:flex flex-col fixed inset-y-0 left-0 z-40 w-60 bg-[#0B3A5C] px-3 py-[22px] gap-[3px] overflow-y-auto no-print" aria-label="Navigation principale" data-testid="doctor-side-nav">
      <Link to="/medecin?v=today" onClick={() => onGo("today")} className="text-[25px] ml-2.5 mb-[18px]" data-testid="side-nav-logo"><DocSoinsLogo size="1em" {...DOCSOINS_DARK} /></Link>
      <CabinetCard info={info} />
      <Group title="Mon activité" />
      {btn("today")}{btn("agenda", { badge: todayCount })}{btn("patients")}{btn("caisse")}{btn("stats")}
      <Group title="Mon cabinet" />
      <SideBtn k="docs" label="Documents" Icon={FileText} active={active === "docs"} onClick={() => onGo("docs")} badge={info.todo} />
      {unread.enabled && btn("messages", { badge: unread.count, sun: true })}
      {btn("cabinet")}
      <SideBottom />
    </nav>
  );
};
