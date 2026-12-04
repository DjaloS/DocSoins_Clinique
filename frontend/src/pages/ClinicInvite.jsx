import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Loader2 } from "lucide-react";
import { toast } from "sonner";
import api from "@/lib/api";
import { errText } from "@/lib/clinic";
import { DocSoinsLogo } from "@/components/DocSoinsLogo";
import { PasswordInput } from "@/components/PasswordInput";
import { Btn, ErrorText } from "@/components/clinic/ClinicUi";

// Invitation à rejoindre une clinique (lien valable 72 h).
export default function ClinicInvite() {
  const { token } = useParams();
  const navigate = useNavigate();
  const [inv, setInv] = useState(null);
  const [pwd, setPwd] = useState("");
  const [pwd2, setPwd2] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  useEffect(() => { api.get(`/clinic-invite/${token}`).then(({ data }) => setInv(data)).catch((e) => setInv({ error: errText(e) })); }, [token]);
  const accept = async () => {
    setErr("");
    if (!inv.has_account && pwd !== pwd2) { setErr("Les deux mots de passe ne correspondent pas."); return; }
    setBusy(true);
    try {
      await api.post(`/clinic-invite/${token}/accept`, inv.has_account ? {} : { password: pwd });
      toast.success("Invitation acceptée");
      navigate(inv.has_account ? "/clinique" : `/login?email=${encodeURIComponent(inv.email)}`);
    } catch (e) { setErr(errText(e)); } finally { setBusy(false); }
  };
  const field = "w-full min-h-[48px] rounded-xl border border-[#C4D2E4] px-3 text-sm";
  return (
    <div className="min-h-screen bg-[#F4F6F8] flex items-center justify-center p-4" data-testid="clinic-invite-page">
      <div className="w-full max-w-md bg-white rounded-2xl border border-[#E3E9F0] p-6 space-y-3">
        <Link to="/" className="inline-block mb-2"><DocSoinsLogo size={30} testId="clinic-invite-logo" /></Link>
        {!inv ? <Loader2 className="w-6 h-6 animate-spin text-[#1F5FD1]" /> : inv.error || inv.expired ? (
          <div data-testid="clinic-invite-invalid"><h1 className="font-heading text-xl font-bold text-[#0B3A5C]">Invitation non valable</h1>
            <p className="text-sm text-[#5F7085] mt-2">{inv.expired ? "Ce lien a expiré (validité 72 heures). Demandez une nouvelle invitation." : inv.error}</p></div>
        ) : (<>
          <h1 className="font-heading text-xl font-bold text-[#0B3A5C]">Rejoindre {inv.clinic_name}</h1>
          <p className="text-sm text-[#5F7085]" data-testid="clinic-invite-summary">{inv.name} ({inv.email}) · {inv.roles.join(", ")}</p>
          {inv.has_account ? <p className="text-sm text-[#34506B]">Vous avez déjà un compte DocSoins : connectez-vous avec cette adresse, puis acceptez.</p> : <>
            <PasswordInput plain autoComplete="new-password" value={pwd} onChange={(e) => setPwd(e.target.value)} placeholder="Mot de passe" className={field} data-testid="clinic-invite-password" />
            <PasswordInput plain autoComplete="new-password" value={pwd2} onChange={(e) => setPwd2(e.target.value)} placeholder="Confirmer le mot de passe" className={field} data-testid="clinic-invite-password2" />
            <p className="text-xs text-[#5F7085]">Au moins 8 caractères avec majuscule, minuscule, chiffre et caractère spécial.</p></>}
          <ErrorText testId="clinic-invite-accept-error">{err}</ErrorText>
          <Btn onClick={accept} disabled={busy} className="w-full" data-testid="clinic-invite-accept">{inv.has_account ? "Accepter l'invitation" : "Créer mon compte"}</Btn>
          {inv.has_account && <Link to="/login" className="block text-center text-sm font-semibold text-[#1F5FD1]" data-testid="clinic-invite-login">Se connecter</Link>}
        </>)}
      </div>
    </div>
  );
}
