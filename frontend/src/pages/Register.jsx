import { useRef, useState } from "react";
import { useNavigate, Link } from "react-router-dom";
import { useAuth } from "@/context/AuthContext";
import { formatApiErrorDetail } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { PasswordInput } from "@/components/PasswordInput";
import { Label } from "@/components/ui/label";
import { PasswordChecklist, passwordOk } from "@/components/PasswordChecklist";
import { BirthDateField } from "@/components/BirthDateField";
import { Loader2, ArrowLeft } from "lucide-react";
import { toast } from "sonner";
import { titleName } from "@/lib/format";
import { Turnstile } from "@/components/Turnstile";
import { GoogleButton } from "@/components/GoogleButton";
import { DocSoinsLogo } from "@/components/DocSoinsLogo";
import { AuthTabs, PhoneRegisterForm, PhoneWelcome, DisabledReason } from "@/components/PhoneAuth";
import { useConfig } from "@/context/ConfigContext";

export default function Register() {
  const { register, loginWithGoogle } = useAuth();
  const { config } = useConfig();
  const phoneOn = config.phone_signup_enabled !== false;
  const [tab, setTab] = useState("phone");
  const mode = phoneOn ? tab : "email";
  const [welcome, setWelcome] = useState(null);
  const [captcha, setCaptcha] = useState("");
  const captchaRef = useRef(null);
  const navigate = useNavigate();
  const [form, setForm] = useState({ name: "", email: "", phone: "", birth_date: "", password: "" });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const upd = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const u = await register({ ...form, turnstile_token: captcha });
      toast.success(`Compte créé. Bienvenue, ${titleName(u.name)}`);
      navigate("/patient");
    } catch (err) {
      setError(formatApiErrorDetail(err.response?.data?.detail) || err.message);
      captchaRef.current?.reset();
    } finally {
      setLoading(false);
    }
  };

  const google = async (credential) => {
    setError("");
    try {
      const u = await loginWithGoogle(credential);
      if (u.mfa_required) { toast.info("Ce compte est protégé : connectez-vous pour saisir votre code."); navigate("/login"); return; }
      toast.success(`Bienvenue, ${titleName(u.name)}`);
      navigate("/patient");
    } catch (err) {
      setError(formatApiErrorDetail(err.response?.data?.detail) || err.message);
    }
  };

  if (welcome) return (
    <div className="min-h-screen flex items-center justify-center p-6 bg-[#FAFBF9]"><div className="w-full max-w-sm"><PhoneWelcome user={welcome.user} enter={welcome.enter} /></div></div>
  );

  return (
    <div className="min-h-screen flex items-center justify-center p-6 bg-[#FAFBF9]">
      <div className="gn-flag-bar absolute top-0 left-0 right-0" />
      <div className="w-full max-w-sm">
        <Link to="/" className="inline-flex items-center gap-1 min-h-[44px] text-sm text-[#5A6E65] mb-4 hover:text-[#0A6E4F]">
          <ArrowLeft className="w-4 h-4" /> Accueil
        </Link>
        <div className="flex items-center mb-6">
          <DocSoinsLogo size={32} testId="register-logo-img" />
        </div>
        <h1 className="font-heading text-2xl sm:text-3xl font-bold text-[#1A2E26]">Créer un compte</h1>
        <p className="text-[#5A6E65] mt-1 mb-6 text-sm">{mode === "phone" ? "Avec votre numéro, sans e-mail" : "Réservez vos rendez-vous en quelques clics"}</p>
        {phoneOn && <AuthTabs tab={mode} setTab={setTab} />}
        {mode === "phone" ? <PhoneRegisterForm onDone={(user, enter) => setWelcome({ user, enter })} /> : (
        <form onSubmit={submit} className="space-y-4">
          <div>
            <Label htmlFor="name">Nom complet</Label>
            <Input id="name" value={form.name} onChange={upd("name")} placeholder="Aboubacar Sylla" required data-testid="register-name-input" />
          </div>
          <div>
            <Label htmlFor="email">E-mail</Label>
            <Input id="email" type="email" value={form.email} onChange={upd("email")} placeholder="vous@exemple.com" required data-testid="register-email-input" />
          </div>
          <div>
            <Label htmlFor="birth_date">Date de naissance</Label>
            <BirthDateField value={form.birth_date} onChange={(v) => setForm((f) => ({ ...f, birth_date: v }))} approx={!!form.birth_date_approx} onApprox={(a) => setForm((f) => ({ ...f, birth_date_approx: a }))} testId="register-birth-input" />
          </div>
          <div>
            <Label htmlFor="phone">Téléphone (Mobile Money)</Label>
            <Input id="phone" value={form.phone} onChange={upd("phone")} placeholder="+224 6XX XX XX XX" data-testid="register-phone-input" />
          </div>
          <div>
            <Label htmlFor="password">Mot de passe</Label>
            <PasswordInput id="password" autoComplete="new-password" value={form.password} onChange={upd("password")} placeholder="8 caractères, majuscule, chiffre, symbole" required data-testid="register-password-input" />
            <PasswordChecklist password={form.password} />
          </div>
          <Turnstile ref={captchaRef} onToken={setCaptcha} testId="register-turnstile" />
          {error && <p className="text-sm text-[#C92A2A]" data-testid="register-error">{error}</p>}
          <Button type="submit" className="w-full bg-[#0A6E4F] hover:bg-[#00432A] h-11" disabled={loading || !captcha || !passwordOk(form.password) || !form.birth_date} data-testid="register-submit-btn">
            {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : "Créer mon compte"}
          </Button>
          <DisabledReason testId="register-disabled-reason" text={loading ? "" : !form.birth_date ? "Saisissez votre date de naissance" : !form.password ? "Saisissez votre mot de passe" : !passwordOk(form.password) ? "Mot de passe trop faible" : !captcha ? "Vérification en cours…" : ""} />
        </form>)}
        <GoogleButton onCredential={google} />
        <p className="text-center text-sm text-[#5A6E65] mt-4">
          Déjà inscrit ? <Link to="/login" className="text-[#0A6E4F] font-medium hover:underline" data-testid="goto-login-link">Se connecter</Link>
        </p>
      </div>
    </div>
  );
}
