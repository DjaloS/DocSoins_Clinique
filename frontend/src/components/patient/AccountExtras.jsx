import { useState } from "react";
import { toast } from "sonner";
import { Loader2 } from "lucide-react";
import api, { formatApiErrorDetail } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { PasswordInput } from "@/components/PasswordInput";

const input = "w-full h-12 px-3 rounded-xl border border-[#E2E8F0] bg-white text-[15px] text-[#0B3A5C] outline-none focus:border-[#1F5FD1]";
const btn = "w-full min-h-[48px] rounded-xl bg-[#1F5FD1] hover:bg-[#174BB0] text-white font-semibold disabled:opacity-60 flex items-center justify-center";

// Profil : ajouter un e-mail, confirmé par un code à 6 chiffres.
export const AddEmail = () => {
  const { user, setUser } = useAuth();
  const [email, setEmail] = useState(""), [code, setCode] = useState(""), [sent, setSent] = useState(false), [busy, setBusy] = useState(false);
  const run = async (fn) => { setBusy(true); try { await fn(); } catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); } finally { setBusy(false); } };
  if (user?.has_email) return <p className="text-sm text-[#0B3A5C]" data-testid="add-email-done">Votre e-mail : <b>{user.email}</b></p>;
  return (
    <div className="max-w-md space-y-3" data-testid="add-email">
      <p className="text-sm text-[#5F7085]">Il vous permettra de récupérer votre mot de passe si vous l&apos;oubliez, et de recevoir vos rappels.</p>
      <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} disabled={sent} placeholder="vous@exemple.com" className={input} data-testid="add-email-input" />
      {sent && <input value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))} inputMode="numeric" placeholder="Code à 6 chiffres" className={`${input} text-center tracking-[0.4em] font-bold`} data-testid="add-email-code" />}
      {!sent ? <button type="button" disabled={busy || !email.includes("@")} onClick={() => run(async () => { await api.post("/auth/email/add-code", { email }); setSent(true); toast.success(`Code envoyé à ${email}`); })} className={btn} data-testid="add-email-send">{busy ? <Loader2 className="w-4 h-4 animate-spin" /> : "Recevoir un code"}</button>
        : <button type="button" disabled={busy || code.length !== 6} onClick={() => run(async () => { const { data } = await api.post("/auth/email/verify", { code }); setUser(data); toast.success("E-mail ajouté"); })} className={btn} data-testid="add-email-verify">{busy ? <Loader2 className="w-4 h-4 animate-spin" /> : "Valider"}</button>}
      {sent && <button type="button" onClick={() => { setSent(false); setCode(""); }} className="min-h-[44px] text-sm text-[#1F5FD1]" data-testid="add-email-change">Changer d&apos;e-mail</button>}
    </div>
  );
};

// Mot de passe provisoire donné au cabinet : à changer avant de continuer.
export const ForceChangePassword = () => {
  const { setUser } = useAuth();
  const [cur, setCur] = useState(""), [pw, setPw] = useState(""), [pw2, setPw2] = useState(""), [busy, setBusy] = useState(false), [err, setErr] = useState("");
  const submit = async (e) => {
    e.preventDefault(); setErr("");
    if (pw.length < 8 || !/\d/.test(pw)) { setErr("8 caractères minimum, avec au moins un chiffre."); return; }
    if (pw !== pw2) { setErr("Les deux mots de passe ne correspondent pas."); return; }
    setBusy(true);
    try { const { data } = await api.post("/auth/change-password", { current_password: cur, new_password: pw }); setUser(data); toast.success("Mot de passe changé"); }
    catch (e2) { setErr(formatApiErrorDetail(e2.response?.data?.detail)); } finally { setBusy(false); }
  };
  return (
    <div className="min-h-screen flex items-center justify-center p-6 bg-[#FAFBF9]">
      <form onSubmit={submit} className="w-full max-w-sm space-y-3" data-testid="force-change-password">
        <h1 className="font-heading text-2xl font-bold text-[#0B3A5C]">Choisissez votre mot de passe</h1>
        <p className="text-sm text-[#5F7085]">Vous vous êtes connecté avec un mot de passe provisoire. Choisissez-en un nouveau pour continuer.</p>
        <PasswordInput plain className={input} placeholder="Mot de passe provisoire" value={cur} onChange={(e) => setCur(e.target.value)} autoComplete="current-password" data-testid="fcp-current" />
        <PasswordInput plain className={input} placeholder="Nouveau mot de passe" value={pw} onChange={(e) => setPw(e.target.value)} autoComplete="new-password" data-testid="fcp-new" />
        <PasswordInput plain className={input} placeholder="Confirmer le mot de passe" value={pw2} onChange={(e) => setPw2(e.target.value)} autoComplete="new-password" data-testid="fcp-confirm" />
        {err && <p className="text-sm text-[#C92A2A]" data-testid="fcp-error">{err}</p>}
        <button type="submit" disabled={busy || !cur} className={btn} data-testid="fcp-submit">{busy ? <Loader2 className="w-4 h-4 animate-spin" /> : "Enregistrer"}</button>
      </form>
    </div>
  );
};
