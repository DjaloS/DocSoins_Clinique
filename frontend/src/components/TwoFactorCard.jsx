import { useEffect, useState } from "react";
import { QRCodeSVG } from "qrcode.react";
import { ShieldCheck, Loader2, Download } from "lucide-react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { OtpField } from "@/components/MfaChallenge";
import { PasswordInput } from "@/components/PasswordInput";
import { Switch } from "@/components/ui/switch";

const btn = "inline-flex items-center justify-center gap-2 min-h-[44px] px-4 rounded-xl text-sm font-semibold";
const err = (e) => formatApiErrorDetail(e.response?.data?.detail);

export const BackupCodes = ({ codes, onDone }) => {
  const save = () => {
    const url = URL.createObjectURL(new Blob([`Codes de secours DocSoins\n\n${codes.join("\n")}\n`], { type: "text/plain" }));
    Object.assign(document.createElement("a"), { href: url, download: "docsoins-codes-de-secours.txt" }).click();
    URL.revokeObjectURL(url);
  };
  return (
    <div className="space-y-3" data-testid="mfa-backup-codes">
      <p className="text-sm text-[#0B3A5C]">Notez ces codes de secours et gardez-les en lieu sûr. Si vous perdez votre téléphone, chacun permet de vous connecter une seule fois.</p>
      <ul className="grid grid-cols-2 gap-2 font-mono-num text-sm text-[#0B3A5C]">
        {codes.map((c) => <li key={c} className="rounded-lg bg-[#F5F8FE] px-3 py-2 text-center select-all">{c}</li>)}
      </ul>
      <div className="flex flex-wrap gap-2">
        <button type="button" onClick={save} className={`${btn} border border-[#E2E8F0] text-[#0B3A5C]`} data-testid="mfa-codes-download"><Download className="w-4 h-4" />Télécharger</button>
        <button type="button" onClick={onDone} className={`${btn} bg-[#1F5FD1] text-white`} data-testid="mfa-codes-done">J&apos;ai noté mes codes</button>
      </div>
    </div>
  );
};

const Setup = ({ onCancel, onDone }) => {
  const [setup, setSetup] = useState(null);
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => { api.post("/auth/mfa/setup").then(({ data }) => setSetup(data)).catch((e) => setError(err(e))); }, []);
  const confirm = async (e) => {
    e.preventDefault(); setBusy(true); setError("");
    try { const { data } = await api.post("/auth/mfa/confirm", { code }); onDone(data); }
    catch (e2) { setError(err(e2)); setCode(""); } finally { setBusy(false); }
  };
  return (
    <form onSubmit={confirm} className="space-y-3" data-testid="mfa-enable-form">
      <ol className="text-sm text-[#0B3A5C] list-decimal pl-5 space-y-1">
        <li>Installez Google Authenticator (ou une application équivalente).</li>
        <li>Scannez ce code QR.</li>
        <li>Saisissez le code à 6 chiffres affiché.</li>
      </ol>
      <div className="flex flex-col items-center gap-2 rounded-xl border border-[#E2E8F0] p-3">
        {setup ? <QRCodeSVG value={setup.otpauth_url} size={168} fgColor="#0B3A5C" data-testid="mfa-enable-qr" /> : <div className="w-[168px] h-[168px] bg-[#EEF3F0] animate-pulse rounded-xl" />}
        {setup && <code className="text-xs font-mono-num break-all text-center text-[#5B6B7A] select-all" data-testid="mfa-enable-secret">{setup.secret}</code>}
      </div>
      <OtpField value={code} onChange={setCode} testId="mfa-enable-code" />
      {error && <p className="text-sm text-[#C92A2A]" data-testid="mfa-enable-error">{error}</p>}
      <div className="flex flex-wrap gap-2">
        <button type="submit" disabled={busy || !setup || code.length !== 6} className={`${btn} bg-[#1F5FD1] text-white disabled:opacity-50`} data-testid="mfa-enable-confirm">{busy ? <Loader2 className="w-4 h-4 animate-spin" /> : "Confirmer"}</button>
        <button type="button" onClick={onCancel} className={`${btn} text-[#5B6B7A]`} data-testid="mfa-enable-cancel">Annuler</button>
      </div>
    </form>
  );
};

const Disable = ({ user, onCancel, onDone }) => {
  const [mode, setMode] = useState(user.has_password ? "password" : "email");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const send = async () => {
    setError("");
    try { await api.post("/auth/mfa/disable-code"); setSent(true); toast.success(`Code envoyé à ${user.email}`); } catch (e) { setError(err(e)); }
  };
  const submit = async (e) => {
    e.preventDefault(); setBusy(true); setError("");
    try { const { data } = await api.post("/auth/mfa/disable", mode === "password" ? { password } : { email_code: code }); onDone(data); }
    catch (e2) { setError(err(e2)); } finally { setBusy(false); }
  };
  return (
    <form onSubmit={submit} className="space-y-3" data-testid="mfa-disable-form">
      <p className="text-sm text-[#0B3A5C]">Pour confirmer, {mode === "password" ? "saisissez votre mot de passe." : "saisissez le code reçu par e-mail."}</p>
      {mode === "password"
        ? <PasswordInput value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" placeholder="Mot de passe" className="h-11" data-testid="mfa-disable-password" />
        : sent ? <OtpField value={code} onChange={setCode} testId="mfa-disable-email-code" />
          : <button type="button" onClick={send} className={`${btn} border border-[#E2E8F0] text-[#0B3A5C]`} data-testid="mfa-disable-send-code">Recevoir un code par e-mail</button>}
      {error && <p className="text-sm text-[#C92A2A]" data-testid="mfa-disable-error">{error}</p>}
      <div className="flex flex-wrap gap-2">
        <button type="submit" disabled={busy || (mode === "password" ? !password : code.length !== 6)} className={`${btn} bg-[#B42318] text-white disabled:opacity-50`} data-testid="mfa-disable-confirm">{busy ? <Loader2 className="w-4 h-4 animate-spin" /> : "Désactiver"}</button>
        <button type="button" onClick={onCancel} className={`${btn} text-[#5B6B7A]`} data-testid="mfa-disable-cancel">Annuler</button>
      </div>
      <button type="button" onClick={() => { setMode(mode === "password" ? "email" : "password"); setError(""); }} className="text-sm text-[#1F5FD1] underline min-h-[44px]" data-testid="mfa-disable-switch">
        {mode === "password" ? "Utiliser plutôt un code par e-mail" : "Utiliser plutôt mon mot de passe"}</button>
    </form>
  );
};

// Rubrique « Sécurité » : activer ou désactiver la double authentification (obligatoire pour l'admin).
export const TwoFactorCard = ({ className = "" }) => {
  const { user, setUser } = useAuth();
  const [step, setStep] = useState(null);
  const [codes, setCodes] = useState([]);
  const on = !!user?.mfa_enabled;
  const enabled = ({ backup_codes, ...u }) => { setCodes(backup_codes || []); setUser(u); setStep("codes"); toast.success("Double authentification activée"); };
  const disabled = (u) => { setUser(u); setStep(null); toast.success("Double authentification désactivée"); };
  return (
    <section id="double-auth" className={`bg-white rounded-2xl border border-[#E3E9F0] p-5 ${className}`} data-testid="mfa-card">
      <div className="flex items-start justify-between gap-3 mb-2">
        <h2 className="font-semibold text-base text-[#0B3A5C]">Double authentification</h2>
        {user?.role !== "admin" && <Switch checked={on} onCheckedChange={(v) => setStep(v ? "setup" : "disable")} aria-label="Double authentification" data-testid="mfa-switch" />}
        <span className="sr-only" data-testid="mfa-status">{on ? "Activée" : "Désactivée"}</span>
      </div>
      {step === "codes" && <BackupCodes codes={codes} onDone={() => setStep(null)} />}
      {step === "setup" && <Setup onCancel={() => setStep(null)} onDone={enabled} />}
      {step === "disable" && <Disable user={user} onCancel={() => setStep(null)} onDone={disabled} />}
      {!step && <>
        <p className="text-sm text-[#5B6E85] mb-3" data-testid="mfa-text">{user?.role === "admin" ? "Obligatoire pour le compte administrateur."
          : on ? "Activée. Le code vous est demandé à chaque nouvelle connexion."
            : "Désactivée. Nous vous conseillons de l'activer pour protéger les dossiers de vos patients."}</p>
      </>}
    </section>
  );
};
