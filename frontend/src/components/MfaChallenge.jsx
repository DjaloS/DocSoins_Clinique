import { useState } from "react";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Loader2, ShieldCheck } from "lucide-react";

// Champ code à 6 chiffres (clavier numérique) partagé par la connexion et l'activation MFA.
export const OtpField = ({ value, onChange, testId }) => (
  <Input type="text" inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={value} autoFocus
    onChange={(e) => onChange(e.target.value.replace(/\D/g, "").slice(0, 6))} placeholder="000000"
    className="h-[54px] text-center text-2xl font-mono-num tracking-[0.5em]" data-testid={testId} />
);

// Étape 2 de la connexion professionnelle : code Google Authenticator.
export const MfaChallenge = ({ onVerify, onCancel, error, loading }) => {
  const [code, setCode] = useState("");
  const [trust, setTrust] = useState(false);
  const [backup, setBackup] = useState(false);
  const ok = backup ? /^[a-f0-9]{5}-[a-f0-9]{5}$/.test(code) : code.length === 6;
  return (
    <form onSubmit={(e) => { e.preventDefault(); onVerify(code.trim().toLowerCase(), trust); }} className="space-y-4" data-testid="mfa-challenge">
      <div className="flex items-center gap-3">
        <span className="w-11 h-11 rounded-xl bg-[#E8EEF9] flex items-center justify-center"><ShieldCheck className="w-5 h-5 text-[#1F5FD1]" /></span>
        <div>
          <h2 className="font-heading font-semibold text-[#0B3A5C] text-base md:text-lg">Double authentification</h2>
          <p className="text-sm text-[#5B6B7A]">{backup ? "Saisissez un de vos codes de secours (ex. 3fa9c-07b1e)." : "Saisissez le code à 6 chiffres affiché dans Google Authenticator."}</p>
        </div>
      </div>
      {backup ? <Input value={code} onChange={(e) => setCode(e.target.value.trim().toLowerCase().slice(0, 11))} autoFocus placeholder="xxxxx-xxxxx" className="h-[54px] text-center text-lg font-mono-num" data-testid="mfa-backup-input" />
        : <OtpField value={code} onChange={setCode} testId="mfa-code-input" />}
      <button type="button" onClick={() => { setBackup(!backup); setCode(""); }} className="text-sm text-[#1F5FD1] underline min-h-[44px]" data-testid="mfa-use-backup">
        {backup ? "Utiliser le code de l'application" : "Utiliser un code de secours"}</button>
      <label className="flex items-center gap-2 min-h-[44px] text-sm text-[#0B3A5C]">
        <input type="checkbox" className="w-5 h-5 accent-[#1F5FD1]" checked={trust} onChange={(e) => setTrust(e.target.checked)} data-testid="mfa-trust-device" />
        <span>Faire confiance à cet appareil pendant 30 jours<span className="block text-xs text-[#5B6B7A]" data-testid="mfa-trust-hint">Ne cochez pas sur un téléphone ou un ordinateur partagé</span></span>
      </label>
      {error && <p className="text-sm text-[#C92A2A]" data-testid="mfa-error">{error}</p>}
      <Button type="submit" disabled={loading || !ok} className="w-full min-h-[54px] rounded-xl bg-[#1F5FD1] hover:bg-[#174BB0] text-white" data-testid="mfa-submit-btn">
        {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : "Vérifier et me connecter"}
      </Button>
      <button type="button" onClick={onCancel} className="w-full min-h-[48px] text-sm text-[#5B6B7A] hover:text-[#1F5FD1]" data-testid="mfa-cancel-btn">Retour à la connexion</button>
    </form>
  );
};
