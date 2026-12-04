import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Search } from "lucide-react";
import api from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { titleName, hFmt } from "@/lib/format";
import { NotificationBell } from "@/components/NotificationBell";
import { UserAvatar } from "@/components/UserAvatar";
import { HelpDialog } from "@/components/staff/HelpDialog";
import { NetPill, OfflineBanner } from "@/components/staff/NetStatus";

const ageOf = (b) => {
  if (!b) return "";
  const d = new Date(b), t = new Date();
  return `${t.getFullYear() - d.getFullYear() - (t < new Date(t.getFullYear(), d.getMonth(), d.getDate()) ? 1 : 0)} ans`;
};
const nextTxt = (n) => (n ? `RDV ${n.slice(8, 10)}/${n.slice(5, 7)} à ${hFmt(n.slice(11, 16))}` : "");
const initials = (n) => (n || "?").split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join("");

const GlobalSearch = ({ base }) => {
  const navigate = useNavigate();
  const [narrow, setNarrow] = useState(window.matchMedia("(max-width: 767px)").matches);
  useEffect(() => { const m = window.matchMedia("(max-width: 767px)"); const f = () => setNarrow(m.matches); m.addEventListener("change", f); return () => m.removeEventListener("change", f); }, []);
  const [q, setQ] = useState("");
  const [res, setRes] = useState(null);
  const ref = useRef(null);
  useEffect(() => {
    const k = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); ref.current?.focus(); ref.current?.select(); }
      if (e.key === "Escape") { setQ(""); setRes(null); }
    };
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, []);
  useEffect(() => {
    const s = q.trim();
    if (s.length < 2) { setRes(null); return undefined; }
    const t = setTimeout(() => api.get("/patients/mine", { params: { q: s, limit: 5 } }).then(({ data }) => setRes(data.items)).catch(() => setRes([])), 250);
    return () => clearTimeout(t);
  }, [q]);
  const open = (p) => { setQ(""); setRes(null); navigate(`${base}pid=${p.id}&pn=${encodeURIComponent(p.name)}`); };
  return (
    <div className="relative flex-1 min-w-0 md:max-w-[520px]">
      <label className="sr-only" htmlFor="global-search">Rechercher un patient ou un dossier</label>
      <Search className="absolute left-3.5 top-[13px] w-[18px] h-[18px] text-[#8A99AD] pointer-events-none" />
      <input id="global-search" ref={ref} value={q} onChange={(e) => setQ(e.target.value)} autoComplete="off" placeholder={narrow ? "Rechercher un patient" : "Rechercher un patient, un téléphone, un dossier"}
        className="w-full min-h-[44px] rounded-xl border-[1.5px] border-[#C4D2E4] bg-white pl-10 pr-3 text-sm text-[#0B3A5C] placeholder:text-[#8A99AD] focus:outline-none focus:border-[#1F5FD1] focus:ring-[3px] focus:ring-[#1F5FD1]/15" data-testid="global-search-input" />
      {res && (
        <div className="absolute left-0 right-0 top-[50px] z-50 bg-white border border-[#E3E9F0] rounded-[14px] shadow-[0_18px_40px_rgba(11,58,92,.16)] p-1.5" data-testid="global-search-results">
          {res.map((p) => (
            <button key={p.id} type="button" onClick={() => open(p)} className="w-full flex items-center gap-2.5 text-left px-2.5 py-2 rounded-[10px] hover:bg-[#F4F8FF] transition-colors" data-testid={`global-search-result-${p.id}`}>
              <span className="w-8 h-8 rounded-full bg-[#E8EEF9] text-[#1A52B8] text-[11.5px] font-semibold flex items-center justify-center shrink-0">{initials(p.name)}</span>
              <span className="flex-1 min-w-0"><b className="block font-semibold text-sm text-[#0B3A5C] truncate">{titleName(p.name)}</b>
                <span className="block text-[12.5px] text-[#5B6E85] truncate">{[ageOf(p.birth_date), p.phone_masked, nextTxt(p.next_appointment)].filter(Boolean).join(", ")}</span></span>
            </button>
          ))}
          {res.length === 0 && <p className="p-2.5 text-[13.5px] text-[#5B6E85]" data-testid="global-search-empty">Aucun patient trouvé. Vérifiez l&apos;orthographe ou le numéro.</p>}
        </div>
      )}
    </div>
  );
};

const useProfile = (role) => {
  const [p, setP] = useState(null);
  useEffect(() => { if (role === "doctor") api.get("/doctors/me").then(({ data }) => setP(data)).catch(() => {}); }, [role]);
  return p;
};

// Barre du haut de l'espace médecin et secrétariat : recherche, connexion, cloche, identité.
export const StaffTopBar = () => {
  const { user } = useAuth();
  const doc = user?.role === "doctor";
  const profile = useProfile(user?.role);
  return (
    <div className="sticky top-0 z-30 -mx-3.5 md:mx-0 px-3.5 md:px-0 bg-[#F4F6F8] no-print" data-testid="staff-topbar">
      <div className="flex items-center gap-2.5 md:gap-3.5 py-3.5 border-b border-[#E3E9F0]">
        <GlobalSearch base={doc ? "/medecin?v=patients&" : "/caisse?tab=patients&"} />
        <div className="ml-auto flex items-center gap-1.5 md:gap-3.5 shrink-0">
          <NetPill />
          <NotificationBell light />
          <Link to={doc ? "/medecin?v=plus" : "/caisse?tab=plus"} className="flex items-center gap-2.5 min-h-[44px]" data-testid="topbar-identity">
            <UserAvatar user={{ ...user, avatar_url: profile?.photo_url || user?.avatar_url }} size="w-9 h-9" testId="topbar-avatar" />
            <span className="hidden md:block leading-tight"><span className="block text-[13.5px] font-semibold text-[#0B3A5C]" data-testid="topbar-name">{titleName(user?.name)}</span>
              <span className="block text-xs text-[#5B6E85]" data-testid="topbar-role">{doc ? profile?.specialty || "Médecin" : "Secrétaire"}</span></span>
          </Link>
        </div>
      </div>
      <OfflineBanner />
      <HelpDialog />
    </div>
  );
};
