import { Link, useNavigate } from "react-router-dom";
import { ChevronRight, LogOut } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { countPendingAll } from "@/lib/offlineQueue";

export const APP_VERSION = "DocSoins · version 1.0";

export const useLogout = () => {
  const { logout } = useAuth();
  const navigate = useNavigate();
  return async () => {
    const n = await countPendingAll();
    if (n && !window.confirm(`${n} action(s) pas encore envoyée(s) seront effacées de cet appareil. Se déconnecter quand même ?`)) return;
    await logout(); navigate("/login", { replace: true });
  };
};

// Ligne d'une liste de réglages (lien, badge à droite ou chevron).
export const MenuRow = ({ to, icon: Icon, label, badge, badgeTone = "grey", testId }) => (
  <Link to={to} className="flex items-center gap-3 min-h-[52px] px-4 text-sm text-[#0B3A5C] hover:bg-[#F5F8FE] transition-colors" data-testid={testId}>
    {Icon && <Icon className="w-[18px] h-[18px] text-[#1F5FD1] shrink-0" />}
    <span className="flex-1 min-w-0">{label}</span>
    {badge != null && badge !== "" ? <span className={`text-xs font-semibold rounded-full px-2.5 py-1 whitespace-nowrap ${badgeTone === "amber" ? "bg-[#F2A516] text-[#0B3A5C]" : badgeTone === "green" ? "bg-[#E6F4EE] text-[#0A6E4F]" : "bg-[#F1F5F9] text-[#5F7085]"}`} data-testid={`${testId}-badge`}>{badge}</span>
      : <ChevronRight className="w-4 h-4 text-[#94A3B8]" />}
  </Link>
);

export const LogoutRow = ({ testId = "menu-logout" }) => {
  const out = useLogout();
  return (
    <button type="button" onClick={out} className="w-full flex items-center gap-3 min-h-[52px] px-4 text-sm font-semibold text-[#1F5FD1] hover:bg-[#F5F8FE]" data-testid={testId}>
      <LogOut className="w-[18px] h-[18px]" />Se déconnecter
    </button>
  );
};

export const MenuGroup = ({ title, children, testId }) => (
  <section data-testid={testId}>
    {title && <p className="text-xs font-bold uppercase tracking-wider text-[#5F7085] mb-2 px-1">{title}</p>}
    <div className="bg-white rounded-2xl border border-[#E2E8F0] divide-y divide-[#EEF1F5] overflow-hidden">{children}</div>
  </section>
);
