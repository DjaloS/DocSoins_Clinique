import { Link } from "react-router-dom";
import { ShieldCheck } from "lucide-react";
import api from "@/lib/api";
import { useAuth } from "@/context/AuthContext";

// Accueil médecin : invitation à activer la double authentification (« Plus tard » = 30 jours).
export const MfaNudge = () => {
  const { user, setUser } = useAuth();
  if (!user || user.mfa_enabled || (user.mfa_nudge_until && user.mfa_nudge_until > new Date().toISOString())) return null;
  const later = async () => {
    const { data } = await api.post("/auth/mfa/snooze").catch(() => ({ data: {} }));
    setUser({ ...user, mfa_nudge_until: data.mfa_nudge_until || new Date(Date.now() + 30 * 864e5).toISOString() });
  };
  return (
    <div className="flex flex-wrap items-center gap-3 bg-white border border-[#E2E8F0] rounded-[14px] p-3 sm:p-4" data-testid="mfa-nudge">
      <ShieldCheck className="w-5 h-5 text-[#1F5FD1] shrink-0" />
      <p className="flex-1 min-w-[180px] text-sm text-[#0B3A5C]">Protégez votre compte : activez la double authentification</p>
      <div className="flex gap-2">
        <Link to="/medecin?v=cabinet&s=securite" className="inline-flex items-center min-h-[44px] px-4 rounded-xl bg-[#1F5FD1] text-white text-sm font-semibold" data-testid="mfa-nudge-enable">Activer</Link>
        <button type="button" onClick={later} className="min-h-[44px] px-4 rounded-xl border border-[#E2E8F0] text-sm text-[#0B3A5C]" data-testid="mfa-nudge-later">Plus tard</button>
      </div>
    </div>
  );
};
