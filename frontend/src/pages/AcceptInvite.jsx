import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Loader2 } from "lucide-react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import { DocSoinsLogo } from "@/components/DocSoinsLogo";
import { titleName } from "@/lib/format";
import { PasswordInput } from "@/components/PasswordInput";

// Création du mot de passe d'une secrétaire invitée (lien valable 72 h).
export default function AcceptInvite() {
  const { token } = useParams();
  const navigate = useNavigate();
  const [inv, setInv] = useState(null);
  const [pwd, setPwd] = useState("");
  const [pwd2, setPwd2] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => { api.get(`/v1/secretariat/invite/${token}`).then(({ data }) => setInv(data)).catch((e) => setInv({ error: formatApiErrorDetail(e.response?.data?.detail) })); }, [token]);
  const submit = async (e) => {
    e.preventDefault(); setError("");
    if (pwd !== pwd2) { setError("Les deux mots de passe ne correspondent pas"); return; }
    setBusy(true);
    try { await api.post(`/v1/secretariat/invite/${token}/accept`, { password: pwd }); toast.success("Compte créé : connectez-vous"); navigate(`/login?email=${encodeURIComponent(inv.email)}`); }
    catch (x) { setError(formatApiErrorDetail(x.response?.data?.detail)); } finally { setBusy(false); }
  };
  const field = "w-full min-h-[48px] rounded-xl border border-[#E2E8F0] px-3 text-sm";
  return (
    <div className="min-h-screen bg-[#F4F6F8] flex items-center justify-center p-4" data-testid="accept-invite-page">
      <div className="w-full max-w-md bg-white rounded-[14px] border border-[#E2E8F0] p-6">
        <Link to="/" className="inline-block mb-5"><DocSoinsLogo size={30} testId="invite-logo" /></Link>
        {!inv ? <Loader2 className="w-6 h-6 animate-spin text-[#1F5FD1]" /> : inv.error || inv.expired ? (
          <div data-testid="invite-invalid"><h1 className="font-heading text-xl font-bold text-[#0B3A5C]">Invitation non valable</h1>
            <p className="text-sm text-[#5B6B7A] mt-2">{inv.expired ? "Ce lien a expiré (validité 72 heures). Demandez une nouvelle invitation au médecin." : inv.error}</p></div>
        ) : (
          <form onSubmit={submit} className="space-y-3">
            <h1 className="font-heading text-xl font-bold text-[#0B3A5C]">Rejoindre le secrétariat</h1>
            <p className="text-sm text-[#5B6B7A]" data-testid="invite-summary">{titleName(inv.doctor_name)} vous invite, {titleName(inv.name)} ({inv.email}). Créez votre mot de passe, puis connectez-vous normalement.</p>
            <PasswordInput plain autoComplete="new-password" value={pwd} onChange={(e) => setPwd(e.target.value)} required placeholder="Mot de passe" className={field} data-testid="invite-password" />
            <PasswordInput plain autoComplete="new-password" value={pwd2} onChange={(e) => setPwd2(e.target.value)} required placeholder="Confirmer le mot de passe" className={field} data-testid="invite-password-confirm" />
            <p className="text-xs text-[#5B6B7A]">Au moins 8 caractères avec majuscule, minuscule, chiffre et caractère spécial.</p>
            {error && <p className="text-sm text-[#C92A2A]" data-testid="invite-error">{error}</p>}
            <button type="submit" disabled={busy} className="w-full min-h-[48px] rounded-xl bg-[#1F5FD1] text-white font-semibold inline-flex items-center justify-center gap-2" data-testid="invite-submit">{busy && <Loader2 className="w-4 h-4 animate-spin" />}Créer mon compte</button>
          </form>)}
      </div>
    </div>);
}
