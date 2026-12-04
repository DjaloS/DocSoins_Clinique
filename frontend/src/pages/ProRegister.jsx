import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import api, { formatApiErrorDetail } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { PasswordInput } from "@/components/PasswordInput";
import { Label } from "@/components/ui/label";
import { useConfig } from "@/context/ConfigContext";
import { trialText } from "@/lib/format";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { PasswordChecklist, passwordOk } from "@/components/PasswordChecklist";
import { Loader2, ArrowLeft, User, Stethoscope, Building2, Upload } from "lucide-react";
import { Turnstile } from "@/components/Turnstile";
import { DocSoinsLogo } from "@/components/DocSoinsLogo";
import { usePageMeta } from "@/lib/seo";

const EMPTY = { first_name: "", last_name: "", phone: "", email: "", password: "", specialty: "", onmg_number: "", clinic_name: "", city: "Conakry", commune: "", address: "" };

const Section = ({ icon: Icon, title, children }) => (
  <fieldset className="bg-white rounded-2xl border border-[#E2E8F0] p-5 space-y-3">
    <legend className="flex items-center gap-2 font-heading font-semibold text-[#1A2E26] px-1"><Icon className="w-4 h-4 text-[#0A6E4F]" />{title}</legend>
    {children}
  </fieldset>
);

export default function ProRegister() {
  const { setUser } = useAuth();
  const { config } = useConfig();
  const navigate = useNavigate();
  usePageMeta("Inscription médecin | DocSoins", "Médecins en Guinée : créez votre fiche DocSoins, recevez vos rendez-vous en ligne et gérez votre cabinet.");
  const [form, setForm] = useState(EMPTY);
  const [file, setFile] = useState(null);
  const [meta, setMeta] = useState({ specialties: [], districts: [], cities: [] });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [captcha, setCaptcha] = useState("");
  const captchaRef = useRef(null);
  const upd = (k) => (e) => setForm({ ...form, [k]: e.target.value });
  const field = (k, label, props = {}) => {
    const F = props.type === "password" ? PasswordInput : Input;
    return <div><Label>{label}</Label><F value={form[k]} onChange={upd(k)} required data-testid={`pro-${k}`} {...props} /></div>;
  };

  useEffect(() => { api.get("/doctors/meta").then(({ data }) => setMeta(data)); }, []);

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    if (!form.specialty || !form.city || !form.commune.trim()) { setError("Choisissez la spécialité, la ville et le quartier"); return; }
    if (!file) { setError("Le justificatif ONMG / autorisation d'exercer est obligatoire"); return; }
    if (file.size > 10 * 1024 * 1024) { setError("Fichier trop volumineux (10 Mo max)"); return; }
    const fd = new FormData();
    Object.entries(form).forEach(([k, v]) => fd.append(k, v));
    fd.append("license_file", file);
    fd.append("turnstile_token", captcha);
    setLoading(true);
    try {
      const { data } = await api.post("/pro/register", fd, { headers: { "Content-Type": "multipart/form-data" } });
      setUser(data);
      navigate("/medecin");
    } catch (err) { setError(formatApiErrorDetail(err.response?.data?.detail)); captchaRef.current?.reset(); }
    finally { setLoading(false); }
  };

  return (
    <div className="min-h-screen bg-[#F7F9F8] py-10 px-4">
      <form onSubmit={submit} className="max-w-2xl mx-auto space-y-5" data-testid="pro-register-form">
        <Link to="/" className="text-sm text-[#5A6E65] inline-flex items-center gap-1 min-h-[44px]"><ArrowLeft className="w-4 h-4" />Accueil</Link>
        <div className="space-y-3">
          <DocSoinsLogo size={32} testId="pro-register-logo" />
          <div>
            <h1 className="font-heading text-2xl sm:text-3xl font-bold text-[#1A2E26]">Espace professionnel</h1>
            <p className="text-sm text-[#5A6E65]">Inscription médecin. Votre compte sera activé après vérification de votre numéro ONMG.</p>
            <p className="mt-2 inline-block rounded-full bg-[#E8EEF9] text-[#0B3A5C] text-xs font-semibold px-3 py-1.5" data-testid="pro-trial-badge">Essai gratuit de {trialText(config.trial_days || 60)}, sans engagement</p>
          </div>
        </div>
        <Section icon={User} title="1. Informations personnelles">
          <div className="grid sm:grid-cols-2 gap-3">{field("first_name", "Prénom")}{field("last_name", "Nom")}</div>
          <div className="grid sm:grid-cols-2 gap-3">{field("phone", "Téléphone (Orange / MTN)", { placeholder: "+224 6XX XX XX XX" })}{field("email", "E-mail", { type: "email" })}</div>
          {field("password", "Mot de passe", { type: "password", autoComplete: "new-password" })}
          <PasswordChecklist password={form.password} />
        </Section>
        <Section icon={Stethoscope} title="2. Qualifications médicales">
          <div className="grid sm:grid-cols-2 gap-3">
            <div><Label>Spécialité</Label>
              <Select value={form.specialty} onValueChange={(v) => setForm({ ...form, specialty: v })}>
                <SelectTrigger data-testid="pro-specialty"><SelectValue placeholder="Choisir" /></SelectTrigger>
                <SelectContent>{meta.specialties.map((s) => <SelectItem key={s} value={s}>{s}</SelectItem>)}</SelectContent>
              </Select>
            </div>
            <div>{field("onmg_number", "Numéro d'inscription à l'Ordre")}<p className="text-xs text-[#5B6E85] mt-1" data-testid="pro-onmg-hint">Ordre national des médecins de Guinée (ONMG) ou du Sénégal (ONMS). Jamais affiché aux patients.</p></div>
          </div>
          <div>
            <Label>Carte de l'Ordre ou autorisation d'exercer (photo ou PDF, 10 Mo max)</Label>
            <label className="mt-1 flex items-center gap-2 border-2 border-dashed border-[#C8D2CD] rounded-xl p-4 cursor-pointer hover:border-[#0A6E4F] transition-colors">
              <Upload className="w-4 h-4 text-[#0A6E4F]" />
              <span className="text-sm text-[#5A6E65]" data-testid="pro-file-name">{file ? file.name : "Choisir un fichier"}</span>
              <input type="file" accept="image/jpeg,image/png,application/pdf" className="hidden" onChange={(e) => setFile(e.target.files[0] || null)} data-testid="pro-license-file" />
            </label>
          </div>
        </Section>
        <Section icon={Building2} title="3. Le cabinet / la clinique">
          {field("clinic_name", "Nom de la structure", { placeholder: "Clinique Mère et Enfant de Ratoma" })}
          <div className="grid sm:grid-cols-2 gap-3">
            <div><Label>Ville</Label>
              <Select value={form.city} onValueChange={(v) => setForm({ ...form, city: v, commune: "" })}>
                <SelectTrigger data-testid="pro-city"><SelectValue placeholder="Choisir" /></SelectTrigger>
                <SelectContent>{(meta.cities || []).map((c) => <SelectItem key={c} value={c}>{c}</SelectItem>)}</SelectContent>
              </Select>
            </div>
            {form.city === "Conakry" ? <div><Label>Commune ou quartier</Label>
              <Select value={form.commune} onValueChange={(v) => setForm({ ...form, commune: v })}>
                <SelectTrigger data-testid="pro-commune"><SelectValue placeholder="Choisir" /></SelectTrigger>
                <SelectContent>{meta.districts.map((d) => <SelectItem key={d} value={d}>{d}</SelectItem>)}</SelectContent>
              </Select>
            </div> : field("commune", "Quartier", { placeholder: "Ex. Centre-ville" })}
          </div>
          <div className="grid sm:grid-cols-2 gap-3">
            {field("address", "Adresse physique", { placeholder: "Quartier, rue, repère" })}
          </div>
        </Section>
        <Turnstile ref={captchaRef} onToken={setCaptcha} testId="pro-turnstile" />
        {error && <p className="text-sm text-[#C92A2A]" data-testid="pro-error">{error}</p>}
        <Button type="submit" disabled={loading || !captcha || !passwordOk(form.password)} className="w-full h-12 bg-[#0A6E4F] hover:bg-[#00432A]" data-testid="pro-submit">
          {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : "Envoyer mon inscription"}
        </Button>
        <p className="text-sm text-center text-[#5A6E65]">Déjà inscrit ? <Link to="/login" className="text-[#0A6E4F] font-medium">Se connecter</Link></p>
      </form>
    </div>
  );
}
