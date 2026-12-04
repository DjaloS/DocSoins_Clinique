import { Link, useNavigate, useLocation } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { useConfig } from "@/context/ConfigContext";
import { ROLE_LABELS, titleName } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { OfflineSync } from "@/components/OfflineSync";
import { UserAvatar } from "@/components/UserAvatar";
import { MiniFooter } from "@/components/MiniFooter";
import { isStandalone } from "@/lib/pwaInstall";
import { PublicBurger } from "@/components/landing/PublicHeader";
import { PublicFooter } from "@/components/landing/PublicFooter";
import { InstallBanner } from "@/components/InstallBanner";
import { NotificationBell, EmailPrompt } from "@/components/NotificationBell";
import { DocSoinsLogo, DOCSOINS_DARK } from "@/components/DocSoinsLogo";
import { countPendingAll } from "@/lib/offlineQueue";
import {
  LogOut, Search, CalendarCheck, FileText,
  FolderLock, Wallet, BookOpen, LayoutDashboard, Users, Settings, UserPlus,
} from "lucide-react";
import { ShieldCheck, CalendarDays, MoreHorizontal, UserRound } from "lucide-react";
import { useEffect, useState } from "react";
import api from "@/lib/api";
import { useUnread, usePresence } from "@/components/doctor/DoctorSideNav";
import { useDoctorClinic } from "@/lib/clinic";
import { ClipboardList } from "lucide-react";
import { StaffBack } from "@/components/StaffBack";
import { StaffTopBar } from "@/components/staff/StaffTopBar";
import { MoreSheet } from "@/components/staff/MoreSheet";

const SecMsgPill = () => {
  const u = useUnread();
  return u.count > 0 ? <Link to="/caisse?tab=messages" className="md:hidden ml-auto shrink-0 whitespace-nowrap rounded-full bg-[#F2A516] text-[#0B3A5C] text-xs font-bold px-2 py-1" data-testid="header-messages-badge">{u.count} message{u.count > 1 ? "s" : ""}</Link> : null;
};

const NAV = {
  patient: [
    { to: "/annuaire", label: "Trouver un médecin", icon: Search },
    { to: "/patient", label: "Mon espace", icon: LayoutDashboard },
  ],
  doctor: [
    { to: "/medecin?v=today", label: "Aujourd'hui", icon: LayoutDashboard },
    { to: "/medecin?v=agenda", label: "Agenda", icon: CalendarDays },
    { to: "/medecin?v=patients", label: "Patients", icon: Users },
    { to: "/medecin?v=caisse", label: "Caisse", icon: Wallet },
    { to: "/medecin?v=plus", label: "Plus", icon: MoreHorizontal, sheet: true, match: ["v=plus", "v=docs", "v=messages", "v=cabinet", "v=stats", "v=forfait", "v=equipe", "v=aide", "v=conditions", "v=confidentialite"] },
  ],
  secretary: [
    { to: "/caisse", label: "Aujourd'hui", icon: LayoutDashboard },
    { to: "/caisse?tab=week", label: "Agenda", icon: CalendarDays },
    { to: "/caisse?tab=patients", label: "Patients", icon: Users },
    { to: "/caisse?tab=caisse", label: "Caisse", icon: Wallet },
    { to: "/caisse?tab=plus", label: "Plus", icon: MoreHorizontal, match: ["tab=plus", "tab=docs", "tab=messages", "tab=journal", "tab=comptes", "tab=securite", "tab=aide", "tab=conditions", "tab=confidentialite"] },
  ],
  admin: [
    { to: "/admin", label: "Administration", icon: Settings },
    { to: "/securite", label: "Sécurité", icon: ShieldCheck },
    { to: "/annuaire", label: "Annuaire", icon: Search },
  ],
};

// Espace patient sur téléphone : 4 boutons en bas.
const PATIENT_MOBILE = [
  { to: "/patient", label: "Accueil", icon: LayoutDashboard },
  { to: "/patient?tab=appointments", label: "Rendez-vous", icon: CalendarDays },
  { to: "/patient?tab=documents", label: "Documents", icon: FileText },
  { to: "/patient?tab=profile", label: "Profil", icon: UserRound, also: ["tab=infos", "tab=securite", "tab=access", "tab=history", "tab=delete", "tab=email", "tab=aide", "tab=conditions", "tab=confidentialite"] },
];

// Accueil de chaque espace (logo) et page Profil / Plus (initiales).
export const HOME = { patient: "/patient", doctor: "/medecin?v=today", secretary: "/caisse", admin: "/admin", clinic: "/clinique" };
const MORE = { patient: "/patient?tab=profile", doctor: "/medecin?v=plus", secretary: "/caisse?tab=plus", admin: "/admin" };
const APP_PATHS = ["/patient", "/medecin", "/caisse", "/securite", "/encaissement", "/admin"];

function BottomNav({ links, pathname, search, className = "md:hidden" }) {
  const hasMsg = links.some((l) => l.match);
  const [unread, setUnread] = useState(0);
  const [sheet, setSheet] = useState(false);
  useEffect(() => {
    if (!hasMsg) return undefined;
    const load = () => api.get("/messages/unread").then(({ data }) => setUnread(data.enabled ? data.count : 0)).catch(() => {});
    load();
    const t = setInterval(load, 20000);
    window.addEventListener("docsoins:messages-read", load);
    return () => { clearInterval(t); window.removeEventListener("docsoins:messages-read", load); };
  }, [hasMsg]);
  return (
    <nav className={`${className} fixed bottom-0 inset-x-0 z-40 bg-[#0B3A5C] no-print pb-[env(safe-area-inset-bottom)]`} data-testid="bottom-nav">
      <div className="flex items-stretch justify-around">
        {links.map((l) => {
          const Icon = l.icon;
          const [p, q] = l.to.split("?");
          const plusActive = l.match && ((pathname === p && l.match.some((m) => search.includes(m))) || pathname === "/securite");
          const others = links.filter((x) => x.match).flatMap((x) => x.match);
          const active = l.match ? plusActive : pathname === p && (q ? (search.includes(q) || (q === "v=today" && !search.includes("v="))) : !search.includes("tab=") && !others.some((m) => search.includes(m))) || !!l.also?.some((m) => search.includes(m));
          const on = active || (l.sheet && sheet);
          const cls = `flex-1 min-h-[56px] flex flex-col items-center justify-center gap-0.5 text-[11px] font-medium transition-colors ${on ? "text-white" : hasMsg ? "text-[#C7D5E8]" : "text-white/70"}`;
          const inner = <><span className={`relative flex items-center justify-center w-12 h-7 transition-colors ${hasMsg ? "rounded-[9px]" : "rounded-full"} ${on ? (hasMsg ? "bg-[#7FA6F0]/25" : "bg-white/20") : ""}`}><Icon className={hasMsg ? "w-[22px] h-[22px]" : "w-5 h-5"} />
            {l.match && unread > 0 && <span className="absolute -top-1 right-1 min-w-[18px] h-[18px] px-1 rounded-full bg-[#F2A516] text-[#0B3A5C] text-[10px] font-bold flex items-center justify-center" data-testid="bottom-nav-plus-count">{unread}</span>}</span>{l.label}</>;
          if (l.sheet) return <button key={l.to} type="button" onClick={() => setSheet(true)} className={cls} data-testid="bottom-nav-plus" aria-expanded={sheet}>{inner}</button>;
          return (
            <Link key={l.to} to={l.to} data-testid={`bottom-nav-${l.label.toLowerCase().replace(/\s+/g, "-")}`} className={cls} aria-current={active ? "page" : undefined}>{inner}</Link>
          );
        })}
      </div>
      <MoreSheet open={sheet} onClose={() => setSheet(false)} />
    </nav>
  );
}

export default function Layout({ children }) {
  const { user, logout } = useAuth();
  const docClinic = useDoctorClinic(user?.role === "doctor");
  usePresence(["doctor", "secretary"].includes(user?.role));
  const { setLowBandwidth } = useConfig();
  const navigate = useNavigate();
  const location = useLocation();

  const links = (user && user.role ? NAV[user.role] || [] : [{ to: "/annuaire", label: "Annuaire", icon: Search }])
    .filter((l) => !(docClinic && l.to === "/medecin?v=caisse"));
  const isDoctor = user?.role === "doctor";
  const pat = user?.role === "patient";
  const isAdminSpace = user?.role === "admin" && location.pathname === "/admin";
  const inDir = !!user && ["patient", "doctor", "secretary"].includes(user.role) && location.pathname === "/annuaire";
  const isStaff = (isDoctor && !inDir) || (user?.role === "secretary" && location.pathname === "/caisse");
  // Connexion faible détectée automatiquement : allège l'affichage, sans bandeau.
  useEffect(() => {
    const c = navigator.connection;
    setLowBandwidth(!!c && (["slow-2g", "2g", "3g"].includes(c.effectiveType) || c.saveData));
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div className="min-h-screen flex flex-col">
      <div className="gn-flag-bar" />

      <header className={`bg-[#0B3A5C] text-white sticky top-0 z-40 no-print shadow-sm ${isStaff ? "hidden" : ""} ${isAdminSpace ? "hidden" : ""}`} data-testid="app-header">
        <div className="max-w-7xl mx-auto px-4 h-16 flex items-center justify-between gap-4">
          {isDoctor && /[?&]v=(forfait|equipe)/.test(location.search) && <Link to="/medecin?v=cabinet" aria-label="Retour à Mon cabinet" className="md:hidden -ml-2 w-11 h-11 inline-flex items-center justify-center rounded-xl hover:bg-white/10" data-testid="header-back"><ArrowLeft className="w-5 h-5" /></Link>}
          <Link to={user ? HOME[user.role] || "/" : "/"} className="flex items-center shrink-0 text-[30px] md:text-[36px] h-full" data-testid="brand-logo" aria-label="DocSoins, accueil">
            <DocSoinsLogo size="1em" {...DOCSOINS_DARK} testId="header-logo-img" />
          </Link>
          {user?.role === "secretary" && <SecMsgPill />}

          <nav className={`hidden ${isStaff ? "" : pat || inDir ? "lg:flex" : "md:flex"} items-center gap-1 flex-1`}>
            {links.map((l) => {
              const Icon = l.icon;
              const [lp, lq] = l.to.split("?");
              const active = location.pathname === lp && (lq ? location.search.includes(lq) : !location.search.includes("tab="));
              return (
                <Link key={l.to} to={l.to} data-testid={`nav-${l.label.toLowerCase().replace(/\s+/g, "-")}`}
                  className={`flex items-center gap-1.5 px-3 py-2 rounded-lg text-sm font-medium transition-colors ${active ? "bg-white/20 text-white" : "text-white/75 hover:bg-white/10 hover:text-white"}`}>
                  <Icon className="w-4 h-4" /> {l.label}
                </Link>
              );
            })}
          </nav>

          <div className="flex items-center gap-3 shrink-0">
            {user ? (
              <>
                {inDir && <Link to={HOME[user.role]} className="hidden md:inline-flex items-center gap-2 min-h-[44px] px-3 rounded-xl bg-white/10 hover:bg-white/20 text-sm font-semibold" data-testid="header-my-space"><UserAvatar user={user} size="w-8 h-8" testId="header-my-space-avatar" />Mon espace</Link>}
                {["patient", "doctor", "secretary"].includes(user.role) && <NotificationBell />}
                <EmailPrompt user={user} />
                {user.role === "patient" && <span className="hidden lg:inline-flex"><UserAvatar user={user} size="w-9 h-9" testId="header-avatar" /></span>}
                {user.role !== "admin" && <Link to={MORE[user.role]} className={`${pat ? "lg:hidden" : "md:hidden"} inline-flex items-center justify-center min-w-[44px] min-h-[44px]`} aria-label={user.role === "patient" ? "Mon profil" : "Plus"} data-testid="header-avatar-mobile"><UserAvatar user={user} size="w-9 h-9" testId="header-avatar-mobile-img" /></Link>}
                <div className="hidden sm:flex flex-col items-end leading-tight">
                  <span className="text-sm font-semibold text-white" data-testid="header-user-name">{titleName(user.name)}</span>
                  {user.role !== "patient" && <Badge variant="outline" className="text-[10px] border-white/50 text-white px-1.5 py-0">{ROLE_LABELS[user.role]}</Badge>}
                </div>
                <Button variant="ghost" size="sm" className={`text-white hover:bg-white/10 hover:text-white min-h-[44px] min-w-[44px] ml-1 ${user.role === "admin" ? "" : pat ? "hidden lg:inline-flex" : "hidden md:inline-flex"}`} onClick={async () => { const n = await countPendingAll(); if (n && !window.confirm(`${n} action(s) pas encore envoyée(s) seront effacées de cet appareil. Se déconnecter quand même ?`)) return; await logout(); navigate("/login", { replace: true }); }} data-testid="logout-btn">
                  <LogOut className="w-4 h-4 sm:mr-1.5" /> <span className="hidden sm:inline">Déconnexion</span>
                </Button>
              </>
            ) : (
              <>
                <PublicBurger dark />
                <Button variant="ghost" className="hidden lg:inline-flex text-white hover:bg-white/10 hover:text-white" onClick={() => navigate("/login")} data-testid="header-login-btn">Se connecter</Button>
                <Button className="hidden lg:inline-flex bg-white text-[#0A6E4F] hover:bg-[#E6F4EE] px-3" aria-label="Inscription" onClick={() => navigate("/register")} data-testid="header-register-btn">
                  <UserPlus className="w-4 h-4 sm:mr-1.5" /><span className="hidden sm:inline">Inscription</span>
                </Button>
              </>
            )}
          </div>
        </div>
      </header>
      {user?.id && <OfflineSync userId={user.id} side={["doctor", "secretary"].includes(user.role)} />}

      <main className={`flex-1 w-full ${isStaff ? "px-3.5 pt-0 pb-28 md:pl-[17rem] md:pr-8 md:pb-10 bg-[#F4F6F8]" : `px-4 py-6 ${isAdminSpace ? "md:pl-[18.5rem] md:pr-8 md:py-8 pb-10" : `${pat ? "pb-28 lg:pb-6" : user ? "pb-28 md:pb-6" : "pb-6"} max-w-7xl mx-auto`}`}`}>
        {isStaff && <div className="mb-[18px]"><StaffTopBar /></div>}{isStaff && <StaffBack />}{children}</main>

      {!isAdminSpace && user && <BottomNav className={pat ? "lg:hidden" : "md:hidden"} links={pat ? PATIENT_MOBILE : links} pathname={location.pathname} search={location.search.replace(/&rx=[^&]*/, "")} />}

      {(() => {
        if (isAdminSpace) return null;
        if (user && (APP_PATHS.includes(location.pathname) || inDir)) return isStaff || isStandalone() ? null : <MiniFooter app className="hidden lg:block" testId="app-footline" />;
        return <div className={user ? (pat ? "pb-16 lg:pb-0" : "pb-16 md:pb-0") : ""}><PublicFooter /></div>;
      })()}
      {user?.role === "patient" && <InstallBanner />}
    </div>
  );
}
