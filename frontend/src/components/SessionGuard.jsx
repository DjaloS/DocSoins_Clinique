import { useEffect, useRef, useState } from "react";
import { Loader2 } from "lucide-react";
import { parsePhoneNumberFromString } from "libphonenumber-js";
import api, { formatApiErrorDetail } from "@/lib/api";
import { onSession, refreshSession, markExpired, relogged, state } from "@/lib/session";
import { useAuth } from "@/context/AuthContext";
import { PasswordInput } from "@/components/PasswordInput";
import { Turnstile } from "@/components/Turnstile";
import { MfaChallenge } from "@/components/MfaChallenge";

const ACTIVE_MS = 10 * 60 * 1000;
const WARN_MS = 5 * 60 * 1000;
const input = "w-full h-12 px-3 rounded-xl border border-[#E2E8F0] bg-white text-[15px] text-[#0B3A5C] outline-none focus:border-[#1F5FD1]";
const primary = "w-full min-h-[48px] rounded-xl bg-[#1F5FD1] hover:bg-[#174BB0] text-white font-semibold disabled:opacity-60 flex items-center justify-center";

const Sheet = ({ children, testId }) => (
  <div className="fixed inset-0 z-[200] bg-[#0B3A5C]/45 flex items-end sm:items-center justify-center sm:p-6" role="dialog" aria-modal="true" data-testid={testId}>
    <div className="w-full sm:max-w-md bg-white rounded-t-3xl sm:rounded-2xl shadow-2xl p-6 pb-[calc(1.5rem+env(safe-area-inset-bottom))] sm:pb-6 max-h-[92vh] overflow-y-auto">{children}</div>
  </div>
);

const idOf = (u) => (u.has_email && u.email) || u.login_phone || u.phone || u.email || "";

const ReloginForm = ({ user }) => {
  const { verifyMfa } = useAuth();
  const [ident, setIdent] = useState(idOf(user));
  const [password, setPassword] = useState("");
  const [captcha, setCaptcha] = useState("");
  const [mfa, setMfa] = useState(null);
  const [busy, setBusy] = useState(false), [error, setError] = useState("");
  const ref = useRef(null);
  // Comptes de démonstration (aperçu seulement) : le serveur ne demande pas la vérification anti-robot.
  const [demo, setDemo] = useState(false);
  useEffect(() => {
    if (window.location.hostname.endsWith("preview.emergentagent.com")) api.get("/config/demo").then(({ data }) => setDemo(data.accounts.some((a) => a.email === user.email))).catch(() => {});
  }, [user.email]);
  const done = (data) => {
    if (data.id && data.id !== user.id) { window.location.reload(); return; }
    relogged(); refreshSession(api, true);
  };
  const run = async (fn) => {
    setBusy(true); setError("");
    try { const data = await fn(); if (data.mfa_required) setMfa(data.mfa_token); else done(data); }
    catch (e) { setError(formatApiErrorDetail(e.response?.data?.detail)); ref.current?.reset(); }
    finally { setBusy(false); }
  };
  const submit = (e) => {
    e.preventDefault();
    run(async () => {
      if (ident.includes("@")) return (await api.post("/auth/login", { email: ident.trim(), password, turnstile_token: captcha })).data;
      const p = parsePhoneNumberFromString(ident, "GN");
      return (await api.post("/auth/phone/login", { phone: p ? p.nationalNumber : ident, country: p?.country || "GN", password, turnstile_token: captcha })).data;
    });
  };
  if (mfa) return <MfaChallenge loading={busy} error={error} onVerify={(code, trust) => run(() => verifyMfa(mfa, code, trust))} onCancel={() => { setMfa(null); setError(""); }} />;
  const reason = !ident.trim() ? (ident.includes("@") ? "Saisissez votre e-mail" : "Saisissez votre e-mail ou votre numéro") : !password ? "Saisissez votre mot de passe" : !captcha && !demo ? "Vérification en cours…" : "";
  return (
    <form onSubmit={submit} className="space-y-3" data-testid="relogin-form">
      <input className={input} value={ident} onChange={(e) => setIdent(e.target.value)} autoComplete="username" aria-label="E-mail ou téléphone" data-testid="relogin-identifier" />
      <PasswordInput plain className={input} autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Mot de passe" autoFocus data-testid="relogin-password" />
      <Turnstile ref={ref} onToken={setCaptcha} testId="relogin-turnstile" />
      {error && <p className="text-sm text-[#C92A2A]" data-testid="relogin-error">{error}</p>}
      <button type="submit" disabled={busy || !!reason} className={primary} data-testid="relogin-submit">{busy ? <Loader2 className="w-4 h-4 animate-spin" /> : "Me reconnecter"}</button>
      {reason && !busy && <p className="text-xs text-[#5F7085] text-center" data-testid="relogin-disabled-reason">{reason}</p>}
    </form>
  );
};

// Prolonge la session pendant l'activité, prévient 5 min avant la fin, et ouvre la reconnexion sans quitter la page.
export const SessionGuard = ({ user }) => {
  const [s, setS] = useState({ ...state });
  const [warn, setWarn] = useState(false);
  const last = useRef({ act: Date.now(), refresh: Date.now() });
  useEffect(() => onSession(setS), []);
  useEffect(() => {
    refreshSession(api, true);
    const act = () => { last.current.act = Date.now(); };
    const evs = ["keydown", "pointerdown", "input", "touchstart"];
    evs.forEach((e) => window.addEventListener(e, act, { passive: true }));
    const t = setInterval(() => {
      if (state.expired) return;
      const now = Date.now();
      if (state.expiresAt && now >= state.expiresAt) { setWarn(false); api.post("/auth/logout").catch(() => {}).finally(markExpired); return; }
      if (now - last.current.act < ACTIVE_MS && now - last.current.refresh > ACTIVE_MS) { last.current.refresh = now; refreshSession(api, true); }
      setWarn(!!state.expiresAt && state.expiresAt - now < WARN_MS);
    }, 15000);
    return () => { evs.forEach((e) => window.removeEventListener(e, act)); clearInterval(t); };
  }, []);
  const stay = async () => { last.current.refresh = Date.now(); if (await refreshSession(api, true)) setWarn(false); else markExpired(); };
  if (s.expired) return (
    <Sheet testId="session-expired-dialog">
      <h2 className="font-heading text-xl font-bold text-[#0B3A5C]">Votre session a expiré</h2>
      <p className="text-sm text-[#5F7085] mt-1 mb-4">Reconnectez-vous pour continuer. <strong className="text-[#0B3A5C]">Votre saisie est conservée</strong> et sera enregistrée juste après.</p>
      <ReloginForm user={user} />
    </Sheet>
  );
  if (warn) return (
    <Sheet testId="session-warning-dialog">
      <h2 className="font-heading text-xl font-bold text-[#0B3A5C]">Votre session va expirer. Rester connecté ?</h2>
      <p className="text-sm text-[#5F7085] mt-1 mb-4">Sans action de votre part, vous serez déconnecté dans quelques minutes. Votre saisie est conservée.</p>
      <button type="button" onClick={stay} className={primary} data-testid="session-stay-btn">Rester connecté</button>
    </Sheet>
  );
  return null;
};
