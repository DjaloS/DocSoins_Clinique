import { useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Loader2, ShieldCheck } from "lucide-react";
import { toast } from "sonner";
import { useAuth } from "@/context/AuthContext";
import api, { formatApiErrorDetail } from "@/lib/api";
import { Turnstile } from "@/components/Turnstile";
import { MfaChallenge } from "@/components/MfaChallenge";
import { DocSoinsLogo } from "@/components/DocSoinsLogo";
import { PasswordInput } from "@/components/PasswordInput";

const field = "w-full h-12 rounded-xl border border-[#E2E8F0] px-3 text-sm text-[#0B3A5C]";

// Connexion réservée à l'administration (mot de passe + double authentification).
export default function AdminLogin() {
  const { login, verifyMfa } = useAuth();
  const navigate = useNavigate();
  const captchaRef = useRef(null);
  const [captcha, setCaptcha] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [mfaToken, setMfaToken] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const run = async (fn) => {
    setError(""); setLoading(true);
    try {
      const u = await fn();
      if (u.mfa_required) { setMfaToken(u.mfa_token); return; }
      if (u.role !== "admin") { setError("Cette page est réservée à l'administration."); return; }
      navigate("/admin");
    } catch (e) { setError(formatApiErrorDetail(e.response?.data?.detail) || e.message); } finally { setLoading(false); }
  };
  const submit = async (e) => { e.preventDefault(); await run(() => login(email, password, captcha)); captchaRef.current?.reset(); };
  const resend = async () => {
    if (!email) { setError("Saisissez d'abord votre e-mail administrateur."); return; }
    try { const { data } = await api.post("/auth/admin/setup-link", { email }); setError(""); toast.success(data.message); } catch (e) { setError(formatApiErrorDetail(e.response?.data?.detail)); }
  };
  return (
    <div className="min-h-screen bg-[#0B3A5C] flex items-center justify-center p-4" data-testid="admin-login-page">
      <div className="w-full max-w-sm bg-white rounded-[14px] p-3 sm:p-6">
        <Link to="/" className="inline-block"><DocSoinsLogo size={30} testId="admin-login-logo" /></Link>
        <h1 className="font-heading text-2xl font-bold text-[#0B3A5C] mt-4 flex items-center gap-2"><ShieldCheck className="w-6 h-6 text-[#1F5FD1]" />Administration</h1>
        <p className="text-sm text-[#5B6B7A] mt-1 mb-5">Accès réservé. Mot de passe et code Google Authenticator obligatoires.</p>
        {mfaToken ? <MfaChallenge loading={loading} error={error} onVerify={(code, trust) => run(() => verifyMfa(mfaToken, code, trust))} onCancel={() => { setMfaToken(null); setError(""); }} /> : (
          <form onSubmit={submit} className="space-y-3">
            <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="E-mail administrateur" className={field} data-testid="admin-login-email" />
            <PasswordInput plain autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Mot de passe" className={field} data-testid="admin-login-password" />
            <Turnstile ref={captchaRef} onToken={setCaptcha} testId="admin-login-turnstile" />
            {error && <p className="text-sm text-[#C92A2A]" data-testid="admin-login-error">{error}</p>}
            <button type="submit" disabled={loading || !captcha} className="w-full h-12 rounded-xl bg-[#1F5FD1] hover:bg-[#174BB0] text-white font-semibold inline-flex items-center justify-center gap-2 disabled:opacity-60" data-testid="admin-login-submit">{loading && <Loader2 className="w-4 h-4 animate-spin" />}Se connecter</button>
            <p className="text-xs text-[#5B6B7A]">Après 5 essais incorrects, l&apos;accès est bloqué 15 minutes. Chaque connexion vous est signalée par e-mail.</p>
            <button type="button" onClick={resend} className="w-full min-h-[44px] text-sm font-semibold text-[#1F5FD1] underline" data-testid="admin-resend-link">Renvoyer le lien de création du mot de passe</button>
          </form>)}
      </div>
    </div>
  );
}
