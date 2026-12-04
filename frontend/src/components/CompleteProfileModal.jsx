import { useState } from "react";
import api, { formatApiErrorDetail } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { BirthDateField } from "@/components/BirthDateField";
import { Loader2, UserCheck } from "lucide-react";
import { toast } from "sonner";

const GN_MOBILE = /^(?:\+?224|00224)?6\d{8}$/;

const maskDate = (v) => {
  const d = v.replace(/\D/g, "").slice(0, 8);
  return [d.slice(0, 2), d.slice(2, 4), d.slice(4, 8)].filter(Boolean).join("/");
};

// jj/mm/aaaa -> YYYY-MM-DD si date réelle et passée, sinon "".
const toIso = (s) => {
  const m = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(s);
  if (!m) return "";
  const [, dd, mm, yyyy] = m;
  const dt = new Date(Number(yyyy), Number(mm) - 1, Number(dd));
  const real = dt.getDate() === Number(dd) && dt.getMonth() === Number(mm) - 1 && Number(yyyy) >= 1900;
  return real && dt < new Date() ? `${yyyy}-${mm}-${dd}` : "";
};

// Écran bloquant : finalisation du profil après une inscription Google.
export const CompleteProfileModal = () => {
  const { user, setUser, logout } = useAuth();
  const [phone, setPhone] = useState("");
  const [birthDate, setBirthDate] = useState("");
  const [approx, setApprox] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const phoneOk = GN_MOBILE.test(phone.replace(/[\s().-]/g, ""));

  const submit = async (e) => {
    e.preventDefault();
    setError(""); setLoading(true);
    try {
      const { data } = await api.post("/v1/auth/complete-oauth-profile", { phone, birthDate, birthDateApprox: approx });
      setUser(data);
      toast.success("Profil complété. Vous pouvez prendre rendez-vous.");
    } catch (err) { setError(formatApiErrorDetail(err.response?.data?.detail)); }
    finally { setLoading(false); }
  };

  return (
    <div className="fixed inset-0 z-[60] bg-[#FAFBF9] overflow-y-auto" role="dialog" aria-modal="true" data-testid="complete-profile-modal">
      <div className="gn-flag-bar absolute top-0 left-0 right-0" />
      <form onSubmit={submit} className="min-h-full w-full max-w-sm mx-auto px-6 py-12 flex flex-col justify-center space-y-5">
        <div className="w-12 h-12 rounded-2xl bg-[#E6F4EE] flex items-center justify-center"><UserCheck className="w-6 h-6 text-[#0A6E4F]" /></div>
        <div>
          <h1 className="font-heading text-2xl sm:text-3xl font-bold text-[#1A2E26]">Finalisez votre profil</h1>
          <p className="text-sm text-[#5A6E65] mt-1">Bienvenue {user?.name}. Ces informations sont obligatoires pour réserver vos rendez-vous.</p>
        </div>
        <div>
          <Label>Date de naissance</Label>
          <div className="mt-1"><BirthDateField value={birthDate} onChange={setBirthDate} approx={approx} onApprox={setApprox} testId="complete-profile-birth" /></div>
        </div>
        <div>
          <Label htmlFor="cp-phone">Téléphone (Guinée)</Label>
          <Input id="cp-phone" type="tel" inputMode="tel" value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="+224 6XX XX XX XX" className="h-12 mt-1" data-testid="complete-profile-phone" />
          {phone && !phoneOk && <p className="text-xs text-[#C92A2A] mt-1" data-testid="complete-profile-phone-hint">Format attendu : 6XX XX XX XX ou +224 6XX XX XX XX</p>}
        </div>
        {error && <p className="text-sm text-[#C92A2A]" data-testid="complete-profile-error">{error}</p>}
        <Button type="submit" disabled={loading || !phoneOk || !birthDate} className="w-full min-h-[54px] bg-[#0A6E4F] hover:bg-[#00432A] text-white" data-testid="complete-profile-submit">
          {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : "Valider et accéder à mes rendez-vous"}
        </Button>
        <button type="button" onClick={logout} className="text-sm text-[#5A6E65] hover:text-[#0A6E4F] min-h-[44px]" data-testid="complete-profile-logout">Se déconnecter</button>
      </form>
    </div>
  );
};
