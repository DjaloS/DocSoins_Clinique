import { useEffect, useState } from "react";
import { QRCodeSVG } from "qrcode.react";
import api, { formatApiErrorDetail } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { OtpField } from "@/components/MfaChallenge";
import { BackupCodes } from "@/components/TwoFactorCard";
import { Loader2, ShieldCheck } from "lucide-react";
import { toast } from "sonner";

// Écran bloquant : activation obligatoire de Google Authenticator pour l'administrateur.
export const MfaSetupModal = () => {
  const { setUser, logout } = useAuth();
  const [setup, setSetup] = useState(null);
  const [code, setCode] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [done, setDone] = useState(null);

  useEffect(() => {
    api.post("/auth/mfa/setup").then(({ data }) => setSetup(data)).catch((e) => setError(formatApiErrorDetail(e.response?.data?.detail)));
  }, []);

  const confirm = async (e) => {
    e.preventDefault();
    setError(""); setLoading(true);
    try {
      const { data } = await api.post("/auth/mfa/confirm", { code });
      setDone(data);
      toast.success("Double authentification activée");
    } catch (err) { setError(formatApiErrorDetail(err.response?.data?.detail)); setCode(""); }
    finally { setLoading(false); }
  };

  return (
    <div className="fixed inset-0 z-[60] bg-[#FAFBF9] overflow-y-auto" role="dialog" aria-modal="true" data-testid="mfa-setup-modal">
      <div className="gn-flag-bar absolute top-0 left-0 right-0" />
      {done ? <div className="min-h-full w-full max-w-sm mx-auto px-6 py-10 flex flex-col justify-center"><BackupCodes codes={done.backup_codes || []} onDone={() => { const { backup_codes, ...u } = done; setUser(u); }} /></div> : (
      <form onSubmit={confirm} className="min-h-full w-full max-w-sm mx-auto px-6 py-10 flex flex-col justify-center space-y-5">
        <div className="w-12 h-12 rounded-2xl bg-[#E6F4EE] flex items-center justify-center"><ShieldCheck className="w-6 h-6 text-[#0A6E4F]" /></div>
        <div>
          <h1 className="font-heading text-2xl sm:text-3xl font-bold text-[#1A2E26]">Sécurisez votre compte</h1>
          <p className="text-sm text-[#5A6E65] mt-1">La double authentification est obligatoire pour le compte administrateur.</p>
        </div>
        <ol className="text-sm text-[#1A2E26] space-y-1 list-decimal pl-5">
          <li>Installez <b>Google Authenticator</b> sur votre téléphone.</li>
          <li>Scannez ce code QR (ou saisissez la clé).</li>
          <li>Entrez le code à 6 chiffres affiché.</li>
        </ol>
        <div className="bg-white rounded-2xl border border-[#E2E8F0] p-4 flex flex-col items-center gap-3">
          {setup ? <QRCodeSVG value={setup.otpauth_url} size={176} fgColor="#0B3A5C" data-testid="mfa-qr" /> : <div className="w-44 h-44 bg-[#EEF3F0] animate-pulse rounded-xl" />}
          {setup && <code className="text-xs font-mono-num break-all text-center text-[#5A6E65] select-all" data-testid="mfa-secret">{setup.secret}</code>}
        </div>
        <OtpField value={code} onChange={setCode} testId="mfa-setup-code-input" />
        {error && <p className="text-sm text-[#C92A2A]" data-testid="mfa-setup-error">{error}</p>}
        <Button type="submit" disabled={loading || !setup || code.length !== 6} className="w-full min-h-[54px] bg-[#0A6E4F] hover:bg-[#00432A] text-white" data-testid="mfa-setup-submit">
          {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : "Activer la double authentification"}
        </Button>
        <button type="button" onClick={logout} className="text-sm text-[#5A6E65] hover:text-[#0A6E4F] min-h-[48px]" data-testid="mfa-setup-logout">Se déconnecter</button>
      </form>)}
    </div>
  );
};
