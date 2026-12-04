import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Menu, X, ChevronDown, Home, ArrowLeftRight, LogOut } from "lucide-react";
import { DocSoinsLogo } from "@/components/DocSoinsLogo";
import { useAuth } from "@/context/AuthContext";
import { UserAvatar } from "@/components/UserAvatar";
import { titleName } from "@/lib/format";
import { countPendingAll } from "@/lib/offlineQueue";

const NAV = [["/annuaire", "Trouver un médecin"], ["/#comment-ca-marche", "Comment ça marche"], ["/#a-propos", "À propos"]];
// Tous les liens du pied de page, rangés dans le menu ☰ sur téléphone.
const MORE_LINKS = [["/a-propos", "À propos de DocSoins"], ["/#faq", "Questions fréquentes"], ["/aide", "Aide et contact"], ["/messages-frauduleux", "Messages frauduleux"],
  ["/conditions-utilisation", "Conditions d'utilisation"], ["/politique-confidentialite", "Politique de confidentialité"], ["/mentions-legales", "Mentions légales"],
  ["/cookies", "Cookies"], ["/supprimer-mon-compte", "Supprimer mon compte"]];
const home = { patient: "/patient", doctor: "/medecin?v=today", secretary: "/caisse", admin: "/admin" };
const link = "whitespace-nowrap inline-flex items-center min-h-[44px] text-sm font-medium text-[#0B3A5C] hover:text-[#1F5FD1] transition-colors";

const ROLE = { patient: "Patient", doctor: "Médecin", secretary: "Secrétariat", admin: "Administrateur" };
const shortName = (u) => {
  const n = titleName(u.name || "");
  return u.role === "doctor" ? `Dr ${n.replace(/^Dr\.?\s+/, "").split(/\s+/).pop()}` : n.split(/\s+/)[0];
};
const isPro = (u) => u && ["doctor", "secretary", "admin"].includes(u.role);

// Déconnexion (« Changer de compte » ouvre ensuite la page de connexion).
const useSignOut = () => {
  const { logout } = useAuth();
  const navigate = useNavigate();
  return async (to) => {
    const n = await countPendingAll();
    if (n && !window.confirm(`${n} action(s) pas encore envoyée(s) seront effacées de cet appareil. Se déconnecter quand même ?`)) return;
    await logout(); navigate(to, { replace: true });
  };
};

const Who = ({ user }) => (
  <div className="flex items-center gap-3" data-testid="account-who">
    <UserAvatar user={user} size="w-10 h-10" testId="account-avatar" />
    <div className="min-w-0"><p className="font-heading font-bold text-sm text-[#0B3A5C] truncate" data-testid="account-name">{titleName(user.name)}</p>
      <span className="inline-block mt-0.5 rounded-full bg-[#E8EEF9] text-[#1F5FD1] text-[11px] font-semibold px-2 py-0.5" data-testid="account-role">{ROLE[user.role]}</span></div>
  </div>
);

const row = "w-full flex items-center gap-2 min-h-[44px] px-3 rounded-xl text-sm text-left hover:bg-[#F5F8FE]";
const AccountItems = ({ close }) => {
  const out = useSignOut();
  return (<>
    <button type="button" onClick={() => { close(); out("/login"); }} className={`${row} text-[#0B3A5C]`} data-testid="account-switch"><ArrowLeftRight className="w-4 h-4" />Changer de compte</button>
    <button type="button" onClick={() => { close(); out("/"); }} className={`${row} text-[#B42318]`} data-testid="account-logout"><LogOut className="w-4 h-4" />Se déconnecter</button>
  </>);
};

// Bouton « Mon espace » avec initiales et prénom, et son menu (ordinateur).
const AccountMenu = ({ user }) => {
  const [open, setOpen] = useState(false);
  const ref = useRef(null);
  useEffect(() => {
    const off = (e) => { if (ref.current && !ref.current.contains(e.target)) setOpen(false); };
    document.addEventListener("mousedown", off);
    return () => document.removeEventListener("mousedown", off);
  }, []);
  return (
    <div className="relative" ref={ref}>
      <button type="button" onClick={() => setOpen(!open)} aria-expanded={open} aria-haspopup="menu" className="inline-flex items-center gap-2 min-h-[44px] pl-1.5 pr-3 rounded-xl bg-[#1F5FD1] hover:bg-[#174BB0] text-white text-sm font-semibold whitespace-nowrap" data-testid="header-my-space">
        <UserAvatar user={user} size="w-8 h-8" testId="header-my-space-avatar" />{shortName(user)} · Mon espace<ChevronDown className="w-4 h-4" />
      </button>
      {open && <div role="menu" className="absolute right-0 top-full mt-2 w-64 bg-white rounded-2xl border border-[#E2E8F0] shadow-lg p-2 z-50" data-testid="account-menu">
        <div className="p-2 pb-3 border-b border-[#EEF1F5] mb-1"><Who user={user} /></div>
        <Link to={home[user.role] || "/"} onClick={() => setOpen(false)} className={`${row} text-[#0B3A5C]`} data-testid="account-go-space"><Home className="w-4 h-4" />Aller à mon espace</Link>
        <AccountItems close={() => setOpen(false)} />
      </div>}
    </div>
  );
};

const Actions = ({ user }) => (user
  ? <AccountMenu user={user} />
  : <>
    <Link to="/login" className="whitespace-nowrap inline-flex items-center min-h-[44px] px-4 rounded-xl border border-[#E2E8F0] bg-white text-sm font-semibold text-[#0B3A5C]" data-testid="header-login">Se connecter</Link>
    <Link to="/register" className="whitespace-nowrap inline-flex items-center min-h-[44px] px-4 rounded-xl bg-[#1F5FD1] hover:bg-[#0B3A5C] transition-colors text-white text-sm font-semibold" data-testid="header-register">Créer un compte</Link>
  </>);

const MenuPanel = ({ user, close }) => (
  <div className="lg:hidden absolute inset-x-0 top-full border-t border-[#E2E8F0] bg-white px-4 py-3 flex flex-col max-h-[80vh] overflow-y-auto shadow-lg" data-testid="header-mobile-menu">
    {user && <div className="pb-3 space-y-3"><Who user={user} />
      <Link to={home[user.role] || "/"} onClick={close} className="w-full inline-flex items-center justify-center min-h-[48px] rounded-xl bg-[#1F5FD1] text-white text-sm font-semibold" data-testid="menu-go-space">Aller à mon espace</Link></div>}
    {NAV.map(([to, l]) => <a key={to} href={to} onClick={close} className={link}>{l}</a>)}
    {!isPro(user) && <Link to="/inscription-pro" onClick={close} className={`${link} text-[#1F5FD1]`} data-testid="menu-doctor">Vous êtes médecin ?</Link>}
    {user ? <div className="border-t border-[#EEF1F5] mt-1 pt-1"><div className="-mx-3"><AccountItems close={close} /></div></div> : <div className="flex flex-wrap gap-2 py-2"><Actions user={user} /></div>}
    <div className="border-t border-[#EEF1F5] pt-2 mt-1 grid grid-cols-1">
      {MORE_LINKS.map(([to, l]) => <a key={to} href={to} onClick={close} className="inline-flex items-center min-h-[44px] text-sm text-[#5F7085] hover:text-[#1F5FD1]" data-testid={`menu-link-${to.replace(/\W/g, "")}`}>{l}</a>)}
    </div>
  </div>
);

// Bouton ☰ seul (en-tête de l'annuaire et des fiches médecin pour les visiteurs).
export const PublicBurger = ({ dark = false }) => {
  const [open, setOpen] = useState(false);
  const { user } = useAuth();
  return (
    <>
      <button type="button" className={`lg:hidden w-11 h-11 flex items-center justify-center rounded-xl border ${dark ? "border-white/30 text-white" : "border-[#E2E8F0]"}`} onClick={() => setOpen(!open)} aria-expanded={open} aria-label="Menu" data-testid="header-burger">
        {open ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
      </button>
      {open && <MenuPanel user={user} close={() => setOpen(false)} />}
    </>
  );
};

export const PublicHeader = () => {
  const { user } = useAuth();
  return (
    <header className="sticky top-0 z-40 bg-white/90 backdrop-blur border-b border-[#E2E8F0]" data-testid="public-header">
      <div className="relative max-w-7xl mx-auto px-4 h-16 flex items-center gap-6">
        <Link to={user ? home[user.role] || "/" : "/"} className="text-[28px] shrink-0" data-testid="header-logo" aria-label="DocSoins, accueil"><DocSoinsLogo size="1em" /></Link>
        <nav className="hidden lg:flex items-center gap-6" aria-label="Menu principal">
          {NAV.map(([to, l]) => <a key={to} href={to} className={link} data-testid={`header-nav-${to.replace(/\W/g, "")}`}>{l}</a>)}
        </nav>
        <div className="hidden lg:flex items-center gap-3 ml-auto">
          {!isPro(user) && <Link to="/inscription-pro" className={`${link} text-[#1F5FD1] mr-2`} data-testid="header-doctor">Vous êtes médecin ?</Link>}
          <Actions user={user} />
        </div>
        <div className="lg:hidden ml-auto"><PublicBurger /></div>
      </div>
    </header>
  );
};
