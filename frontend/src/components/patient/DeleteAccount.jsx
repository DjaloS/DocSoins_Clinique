import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Download, Loader2 } from "lucide-react";
import { PasswordInput } from "@/components/PasswordInput";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { downloadAllDocsZip } from "@/lib/zipDocs";

const red = "w-full min-h-[48px] rounded-xl bg-[#B42318] hover:bg-[#912018] text-white font-semibold disabled:opacity-40";
const fr = (iso) => new Date(iso).toLocaleDateString("fr-FR");

export const DownloadDocsButton = ({ className = "", label = "Télécharger mes documents" }) => {
  const [busy, setBusy] = useState(false);
  const go = async () => {
    setBusy(true);
    try { const n = await downloadAllDocsZip(); toast[n ? "success" : "info"](n ? `${n} document(s) téléchargé(s) dans un ZIP` : "Aucun document à télécharger"); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); } finally { setBusy(false); }
  };
  return <button type="button" onClick={go} disabled={busy} className={`inline-flex items-center justify-center gap-2 min-h-[44px] text-sm font-semibold text-[#1F5FD1] ${className}`} data-testid="download-all-docs">
    {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <Download className="w-4 h-4" />}{label}</button>;
};

// « Supprimer mon compte » : explication, SUPPRIMER, code e-mail, puis 30 jours pour changer d'avis.
export default function DeleteAccount() {
  const { logout } = useAuth();
  const [info, setInfo] = useState(null);
  const [word, setWord] = useState("");
  const [step, setStep] = useState("explain");
  const [code, setCode] = useState("");
  const [pw, setPw] = useState("");
  const [busy, setBusy] = useState(false);
  const [purgeOn, setPurgeOn] = useState(null);
  useEffect(() => { api.get("/account/deletion").then(({ data }) => setInfo(data)).catch(() => setInfo({ upcoming: 0 })); }, []);
  const run = async (fn) => { setBusy(true); try { await fn(); } catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); } finally { setBusy(false); } };
  const ask = () => run(async () => { if (!info?.email) { setStep("code"); return; } await api.post("/account/deletion/request", { confirm: word }); setStep("code"); });
  const confirm = () => run(async () => { const { data } = await api.post("/account/deletion/confirm", { code: info?.email ? code : undefined, password: info?.needs_password ? pw : undefined, confirm: word }); setPurgeOn(data.purge_on); setStep("done"); });
  if (step === "done") return (
    <div className="max-w-lg rounded-2xl bg-[#E8EEF9] p-5" data-testid="delete-done">
      <p className="font-heading font-bold text-[#0B3A5C]">Votre compte est désactivé</p>
      <p className="text-sm text-[#0B3A5C] mt-1">Votre compte sera supprimé définitivement le {fr(purgeOn)}. Reconnectez-vous avant cette date pour le réactiver.</p>
      <p className="text-xs text-[#5F7085] mt-2">{info?.email ? "Un e-mail de confirmation vous a été envoyé, sans aucune information médicale." : "La confirmation est disponible dans votre espace."}</p>
      <button type="button" onClick={logout} className="mt-4 min-h-[44px] px-4 rounded-xl bg-[#0B3A5C] text-white text-sm font-semibold" data-testid="delete-done-logout">Fermer</button>
    </div>);
  return (
    <div className="max-w-lg space-y-4" data-testid="delete-account">
      <ul className="rounded-2xl bg-[#FDECEA] border border-[#F5C2BC] p-5 space-y-2 text-sm text-[#0B3A5C] list-disc pl-9" data-testid="delete-explain">
        <li>{info?.upcoming === 1 ? "Votre rendez-vous à venir sera annulé, et le médecin sera prévenu." : info?.upcoming ? `Vos ${info.upcoming} rendez-vous à venir seront annulés, et chaque médecin sera prévenu.` : "Vos rendez-vous à venir seront annulés, et chaque médecin sera prévenu."}</li>
        <li>Votre compte, vos coordonnées et vos accès au dossier seront supprimés.</li>
        <li>Les ordonnances et comptes rendus écrits par vos médecins restent dans leur dossier professionnel. Personne d&apos;autre ne peut les voir.</li>
        <li>Vous avez 30 jours pour changer d&apos;avis : il suffit de vous reconnecter.</li>
      </ul>
      <DownloadDocsButton className="w-full rounded-xl border border-[#E2E8F0] bg-white" label="Télécharger mes documents d'abord" />
      {step === "explain" ? <>
        <label className="block text-sm font-semibold text-[#0B3A5C]">Pour confirmer, tapez SUPPRIMER
          <input value={word} onChange={(e) => setWord(e.target.value.toUpperCase())} className="mt-1 w-full min-h-[48px] rounded-xl border border-[#E2E8F0] px-3 font-semibold" data-testid="delete-word" /></label>
        <button type="button" onClick={ask} disabled={word !== "SUPPRIMER" || busy} className={red} data-testid="delete-continue">{busy ? <Loader2 className="w-4 h-4 animate-spin mx-auto" /> : "Continuer"}</button>
      </> : <>
        {info?.email && <><p className="text-sm text-[#0B3A5C]" data-testid="delete-code-sent">Nous avons envoyé un code à 6 chiffres à {info?.email}.</p>
        <input value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))} inputMode="numeric" placeholder="Code à 6 chiffres"
          className="w-full min-h-[56px] rounded-xl border-2 border-[#1F5FD1] px-4 text-2xl tracking-[0.4em] text-center font-bold" data-testid="delete-code" /></>}
        {info?.needs_password && <label className="block text-sm font-semibold text-[#0B3A5C]">Votre mot de passe
          <PasswordInput plain value={pw} onChange={(e) => setPw(e.target.value)} autoComplete="current-password" className="mt-1 w-full min-h-[48px] rounded-xl border border-[#E2E8F0] px-3" data-testid="delete-password" /></label>}
        <button type="button" onClick={confirm} disabled={(info?.email && code.length !== 6) || (info?.needs_password && !pw) || busy} className={red} data-testid="delete-confirm">{busy ? <Loader2 className="w-4 h-4 animate-spin mx-auto" /> : "Supprimer mon compte"}</button>
        {info?.email && <button type="button" onClick={ask} disabled={busy} className="w-full min-h-[44px] text-sm text-[#1F5FD1]" data-testid="delete-resend">Renvoyer le code</button>}
      </>}
      <Link to="/patient?tab=profile" className="block text-center min-h-[44px] leading-[44px] text-sm font-semibold text-[#1F5FD1]" data-testid="delete-cancel">Annuler</Link>
    </div>
  );
}
