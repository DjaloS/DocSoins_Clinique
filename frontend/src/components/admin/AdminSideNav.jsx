import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { LayoutDashboard, Stethoscope, CreditCard, Wallet, Bell, Pill, Sparkles, ToggleRight, UsersRound, Users, ScrollText, ShieldCheck, LogOut, Menu, X, Building2 } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { DocSoinsLogo, DOCSOINS_DARK } from "@/components/DocSoinsLogo";
import { titleName } from "@/lib/format";

// Menu de l'administration : [clé, libellé, icône, sous-rubriques].
export const ADMIN_NAV = [
  ["dashboard", "Tableau de bord", LayoutDashboard],
  ["doctors", "Médecins", Stethoscope, [["accounts", "Comptes et abonnements"], ["applications", "Inscriptions à vérifier"], ["all", "Tous les médecins"], ["onmg", "Sans numéro d'Ordre"], ["clinics", "Cabinets et cliniques"], ["directory", "Annuaire et recherche"]]],
  ["subs", "Abonnements", CreditCard, [["plans", "Formules"], ["manual", "Activer un forfait à la main"], ["secretariat", "Option Secrétariat"]]],
  ["patients", "Patients", Users],
  ["clinicmode", "DocSoins Clinique", Building2],
  ["pay", "Paiements", Wallet, [["paymethods", "Moyens de paiement"], ["payhelp", "Aide aux paiements"]]],
  ["notifs", "Notifications", Bell], ["drugs", "Médicaments", Pill], ["ai", "Assistant de rédaction", Sparkles],
  ["flags", "Fonctionnalités", ToggleRight], ["team", "Mon équipe admin", UsersRound, null, true], ["audit", "Journal d'activité", ScrollText, null, true],
  ["security", "Sécurité", ShieldCheck],
];

const Item = ({ k, label, Icon, active, onGo, sub }) => (
  <button type="button" onClick={() => onGo(k)} aria-current={active ? "page" : undefined}
    className={`w-full flex items-center gap-3 ${sub ? "pl-11 pr-3 min-h-[40px] text-[13px]" : "px-3 min-h-[44px] text-sm"} rounded-xl font-medium text-left transition-colors ${active ? "bg-[#1F5FD1] text-white" : "text-white/85 hover:bg-white/10"}`}
    data-testid={`admin-nav-${k}`}>{Icon && <Icon className="w-5 h-5 shrink-0" />}<span className="flex-1">{label}</span></button>
);

const NavList = ({ active, onGo, isSuper }) => (
  <div className="flex flex-col gap-0.5 flex-1 overflow-y-auto pr-1">
    {ADMIN_NAV.filter((n) => !n[4] || isSuper).map(([k, label, Icon, subs]) => subs ? (
      <div key={k} className="mt-2">
        <p className="flex items-center gap-3 px-3 min-h-[36px] text-xs font-semibold uppercase tracking-wide text-white/60"><Icon className="w-5 h-5" />{label}</p>
        {subs.map(([sk, sl]) => <Item key={sk} k={sk} label={sl} active={active === sk} onGo={onGo} sub />)}
      </div>
    ) : <Item key={k} k={k} label={label} Icon={Icon} active={active === k} onGo={onGo} />)}
  </div>
);

const Footer = () => {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  return (
    <div className="border-t border-white/15 pt-3 mt-3">
      <p className="text-sm font-semibold text-white truncate px-2" data-testid="admin-nav-name">{titleName(user?.name)}</p>
      <button type="button" onClick={async () => { await logout(); navigate("/admin/connexion", { replace: true }); }} className="mt-1 flex items-center gap-2 px-2 min-h-[44px] rounded-xl text-sm text-white/85 hover:bg-white/10" data-testid="admin-nav-logout"><LogOut className="w-4 h-4" />Déconnexion</button>
    </div>
  );
};

// Menu latéral (ordinateur) + barre et menu burger (mobile).
export const AdminSideNav = ({ active, onGo, isSuper }) => {
  const [open, setOpen] = useState(false);
  const go = (k) => { setOpen(false); onGo(k); };
  return (<>
    <nav className="hidden md:flex flex-col fixed inset-y-0 left-0 z-40 w-64 bg-[#0B3A5C] px-3 py-5" data-testid="admin-side-nav">
      <Link to="/admin" className="text-[30px] px-2 mb-4" data-testid="admin-side-logo"><DocSoinsLogo size="1em" {...DOCSOINS_DARK} /></Link>
      <NavList active={active} onGo={go} isSuper={isSuper} />
      <Footer />
    </nav>
    <div className="md:hidden sticky top-0 z-40 -mx-4 -mt-6 mb-4 h-14 px-3 bg-[#0B3A5C] flex items-center justify-between" data-testid="admin-mobile-bar">
      <Link to="/admin" className="text-[26px]" data-testid="admin-mobile-logo"><DocSoinsLogo size="1em" {...DOCSOINS_DARK} /></Link>
      <button type="button" onClick={() => setOpen(true)} aria-label="Ouvrir le menu" className="w-11 h-11 inline-flex items-center justify-center rounded-xl text-white hover:bg-white/10" data-testid="admin-burger"><Menu className="w-6 h-6" /></button>
    </div>
    {open && <div className="md:hidden fixed inset-0 z-50 flex" data-testid="admin-mobile-menu">
      <div className="w-[85%] max-w-[300px] bg-[#0B3A5C] px-3 py-4 flex flex-col">
        <div className="flex items-center justify-between mb-2"><span className="text-[26px] px-2"><DocSoinsLogo size="1em" {...DOCSOINS_DARK} /></span>
          <button type="button" onClick={() => setOpen(false)} aria-label="Fermer le menu" className="w-11 h-11 inline-flex items-center justify-center rounded-xl text-white" data-testid="admin-burger-close"><X className="w-6 h-6" /></button></div>
        <NavList active={active} onGo={go} isSuper={isSuper} />
        <Footer />
      </div>
      <button type="button" aria-label="Fermer" className="flex-1 bg-black/40" onClick={() => setOpen(false)} />
    </div>}
  </>);
};
