import { Link, useNavigate } from "react-router-dom";
import { LayoutGrid, ClipboardList, Stethoscope, MessagesSquare, FileText, FlaskConical, Syringe, Pill, Monitor, Video, BarChart3, UsersRound, SlidersHorizontal, ScrollText, LogOut, ArrowLeft, Receipt } from "lucide-react";
import api from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { DocSoinsLogo, DOCSOINS_DARK } from "@/components/DocSoinsLogo";

const HOME = { doctor: "/medecin?v=today", secretary: "/caisse" };
const ICONS = { accueil: LayoutGrid, visites: ClipboardList, mes_patients: Stethoscope, echanges: MessagesSquare, documents: FileText, laboratoire: FlaskConical, soins: Syringe, pharmacie: Pill, salle: Monitor, teleconsultation: Video,
  activite: BarChart3, equipe: UsersRound, options: SlidersHorizontal, journal: ScrollText, facturation: Receipt };

const Switcher = ({ me, onSwitched }) => me.clinics.length < 2 ? (
  <div className="p-2.5 mb-4 rounded-xl border border-white/[.14] text-white" data-testid="clinic-current">
    <p className="text-[13.5px] font-semibold">{me.active.name}</p><p className="text-xs text-[#C7D5E8]">{me.active.city}</p>
  </div>
) : (
  <select value={me.active.id} onChange={(e) => api.post("/clinic/active", { clinic_id: e.target.value }).then(onSwitched)}
    className="mb-4 w-full min-h-[44px] rounded-xl bg-[#0B3A5C] border border-white/[.25] text-white text-sm px-2" data-testid="clinic-switcher">
    {me.clinics.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
  </select>
);

export const ClinicNav = ({ me, active, onGo, onSwitched, badges = {} }) => {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  return (
    <nav className="md:fixed md:inset-y-0 md:left-0 md:w-64 bg-[#0B3A5C] px-3 py-5 flex flex-col" data-testid="clinic-side-nav">
      <Link to="/clinique" className="text-[28px] px-2 mb-4" data-testid="clinic-side-logo"><DocSoinsLogo size="1em" {...DOCSOINS_DARK} /></Link>
      <Switcher me={me} onSwitched={onSwitched} />
      <div className="flex md:flex-col gap-1 overflow-x-auto md:overflow-visible">
        {me.menus.map((m) => {
          const Icon = ICONS[m.key] || LayoutGrid;
          const on = active === m.key;
          return <button key={m.key} type="button" onClick={() => onGo(m.key)} aria-current={on ? "page" : undefined}
            className={`shrink-0 flex items-center gap-2.5 px-3 min-h-[44px] rounded-[10px] text-sm text-left transition-colors ${on ? "bg-[#7FA6F0]/[.18] text-white font-semibold shadow-[inset_3px_0_0_#F2A516]" : "text-[#C7D5E8] hover:bg-[#7FA6F0]/10 hover:text-white"}`}
            data-testid={`clinic-nav-${m.key}`}><Icon aria-hidden="true" className="w-[19px] h-[19px]" /><span className="flex-1">{m.label}</span>
            {badges[m.key] > 0 && <span className="rounded-full px-2 text-[11.5px] font-bold bg-[#F2A516] text-[#0B3A5C]" data-testid={`clinic-nav-${m.key}-count`}>{badges[m.key]}</span>}</button>;
        })}
      </div>
      <div className="mt-2 md:mt-auto pt-2 md:pt-4 flex md:block gap-2">
        {user?.role !== "clinic" && <Link to={HOME[user?.role] || "/"} className="flex items-center gap-2 px-3 min-h-[44px] rounded-[10px] text-sm text-[#C7D5E8] hover:text-white" data-testid="clinic-back-space"><ArrowLeft className="w-4 h-4" />Mon espace habituel</Link>}
        <button type="button" onClick={async () => { await logout(); navigate("/login", { replace: true }); }} className="flex items-center gap-2 px-3 min-h-[44px] rounded-[10px] text-sm text-[#C7D5E8] hover:text-white" data-testid="clinic-logout"><LogOut className="w-4 h-4" />Déconnexion</button>
      </div>
    </nav>
  );
};
