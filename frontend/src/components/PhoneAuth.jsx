import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { getCountries, getCountryCallingCode, isValidPhoneNumber, AsYouType } from "libphonenumber-js";
import { ChevronDown, Loader2, Check, Search } from "lucide-react";
import api, { formatApiErrorDetail } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { PasswordInput } from "@/components/PasswordInput";
import { Turnstile } from "@/components/Turnstile";
import { titleName } from "@/lib/format";
import "flag-icons/css/flag-icons.min.css";

const TOP = ["GN", "SN", "ML", "CI", "SL", "FR", "BE", "CA", "US"];
const names = new Intl.DisplayNames(["fr"], { type: "region" });
// Drapeau en image SVG (les drapeaux emoji s'affichent en lettres sous Windows).
export const Flag = ({ cc }) => <span className={`fi fi-${cc.toLowerCase()} shrink-0 rounded-[2px] shadow-[0_0_0_1px_rgba(11,58,92,0.12)]`} style={{ width: "1.33em", height: "1em" }} aria-hidden="true" data-testid={`flag-${cc}`} />;
export const DisabledReason = ({ text, testId }) => (text ? <p className="text-xs text-[#5F7085] text-center -mt-2" data-testid={testId}>{text}</p> : null);
const ALL = getCountries().map((cc) => ({ cc, name: names.of(cc) || cc, dial: getCountryCallingCode(cc) })).sort((a, b) => a.name.localeCompare(b.name, "fr"));
const label = "block text-sm font-semibold text-[#0B3A5C] mb-1.5";
const input = "w-full h-12 px-3 rounded-xl border border-[#E2E8F0] bg-white text-[15px] text-[#0B3A5C] outline-none focus:border-[#1F5FD1]";
const primary = "w-full min-h-[48px] rounded-xl bg-[#1F5FD1] hover:bg-[#174BB0] text-white font-semibold disabled:opacity-60 flex items-center justify-center";

export const phoneOk = (num, cc) => { try { return isValidPhoneNumber(num, cc); } catch { return false; } };

// Mise en forme pendant la saisie, y compris un numéro national tapé sans le 0 (« 6 12 34 56 78 »).
const formatTyping = (raw, cc) => {
  const out = new AsYouType(cc).input(raw);
  const digits = raw.replace(/\D/g, "");
  if (raw.trim().startsWith("+") || digits.startsWith("0") || digits.length < 2 || /\s/.test(out.trim())) return out;
  const withZero = new AsYouType(cc).input(`0${digits}`);
  return /^0\d?\s/.test(withZero) ? withZero.replace(/^0/, "") : out;
};

// Indicatif avec drapeau (Guinée par défaut, pays fréquents puis tous les pays avec recherche) + numéro au clavier numérique.
export const PhoneField = ({ value, country, onChange, onCountry, testId = "phone" }) => {
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const box = useRef(null);
  useEffect(() => {
    if (!open) return undefined;
    const off = (e) => { if (box.current && !box.current.contains(e.target)) setOpen(false); };
    const esc = (e) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("mousedown", off); document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("mousedown", off); document.removeEventListener("keydown", esc); };
  }, [open]);
  const list = useMemo(() => {
    const s = q.trim().toLowerCase();
    const f = (c) => !s || c.name.toLowerCase().includes(s) || `+${c.dial}`.includes(s);
    return { top: ALL.filter((c) => TOP.includes(c.cc) && f(c)).sort((a, b) => TOP.indexOf(a.cc) - TOP.indexOf(b.cc)), rest: ALL.filter((c) => !TOP.includes(c.cc) && f(c)) };
  }, [q]);
  const pick = (cc) => { onCountry(cc); setOpen(false); setQ(""); };
  const Row = ({ c }) => (
    <li><button type="button" onClick={() => pick(c.cc)} className={`w-full flex items-center gap-2 min-h-[44px] px-3 text-sm text-left hover:bg-[#F5F8FE] ${c.cc === country ? "bg-[#F5F8FE]" : ""}`} data-testid={`${testId}-country-${c.cc}`}>
      <Flag cc={c.cc} /><span className="flex-1 min-w-0 truncate text-[#0B3A5C]">{c.name}</span><span className="shrink-0 text-[#5F7085]">+{c.dial}</span></button></li>);
  return (
    <div className="relative" ref={box}>
      <div className="flex rounded-xl border border-[#E2E8F0] bg-white focus-within:border-[#1F5FD1]">
        <button type="button" onClick={() => setOpen(!open)} aria-label="Choisir l'indicatif du pays" className="flex items-center gap-1 px-3 min-h-[48px] border-r border-[#E2E8F0] font-semibold text-[#0B3A5C] shrink-0" data-testid={`${testId}-country`}>
          <Flag cc={country} /> +{getCountryCallingCode(country)}<ChevronDown className="w-4 h-4" /></button>
        <input type="tel" inputMode="tel" autoComplete="tel-national" value={value} onChange={(e) => onChange(formatTyping(e.target.value, country))} placeholder={country === "GN" ? "622 12 34 56" : "Numéro"}
          className="flex-1 w-0 min-w-0 px-3 h-12 bg-transparent outline-none text-[15px] text-[#0B3A5C]" data-testid={`${testId}-input`} />
      </div>
      {open && <><div className="sm:hidden fixed inset-0 z-40 bg-black/40" onClick={() => setOpen(false)} data-testid={`${testId}-country-backdrop`} />
      <div className="fixed inset-x-0 bottom-0 z-50 max-h-[80vh] flex flex-col rounded-t-3xl bg-white p-4 pb-[calc(1rem+env(safe-area-inset-bottom))] shadow-2xl sm:absolute sm:inset-x-0 sm:bottom-auto sm:top-full sm:z-30 sm:mt-1 sm:max-h-none sm:rounded-2xl sm:border sm:border-[#E2E8F0] sm:p-2 sm:shadow-lg" role="dialog" aria-label="Choisir l'indicatif du pays" data-testid={`${testId}-country-list`}>
        <div className="sm:hidden flex items-center justify-between mb-2"><p className="font-heading font-bold text-[#0B3A5C]">Indicatif du pays</p>
          <button type="button" onClick={() => setOpen(false)} className="min-h-[44px] px-3 text-sm font-semibold text-[#1F5FD1]" data-testid={`${testId}-country-close`}>Fermer</button></div>
        <label className="flex items-center gap-2 px-3 h-11 rounded-xl border border-[#E2E8F0] mb-1 shrink-0"><Search className="w-4 h-4 text-[#5F7085]" />
          <input ref={(el) => el?.focus({ preventScroll: true })} value={q} onChange={(e) => setQ(e.target.value)} placeholder="Rechercher un pays" className="flex-1 min-w-0 outline-none text-[16px] sm:text-sm" data-testid={`${testId}-country-search`} /></label>
        <ul className="overflow-y-auto min-h-0 flex-1 sm:max-h-64">{list.top.map((c) => <Row key={c.cc} c={c} />)}
          {list.rest.length > 0 && <li className="px-3 pt-2 pb-1 text-[11px] font-bold uppercase tracking-wider text-[#5F7085]">Tous les pays</li>}
          {list.rest.map((c) => <Row key={c.cc} c={c} />)}</ul>
      </div></>}
    </div>
  );
};

export const AuthTabs = ({ tab, setTab }) => (
  <div className="grid grid-cols-2 gap-1 p-1 rounded-xl bg-[#EEF2F8] mb-4" role="tablist" data-testid="auth-tabs">
    {[["phone", "Téléphone"], ["email", "E-mail"]].map(([k, l]) => (
      <button key={k} type="button" role="tab" aria-selected={tab === k} onClick={() => setTab(k)} className={`min-h-[44px] rounded-lg text-sm font-semibold ${tab === k ? "bg-white text-[#0B3A5C] shadow-sm" : "text-[#5F7085]"}`} data-testid={`auth-tab-${k}`}>{l}</button>))}
  </div>
);

export const PhoneLoginForm = ({ run, loading, error }) => {
  const { setUser } = useAuth();
  const [phone, setPhone] = useState(""), [country, setCountry] = useState("GN"), [password, setPassword] = useState("");
  const [captcha, setCaptcha] = useState("");
  const ref = useRef(null);
  const submit = (e) => {
    e.preventDefault();
    run(async () => { const { data } = await api.post("/auth/phone/login", { phone, country, password, turnstile_token: captcha }); if (!data.mfa_required) setUser(data); return data; })
      .finally(() => ref.current?.reset());
  };
  return (
    <form onSubmit={submit} className="space-y-4" data-testid="phone-login-form">
      <div><span className={label}>Numéro de téléphone</span><PhoneField value={phone} country={country} onChange={setPhone} onCountry={setCountry} testId="login-phone" /></div>
      <div><div className="flex items-center justify-between mb-1.5"><span className="text-sm font-semibold text-[#0B3A5C]">Mot de passe</span>
        <Link to="/forgot-password?mode=phone" className="text-xs text-[#1F5FD1] hover:underline min-h-[44px] inline-flex items-center" data-testid="phone-forgot-link">Mot de passe oublié ?</Link></div>
        <PasswordInput plain className={input} autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required data-testid="login-phone-password" /></div>
      <Turnstile ref={ref} onToken={setCaptcha} testId="phone-login-turnstile" />
      {error && <p className="text-sm text-[#C92A2A]" data-testid="phone-login-error">{error}</p>}
      <button type="submit" disabled={loading || !phone || !password || !captcha} className={primary} data-testid="phone-login-submit">{loading ? <Loader2 className="w-4 h-4 animate-spin" /> : "Se connecter"}</button>
      <DisabledReason testId="phone-login-disabled-reason" text={loading ? "" : !phone ? "Saisissez votre numéro" : !password ? "Saisissez votre mot de passe" : !captcha ? "Vérification en cours…" : ""} />
    </form>
  );
};

export const PhoneRegisterForm = ({ onDone }) => {
  const { setUser } = useAuth();
  const [f, setF] = useState({ name: "", phone: "", country: "GN", password: "", confirm: "" });
  const [captcha, setCaptcha] = useState("");
  const [busy, setBusy] = useState(false), [error, setError] = useState("");
  const ref = useRef(null);
  const submit = async (e) => {
    e.preventDefault(); setError("");
    if (!phoneOk(f.phone, f.country)) { setError("Numéro de téléphone invalide pour ce pays"); return; }
    if (f.password.length < 8 || !/\d/.test(f.password)) { setError("Mot de passe : 8 caractères minimum, avec au moins un chiffre."); return; }
    if (f.password !== f.confirm) { setError("Les deux mots de passe ne correspondent pas."); return; }
    setBusy(true);
    try { const { data } = await api.post("/auth/phone/register", { name: f.name, phone: f.phone, country: f.country, password: f.password, turnstile_token: captcha }); onDone(data, () => setUser(data)); }
    catch (err) { setError(formatApiErrorDetail(err.response?.data?.detail)); ref.current?.reset(); } finally { setBusy(false); }
  };
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  return (
    <form onSubmit={submit} className="space-y-4" data-testid="phone-register-form">
      <div><label className={label} htmlFor="pr-name">Prénom et nom</label><input id="pr-name" className={input} value={f.name} onChange={set("name")} required minLength={3} autoComplete="name" data-testid="phone-register-name" /></div>
      <div><span className={label}>Numéro de téléphone</span><PhoneField value={f.phone} country={f.country} onChange={(v) => setF({ ...f, phone: v })} onCountry={(c) => setF({ ...f, country: c, phone: "" })} testId="register-phone" /></div>
      <div><label className={label}>Mot de passe</label><PasswordInput plain className={input} autoComplete="new-password" value={f.password} onChange={set("password")} required data-testid="phone-register-password" />
        <p className="text-xs text-[#5F7085] mt-1">8 caractères minimum, avec un chiffre.</p></div>
      <div><label className={label}>Confirmer le mot de passe</label><PasswordInput plain className={input} autoComplete="new-password" value={f.confirm} onChange={set("confirm")} required data-testid="phone-register-confirm" /></div>
      <Turnstile ref={ref} onToken={setCaptcha} testId="phone-register-turnstile" />
      {error && <p className="text-sm text-[#C92A2A]" data-testid="phone-register-error">{error}{error.includes("déjà un compte") && <> <Link to="/login" className="font-semibold underline">Se connecter</Link></>}</p>}
      <button type="submit" disabled={busy || !f.name.trim() || !f.phone || !f.password || !captcha} className={primary} data-testid="phone-register-submit">{busy ? <Loader2 className="w-4 h-4 animate-spin" /> : "Créer mon compte"}</button>
      <DisabledReason testId="phone-register-disabled-reason" text={busy ? "" : !f.name.trim() ? "Saisissez votre prénom et nom" : !f.phone ? "Saisissez votre numéro" : !f.password ? "Saisissez votre mot de passe" : !captcha ? "Vérification en cours…" : ""} />
    </form>
  );
};

// Écran « Compte créé » : conseil d'ajouter un e-mail.
export const PhoneWelcome = ({ user, enter }) => {
  const navigate = useNavigate();
  const go = (to) => { enter(); navigate(to); };
  return (
    <div className="text-center" data-testid="phone-welcome">
      <span className="mx-auto w-20 h-20 rounded-full bg-[#E8EEF9] flex items-center justify-center"><Check className="w-9 h-9 text-[#1F5FD1]" /></span>
      <h1 className="font-heading text-2xl font-bold text-[#0B3A5C] mt-4" data-testid="phone-welcome-title">Bienvenue {titleName(user.name).split(" ")[0]}</h1>
      <p className="text-sm text-[#5F7085]">Votre compte est créé.</p>
      <div className="mt-5 text-left rounded-2xl bg-[#FFF4DC] p-4 text-sm text-[#0B3A5C]" data-testid="phone-welcome-tip"><b>Conseil : ajoutez un e-mail.</b><br />Il vous permettra de récupérer votre mot de passe si vous l&apos;oubliez, et de recevoir vos rappels.</div>
      <button type="button" onClick={() => go("/patient?tab=email")} className="mt-4 w-full min-h-[48px] rounded-xl border border-[#E2E8F0] bg-white font-semibold text-[#0B3A5C]" data-testid="phone-welcome-add-email">Ajouter un e-mail</button>
      <button type="button" onClick={() => go("/annuaire")} className={`${primary} mt-3`} data-testid="phone-welcome-find">Trouver un médecin</button>
      <button type="button" onClick={() => go("/patient")} className="mt-2 min-h-[44px] text-sm text-[#5F7085]" data-testid="phone-welcome-later">Plus tard</button>
    </div>
  );
};
