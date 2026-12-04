import { useEffect, useRef, useState } from "react";
import api from "@/lib/api";
import { useNavigate, Link, useSearchParams } from "react-router-dom";
import { useAuth } from "@/context/AuthContext";
import { formatApiErrorDetail } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { PasswordInput } from "@/components/PasswordInput";
import { Label } from "@/components/ui/label";
import { Loader2, ArrowLeft } from "lucide-react";
import { toast } from "sonner";
import { titleName } from "@/lib/format";
import { Turnstile } from "@/components/Turnstile";
import { GoogleButton } from "@/components/GoogleButton";
import { DocSoinsLogo, DOCSOINS_DARK } from "@/components/DocSoinsLogo";
import { MfaChallenge } from "@/components/MfaChallenge";
import { AuthTabs, PhoneLoginForm, DisabledReason } from "@/components/PhoneAuth";
import { useConfig } from "@/context/ConfigContext";

const DOT = { "Médecin": "#1F5FD1", "Secrétariat": "#F2A516", Patient: "#0B3A5C", Infirmier: "#0E9F6E", Laboratoire: "#7A4FD6", Pharmacie: "#E0457B", Directeur: "#B45309", Administratrice: "#0891B2", "Secrétariat Atlantique": "#CA8A04", "Médecin Atlantique": "#2563EB" };

const ROUTE_BY_ROLE = { patient: "/patient", doctor: "/medecin", secretary: "/caisse", admin: "/admin", clinic: "/clinique" };

export default function Login() {
  const { login, verifyMfa, loginWithGoogle } = useAuth();
  const [mfaToken, setMfaToken] = useState(null);
  const [captcha, setCaptcha] = useState("");
  const captchaRef = useRef(null);
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [email, setEmail] = useState(params.get("email") || "");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [quick, setQuick] = useState([]);
  const { config } = useConfig();
  const phoneOn = config.phone_signup_enabled !== false;
  const [tab, setTab] = useState(params.get("email") ? "email" : "phone");
  const mode = phoneOn ? tab : "email";
  // Comptes de démonstration : fournis par le serveur uniquement en aperçu (jamais sur docsoins.com).
  useEffect(() => {
    if (!window.location.hostname.endsWith("preview.emergentagent.com")) return;
    api.get("/config/demo").then(({ data }) => setQuick(data.enabled ? data.accounts : [])).catch(() => {});
  }, []);

  const run = async (fn) => {
    setError("");
    setLoading(true);
    try {
      const u = await fn();
      if (u.mfa_required) { setMfaToken(u.mfa_token); return; }
      setMfaToken(null);
      toast.success(u.reactivated ? "Votre compte est réactivé. Bienvenue !" : `Bienvenue, ${titleName(u.name)}`);
      navigate(ROUTE_BY_ROLE[u.role] || "/");
    } catch (e) {
      setError(formatApiErrorDetail(e.response?.data?.detail) || e.message);
    } finally {
      setLoading(false);
    }
  };

  const doLogin = async (em, pw) => {
    if (!captcha) { setError("Veuillez valider la vérification anti-bot"); return; }
    await run(() => login(em, pw, captcha));
    captchaRef.current?.reset();
  };

  return (
    <div className="min-h-screen grid lg:grid-cols-2">
      <div className="hidden lg:flex flex-col justify-between bg-[#0B3A5C] text-white p-12 relative overflow-hidden">
        <div className="gn-flag-bar absolute top-0 left-0 right-0" />
        <Link to="/" className="flex items-center relative z-10">
          <DocSoinsLogo size={36} {...DOCSOINS_DARK} testId="login-logo-img" />
        </Link>
        <div className="relative z-10">
          <h2 className="font-heading text-4xl font-extrabold leading-tight">La santé de la Guinée, entre de bonnes mains.</h2>
          <p className="mt-4 text-white/80 max-w-md text-sm md:text-base leading-relaxed" data-testid="login-tagline-desktop">Prenez rendez-vous avec un médecin en quelques minutes. Vos données de santé sont chiffrées et protégées.</p>
        </div>
        <div className="text-white/50 text-sm relative z-10">© DocSoins</div>
      </div>

      <div className="flex items-center justify-center p-6 sm:p-12 min-w-0">
        <div className="w-full max-w-sm min-w-0">
          <Link to="/" className="inline-flex items-center gap-1 min-h-[44px] text-sm text-[#5B6B7A] mb-4 hover:text-[#1F5FD1]">
            <ArrowLeft className="w-4 h-4" /> Accueil
          </Link>
          <div className="mb-6 lg:hidden">
            <div className="flex items-center">
              <DocSoinsLogo size={32} testId="login-logo-mobile" />
            </div>
            <p className="mt-2 text-gray-600 text-sm md:text-base leading-relaxed" data-testid="login-tagline">Prenez rendez-vous avec un médecin en quelques minutes. Vos données de santé sont chiffrées et protégées.</p>
          </div>
          <h1 className="font-heading text-2xl sm:text-3xl font-bold text-[#0B3A5C]">Connexion</h1>
          <p className="text-[#5B6B7A] mt-1 mb-6 text-sm">Accédez à votre espace sécurisé</p>

          {mfaToken ? (
            <MfaChallenge loading={loading} error={error} onVerify={(code, trust) => run(() => verifyMfa(mfaToken, code, trust))}
              onCancel={() => { setMfaToken(null); setError(""); }} />
          ) : <>{phoneOn && <AuthTabs tab={mode} setTab={(t) => { setTab(t); setError(""); }} />}{mode === "phone" ? <PhoneLoginForm run={run} loading={loading} error={error} /> : (
          <form onSubmit={(e) => { e.preventDefault(); doLogin(email, password); }} className="space-y-4">
            <div>
              <Label htmlFor="email">E-mail</Label>
              <Input id="email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="vous@exemple.com" required data-testid="login-email-input" />
            </div>
            <div>
              <div className="flex items-center justify-between">
                <Label htmlFor="password">Mot de passe</Label>
                <Link to="/forgot-password" className="text-xs text-[#1F5FD1] hover:underline" data-testid="forgot-password-link">Mot de passe oublié ?</Link>
              </div>
              <PasswordInput id="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="••••••••" required data-testid="login-password-input" />
            </div>
            <Turnstile ref={captchaRef} onToken={setCaptcha} testId="login-turnstile" />
            {error && <p className="text-sm text-[#C92A2A]" data-testid="login-error">{error}</p>}
            <Button type="submit" className="w-full h-12 sm:h-12 rounded-xl bg-[#1F5FD1] hover:bg-[#174BB0] text-[15px] font-semibold" disabled={loading || !captcha || !email || !password} data-testid="login-submit-btn">
              {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : "Se connecter"}
            </Button>
            <DisabledReason testId="login-disabled-reason" text={loading ? "" : !email ? "Saisissez votre e-mail" : !password ? "Saisissez votre mot de passe" : !captcha ? "Vérification en cours…" : ""} />
          </form>
          )}</>}

          {!mfaToken && <>
          <GoogleButton onCredential={(c) => run(() => loginWithGoogle(c))} />

          <p className="text-center text-sm text-[#5B6B7A] mt-4">
            Pas de compte ? <Link to="/register" className="text-[#1F5FD1] font-medium hover:underline" data-testid="goto-register-link">Créer un compte</Link>
            <br />Vous êtes médecin ? <Link to="/inscription-pro" className="text-[#1F5FD1] font-medium hover:underline" data-testid="goto-pro-register-link">Inscription professionnelle</Link>
          </p>

          {quick.length > 0 && <div className="mt-8" data-testid="quick-login-block">
            <div className="text-xs text-[#5B6B7A] mb-2 text-center">Connexion rapide (démo, aperçu uniquement)</div>
            <div className="grid grid-cols-2 min-[400px]:grid-cols-3 gap-2">
              {quick.map((q) => (
                <Button key={q.label} type="button" variant="outline" size="sm" disabled={loading}
                  onClick={() => run(() => login(q.email, q.password, ""))}
                  data-testid={`quick-login-${q.label.toLowerCase()}`}
                  className="justify-start border-[#CBD5E1] text-[#0B3A5C] font-medium">
                  <span className="w-2 h-2 rounded-full mr-2" style={{ background: DOT[q.label] }} /> {q.label}
                </Button>
              ))}
            </div>
          </div>}
          </>}
        </div>
      </div>
    </div>
  );
}
