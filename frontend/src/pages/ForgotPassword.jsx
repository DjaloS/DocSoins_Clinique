import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { PhoneField } from "@/components/PhoneAuth";
import { useConfig } from "@/context/ConfigContext";
import api, { formatApiErrorDetail } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ArrowLeft, Loader2, MailCheck } from "lucide-react";

export default function ForgotPassword() {
  const [email, setEmail] = useState("");
  const [params] = useSearchParams();
  const { config } = useConfig();
  const phoneOn = config.phone_signup_enabled !== false;
  const [tab, setMode] = useState(params.get("mode") === "phone" ? "phone" : "email");
  const mode = phoneOn ? tab : "email";
  const [phone, setPhone] = useState(""), [country, setCountry] = useState("GN");
  const [noEmail, setNoEmail] = useState(false);
  const [loading, setLoading] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState("");

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      if (mode === "phone") {
        const { data } = await api.post("/auth/phone/forgot", { phone, country });
        if (data.mode === "none") { setNoEmail(true); return; }
      } else await api.post("/auth/forgot-password", { email });
      setSent(true);
    } catch (err) {
      setError(formatApiErrorDetail(err.response?.data?.detail) || err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center p-6 bg-[#FAFBF9]">
      <div className="gn-flag-bar absolute top-0 left-0 right-0" />
      <div className="w-full max-w-sm">
        <Link to="/login" className="inline-flex items-center gap-1 text-sm text-[#5A6E65] mb-6 hover:text-[#0A6E4F]" data-testid="back-to-login-link">
          <ArrowLeft className="w-4 h-4" /> Retour à la connexion
        </Link>
        {sent ? (
          <div className="text-center" data-testid="forgot-sent-message">
            <div className="w-14 h-14 rounded-full bg-[#E6F4EE] flex items-center justify-center mx-auto mb-4">
              <MailCheck className="w-7 h-7 text-[#0A6E4F]" />
            </div>
            <h1 className="font-heading text-2xl font-bold text-[#1A2E26]">Vérifiez vos e-mails</h1>
            <p className="text-[#5A6E65] mt-2 text-sm">Un lien de réinitialisation a été envoyé à l'e-mail de votre compte s'il est enregistré. Le lien expire dans 1 heure.</p>
          </div>
        ) : (
          <>
            <h1 className="font-heading text-3xl font-bold text-[#1A2E26]">Mot de passe oublié</h1>
            {phoneOn && <div className="grid grid-cols-2 gap-1 p-1 rounded-xl bg-[#EEF2F8] my-4">{[["phone", "Téléphone"], ["email", "E-mail"]].map(([k, l]) => (
              <button key={k} type="button" onClick={() => { setMode(k); setNoEmail(false); }} className={`min-h-[44px] rounded-lg text-sm font-semibold ${mode === k ? "bg-white text-[#0B3A5C] shadow-sm" : "text-[#5F7085]"}`} data-testid={`forgot-tab-${k}`}>{l}</button>))}</div>}
            {noEmail && <p className="rounded-xl bg-[#FFF4DC] p-3 text-sm text-[#0B3A5C] mb-4" data-testid="forgot-no-email">Sans e-mail, nous ne pouvons pas vous envoyer de lien. Demandez la réinitialisation au secrétariat de votre médecin, ou écrivez à contact@docsoins.com.</p>}
            <p className="text-[#5A6E65] mb-6 text-sm">{mode === "phone" ? "Entrez le numéro de votre compte." : "Entrez votre e-mail pour recevoir un lien de réinitialisation."}</p>
            <form onSubmit={submit} className="space-y-4">
              {mode === "phone" ? <PhoneField value={phone} country={country} onChange={setPhone} onCountry={setCountry} testId="forgot-phone" /> : <div>
                <Label htmlFor="email">E-mail</Label>
                <Input id="email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required data-testid="forgot-email-input" />
              </div>}
              {error && <p className="text-sm text-[#C92A2A]">{error}</p>}
              <Button type="submit" className="w-full bg-[#0A6E4F] hover:bg-[#00432A] h-11" disabled={loading} data-testid="forgot-submit-btn">
                {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : "Envoyer le lien"}
              </Button>
            </form>
          </>
        )}
      </div>
    </div>
  );
}
