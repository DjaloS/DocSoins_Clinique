import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ArrowLeft, Check, Minus, Loader2, ChevronDown } from "lucide-react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import { formatGNF, dateDMY, trialText } from "@/lib/format";
import { useConfig } from "@/context/ConfigContext";
import { OrangeMoneyLogo, MtnMomoLogo } from "@/components/PaymentLogos";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";

const SOON = "Bientôt";
const PLANS = [
  { id: "INDEPENDANT", desc: "Pour un médecin, un infirmier ou une sage-femme qui exerce seul" },
  { id: "CABINET", desc: "Pour un cabinet avec secrétariat", popular: true },
  { id: "CLINIQUE", desc: "Pour plusieurs praticiens" },
];
const secLine = (p) => (!p ? "" : p.secretariat === "included" ? `Jusqu'à ${p.secretary_seats} secrétaire${p.secretary_seats > 1 ? "s" : ""}` : p.secretariat === "addon" ? `En option (${formatGNF(p.addon_price_gnf)} / mois)` : false);
const aiLine = (p) => (!p ? "" : p.ai_quota > 0 ? `${p.ai_quota} / mois` : false);
// Lignes du comparatif : [libellé, Indépendant, Cabinet, Clinique] (true = incluse, false = non incluse, texte = précision).
export const rows = (P) => [
  ["Praticiens", ...["INDEPENDANT", "CABINET", "CLINIQUE"].map((k) => (P[k] ? (P[k].practitioners > 1 ? `Jusqu'à ${P[k].practitioners}` : "1") : ""))], ["Fiche dans l'annuaire", true, true, true], ["Agenda et rendez-vous en ligne 24 h/24", true, true, true],
  ["Rappels par e-mail", true, true, true], ["Dossier patient", true, true, true], ["Ordonnances et comptes rendus signés avec QR code", true, true, true],
  ["Quantité en boîtes et base médicaments", true, true, true], ["Dictée vocale", true, true, true], ["Caisse (espèces)", true, true, true],
  ["Statistiques", "Simples", "Détaillées et export", "Détaillées et export"], ["Secrétariat", secLine(P.INDEPENDANT), secLine(P.CABINET), secLine(P.CLINIQUE)],
  ["Modèles d'ordonnances et de comptes rendus", false, true, true], ["Assistant de rédaction des comptes rendus", aiLine(P.INDEPENDANT), aiLine(P.CABINET), aiLine(P.CLINIQUE)],
  ["Fonctionne sans connexion puis se synchronise", false, true, true], ["Caisse multi-postes et clôture journalière", false, false, true],
  ["Tableau de bord de l'établissement", false, false, true], ["Groupe Clinique : visites, laboratoire, soins, pharmacie, facturation", ...["INDEPENDANT", "CABINET", "CLINIQUE"].map((k) => !!P[k]?.clinic_access)], ["Assistance", "Par e-mail", "Prioritaire", "Accompagnement à la mise en place"],
  ["Rappels SMS et WhatsApp", SOON, SOON, SOON], ["Paiement mobile des patients", SOON, SOON, SOON],
];
export const feats = (id, P) => {
  const p = P[id] || {};
  const sec = secLine(p) ? [`Secrétariat : ${secLine(p).charAt(0).toLowerCase()}${secLine(p).slice(1)}`, true] : ["Secrétariat", false];
  const ai = p.ai_quota > 0 ? [`Assistant de rédaction des comptes rendus (${p.ai_quota} / mois)`, true] : ["Assistant de rédaction des comptes rendus", false];
  if (id === "INDEPENDANT") return [["1 praticien", true], ["Agenda, dossier patient et rappels par e-mail", true], ["Ordonnances et comptes rendus signés avec QR code", true],
    ["Quantité en boîtes, base médicaments et dictée vocale", true], ["Caisse (espèces) et statistiques simples", true], sec, ai, ["Assistance par e-mail", true]];
  if (id === "CABINET") return [["Tout Praticien Indépendant", true], sec, ["Modèles d'ordonnances et de comptes rendus", true], ai,
    ["Fonctionne sans connexion puis se synchronise", true], ["Statistiques détaillées et export", true], ["Assistance prioritaire", true]];
  return [["Tout Cabinet & Spécialiste", true], [`Jusqu'à ${p.practitioners} praticiens`, true], sec, ["Caisse multi-postes et clôture de caisse journalière", true],
    ["Tableau de bord de l'établissement", true], ai, ["Accompagnement à la mise en place", true]];
};
export const FAQ = [["Puis-je changer de formule ?", "Oui, à tout moment : la nouvelle formule s'applique dès le paiement."], ["Que se passe-t-il à l'échéance ?", "Vous êtes prévenu avant la date. Sans renouvellement, l'accès passe en lecture seule jusqu'au paiement."],
  ["Mes données sont-elles conservées si j'arrête ?", "Oui. Vos dossiers et documents restent conservés et vous pouvez les récupérer."]];
const card = "bg-white rounded-[14px] border border-[#E2E8F0]";

export const Cell = ({ v }) => (v === true ? <Check className="w-4 h-4 text-[#1F5FD1] mx-auto" aria-label="Incluse" /> : v === false ? <Minus className="w-4 h-4 text-[#9AA8B5] mx-auto" aria-label="Non incluse" />
  : <span className={`text-xs ${v === SOON ? "text-[#9AA8B5]" : "text-[#0B3A5C]"}`}>{v}</span>);

export const NO_PAY = "Le paiement en ligne n'est pas encore disponible. Votre essai continue. L'équipe DocSoins peut activer votre formule.";
export const METHOD_NAMES = { ORANGE_MONEY: "Orange Money", MTN_MOMO: "MTN MoMo" };
export const METHOD_LOGOS = { ORANGE_MONEY: OrangeMoneyLogo, MTN_MOMO: MtnMomoLogo };
const FAIL_TEXT = { FAILED: "Paiement refusé", CANCELLED: "Paiement annulé", TIMEOUT: "Délai dépassé" };
// +224 6XX XX XX XX
export const localDigits = (v) => { let d = String(v || "").replace(/\D/g, ""); if (d.startsWith("00224")) d = d.slice(5); else if (d.startsWith("224")) d = d.slice(3); return d.slice(0, 9); };
export const fmtPhone = (v) => { const d = localDigits(v); return d ? `+224 ${[d.slice(0, 3), d.slice(3, 5), d.slice(5, 7), d.slice(7, 9)].filter(Boolean).join(" ")}` : ""; };
export const validPhone = (v) => /^6\d{8}$/.test(localDigits(v));
const newExpiry = (sub, months) => {
  const cur = sub?.expires_at ? new Date(sub.expires_at) : null;
  const start = cur && sub.active && sub.status === "ACTIVE" && cur > new Date() ? cur : new Date();
  return new Date(start.getTime() + months * 30 * 86400000).toISOString();
};

export const Waiting = ({ pay, onRetry, onDone }) => {
  const [st, setSt] = useState({ status: "PENDING" });
  const [left, setLeft] = useState(120);
  const check = async () => { try { const { data } = await api.get(`/v1/subscriptions/status/${pay.reference}`); setSt(data); return data.status; } catch { return "PENDING"; } };
  useEffect(() => {
    let stop = false;
    const tick = async () => { const s = await check(); if (!stop && s === "PENDING") setTimeout(tick, 4000); };
    tick();
    const t = setInterval(() => setLeft((x) => Math.max(0, x - 1)), 1000);
    return () => { stop = true; clearInterval(t); };
  }, [pay.reference]); // eslint-disable-line react-hooks/exhaustive-deps
  const Logo = METHOD_LOGOS[pay.method];
  if (st.status === "SUCCESSFUL") return (
    <div className="rounded-xl bg-[#E8EEF9] p-4 text-[#0B3A5C]" data-testid="plan-pay-success"><p className="font-heading font-bold">Paiement validé</p>
      <p className="text-sm mt-1">Votre forfait est actif jusqu&apos;au {dateDMY(st.subscription?.expires_at)}.</p>
      <button type="button" onClick={onDone} className="mt-3 w-full min-h-[48px] rounded-xl bg-[#1F5FD1] text-white font-semibold" data-testid="plan-pay-done">Terminer</button></div>);
  if (st.status !== "PENDING") return (
    <div className="rounded-xl bg-[#FDECEA] p-4 text-[#B42318]" data-testid="plan-pay-failed"><p className="font-heading font-bold">{FAIL_TEXT[st.status] || "Paiement non abouti"}</p>
      <p className="text-sm mt-1" data-testid="plan-pay-reason">{st.reason || "Aucun montant n'a été prélevé."}</p>
      <button type="button" onClick={onRetry} className="mt-3 w-full min-h-[48px] rounded-xl bg-[#1F5FD1] text-white font-semibold" data-testid="plan-pay-retry">Réessayer</button></div>);
  return (
    <div className="text-center text-[#0B3A5C] space-y-3" data-testid="plan-pay-waiting">
      {Logo && <span className="inline-flex w-16 h-16 rounded-full bg-[#FFF4DC] items-center justify-center"><Logo className="h-10 w-10" /></span>}
      <p className="font-heading font-bold text-lg">Validez sur votre téléphone</p>
      <p className="text-sm text-[#5B6B7A]">Une demande de {formatGNF(pay.amount_gnf)} a été envoyée au {fmtPhone(pay.phone)}. Saisissez votre code secret {METHOD_NAMES[pay.method]} pour confirmer.</p>
      <p className="font-heading text-3xl font-bold text-[#1F5FD1]" data-testid="plan-pay-countdown">{String(Math.floor(left / 60)).padStart(2, "0")}:{String(left % 60).padStart(2, "0")}</p>
      <button type="button" onClick={check} className="w-full min-h-[48px] rounded-xl border border-[#E2E8F0] font-semibold" data-testid="plan-pay-check"><Loader2 className="w-4 h-4 animate-spin inline mr-2" />Vérifier le paiement</button>
      <button type="button" onClick={onRetry} className="text-sm font-semibold text-[#5B6B7A] min-h-[44px]" data-testid="plan-pay-cancel">Annuler</button>
    </div>);
};

const Recap = ({ plan, onClose, online, methods, onPaid, testMode, defaultPhone, sub }) => {
  const [months, setMonths] = useState(1);
  const [method, setMethod] = useState("");
  const [phone, setPhone] = useState("");
  const [busy, setBusy] = useState(false);
  const [pay, setPay] = useState(null);
  useEffect(() => { if (plan) { setMonths(1); setPay(null); setMethod(methods[0] || ""); setPhone(fmtPhone(defaultPhone) || "+224 "); } }, [plan, methods, defaultPhone]);
  const price = plan?.price_gnf || 0;
  const ok = validPhone(phone);
  const go = async () => {
    setBusy(true);
    try { const { data } = await api.post("/v1/subscriptions/renew", { plan_name: plan.id, months, method, phone: localDigits(phone) }); setPay({ ...data, method, phone }); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
    finally { setBusy(false); }
  };
  return (
    <Dialog open={!!plan} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-h-[92vh] overflow-y-auto" data-testid="plan-recap">
        <DialogHeader><DialogTitle className="font-heading text-[#0B3A5C]">{pay ? "Paiement en cours" : "Renouveler mon forfait"}</DialogTitle><DialogDescription className="sr-only">Paiement du forfait</DialogDescription></DialogHeader>
        {testMode && <p className="-mx-2 rounded-lg bg-[#FFF4DC] px-3 py-2 text-sm font-semibold text-[#0B3A5C]" data-testid="plan-test-banner">Mode test · aucun argent réel n&apos;est débité</p>}
        {pay ? <Waiting pay={pay} onRetry={() => setPay(null)} onDone={() => { onPaid(); onClose(); }} /> : <>
        <div className="rounded-xl border border-[#E2E8F0] p-4" data-testid="plan-recap-plan"><p className="text-xs text-[#5B6B7A]">Formule</p><p className="font-heading font-bold text-[#0B3A5C]">{plan?.name}</p><p className="text-sm text-[#5B6B7A]">{formatGNF(price)} / mois</p></div>
        <p className="text-sm font-semibold text-[#0B3A5C]">Durée</p>
        <div className="grid grid-cols-4 gap-2">{[1, 3, 6, 12].map((m) => <button key={m} type="button" onClick={() => setMonths(m)} className={`min-h-[44px] rounded-xl border text-sm font-semibold ${months === m ? "bg-[#1F5FD1] text-white border-[#1F5FD1]" : "border-[#E2E8F0] text-[#0B3A5C]"}`} data-testid={`plan-months-${m}`}>{m} mois</button>)}</div>
        {online && methods.length > 0 ? <>
          <p className="text-sm font-semibold text-[#0B3A5C]">Payer avec</p>
          <div className="grid grid-cols-2 gap-2">{methods.map((m) => { const L = METHOD_LOGOS[m]; return <button key={m} type="button" onClick={() => setMethod(m)} className={`min-h-[56px] rounded-xl border px-3 text-sm font-semibold text-[#0B3A5C] inline-flex items-center gap-2 ${method === m ? "border-2 border-[#1F5FD1] bg-[#F5F8FE]" : "border-[#E2E8F0]"}`} data-testid={`plan-method-${m}`}><L className="h-8 w-8 shrink-0" />{METHOD_NAMES[m]}</button>; })}</div>
          <label className="block text-sm font-semibold text-[#0B3A5C]">Numéro {METHOD_NAMES[method]}
            <input value={phone} onChange={(e) => setPhone(fmtPhone(e.target.value) || "+224 ")} inputMode="tel" placeholder="+224 6XX XX XX XX" className={`mt-1 w-full h-12 rounded-xl border px-3 text-base ${phone && !ok ? "border-[#B42318]" : "border-[#E2E8F0]"}`} data-testid="plan-phone" /></label>
          <dl className="rounded-xl border border-[#E2E8F0] p-4 text-sm text-[#0B3A5C] space-y-2" data-testid="plan-recap-lines">
            <div className="flex justify-between"><dt>{months} mois × {formatGNF(price).replace(/\s*GNF$/, "")}</dt><dd>{formatGNF(price * months)}</dd></div>
            <div className="flex justify-between"><dt>Actif jusqu&apos;au</dt><dd data-testid="plan-recap-until">{dateDMY(newExpiry(sub, months))}</dd></div>
            <div className="flex justify-between border-t border-dashed border-[#E2E8F0] pt-2 font-heading font-bold text-base"><dt>Total</dt><dd data-testid="plan-recap-amount">{formatGNF(price * months)}</dd></div>
          </dl>
          <button type="button" onClick={go} disabled={busy || !method || !ok} className="min-h-[48px] rounded-xl bg-[#1F5FD1] text-white font-semibold inline-flex items-center justify-center gap-2 disabled:opacity-50" data-testid="plan-pay">{busy && <Loader2 className="w-4 h-4 animate-spin" />}Payer {formatGNF(price * months)}</button>
          {!ok && <p className="text-sm text-[#B42318] -mt-1" data-testid="plan-phone-error">Saisissez un numéro {METHOD_NAMES[method]} valide</p>}
        </> : <div className="rounded-xl bg-[#E8EEF9] p-4 text-sm text-[#0B3A5C]" data-testid="plan-offline-pay">
            <p className="font-semibold">Paiement par Orange Money ou en espèces auprès de DocSoins : contactez-nous.</p>
            <p className="mt-1 text-[#5B6B7A]">Votre forfait est activé dès réception du paiement et vous recevez un reçu par e-mail.</p>
            <a href={`mailto:contact@docsoins.com?subject=${encodeURIComponent(`Abonnement ${plan?.name || ""}, ${months} mois`)}`} className="mt-3 min-h-[44px] px-4 rounded-xl bg-[#1F5FD1] text-white font-semibold inline-flex items-center" data-testid="plan-contact">Contacter DocSoins</a>
          </div>}</>}
      </DialogContent>
    </Dialog>
  );
};

// « Mon forfait » dans l'espace médecin.
export const PlanPage = ({ onBack }) => {
  const { config } = useConfig();
  const [state, setState] = useState(null);
  const [prices, setPrices] = useState({});
  const [online, setOnline] = useState(false);
  const [subMethods, setSubMethods] = useState([]);
  const [testMode, setTestMode] = useState(false);
  const [payOn, setPayOn] = useState(false);
  const [chosen, setChosen] = useState(null);
  const [params, setParams] = useSearchParams();
  const load = () => api.get("/v1/subscriptions/me").then(({ data }) => setState(data)).catch(() => setState({}));
  useEffect(() => {
    api.get("/v1/subscriptions/plans").then(({ data }) => { setPrices(Object.fromEntries(data.items.map((p) => [p.id, p]))); setOnline(!!data.online_payment); setSubMethods(data.methods || []); setTestMode(!!data.test_mode); setPayOn(!!data.payments_enabled); }).catch(() => {});
    const ref = params.get("ref");
    if (!ref) { load(); return; }
    api.post(`/v1/subscriptions/confirm/${ref}`).then(() => toast.success("Paiement confirmé : votre forfait est actif"))
      .catch((e) => toast.error(formatApiErrorDetail(e.response?.data?.detail))).finally(() => { setParams({ v: "forfait" }, { replace: true }); load(); });
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const sub = state?.subscription;
  const methods = subMethods.map((k) => METHOD_NAMES[k]);
  const plan = (id) => ({ id, ...prices[id] });
  return (
    <div className="space-y-6" data-testid="plan-page">
      <button type="button" onClick={onBack} className="hidden md:inline-flex items-center gap-1.5 min-h-[44px] text-sm font-semibold text-[#1F5FD1]" data-testid="plan-back"><ArrowLeft className="w-4 h-4" />Retour à Mon cabinet</button>
      <h1 className="font-heading text-2xl font-bold text-[#0B3A5C]">Mon forfait</h1>
      <p className="text-sm text-[#5B6B7A] -mt-4" data-testid="plan-trial-info">Chaque nouveau médecin profite d&apos;un essai gratuit de {trialText(config.trial_days || 60)}, sans engagement.</p>
      {sub && <div className={`${card} p-5 flex flex-wrap items-center gap-4`} data-testid="plan-current">
        <div className="flex-1 min-w-[200px]"><p className="font-heading font-bold text-lg text-[#0B3A5C]">{prices[sub.plan_name]?.name || sub.plan_name}</p>
          <p className="text-sm text-[#5B6B7A]" data-testid="plan-current-status">{sub.plan_name === "ESSAI" ? (sub.active ? "Essai gratuit jusqu'au " : "Essai gratuit terminé le ") : sub.active ? "Active jusqu'au " : "Expirée depuis le "}{dateDMY(sub.expires_at)}</p>
          <p className="text-xs text-[#5B6B7A] mt-1">{feats(sub.plan_name, prices).filter((f) => f[1]).slice(0, 3).map((f) => f[0]).join(" · ")}</p></div>
        {state.can_pay && payOn && <div className="flex flex-wrap gap-2">
          <button type="button" onClick={() => setChosen(plan(sub.plan_name))} className="min-h-[44px] px-5 rounded-xl bg-[#1F5FD1] text-white text-sm font-semibold" data-testid="plan-renew">Renouveler</button>
          <a href="#formules" className="min-h-[44px] px-5 rounded-xl border border-[#E2E8F0] text-sm font-semibold text-[#0B3A5C] inline-flex items-center" data-testid="plan-change">Changer de formule</a></div>}
      </div>}
      <div id="formules" className="grid md:grid-cols-3 gap-4 scroll-mt-6">
        {PLANS.map((p) => <div key={p.id} className={`${card} p-5 flex flex-col relative ${p.popular ? "border-2 border-[#1F5FD1]" : ""}`} data-testid={`plan-card-${p.id}`}>
          {p.popular && <span className="absolute -top-3 left-5 text-xs font-bold rounded-full bg-[#F2A516] text-[#0B3A5C] px-3 py-1">Le plus choisi</span>}
          <p className="font-heading font-bold text-[#0B3A5C]">{prices[p.id]?.name}</p>
          <p className="text-sm text-[#5B6B7A] mt-1">{prices[p.id]?.description || p.desc}</p>
          <p className="font-heading text-2xl font-bold text-[#0B3A5C] mt-4" data-testid={`plan-price-${p.id}`}>{formatGNF(prices[p.id]?.price_gnf || 0)}<span className="text-sm font-medium text-[#5B6B7A]"> / mois</span></p>
          <ul className="mt-4 space-y-2 flex-1">{feats(p.id, prices).map(([f, ok]) => <li key={f} className={`flex gap-2 text-sm ${ok ? "text-[#0B3A5C]" : "text-[#9AA8B5]"}`}>{ok ? <Check className="w-4 h-4 text-[#1F5FD1] shrink-0 mt-0.5" /> : <Minus className="w-4 h-4 shrink-0 mt-0.5" />}{f}</li>)}</ul>
          {state?.can_pay && payOn && <button type="button" onClick={() => setChosen(plan(p.id))} className={`mt-5 min-h-[48px] rounded-xl font-semibold ${p.popular ? "bg-[#1F5FD1] text-white" : "border border-[#1F5FD1] text-[#1F5FD1]"}`} data-testid={`plan-subscribe-${p.id}`}>S&apos;abonner</button>}
        </div>)}
      </div>
      <p className="text-sm text-[#5B6B7A]" data-testid="plan-pay-methods">{!payOn ? NO_PAY : methods.length && online ? `Paiement par ${methods.join(" ou ")}.` : "Paiement par Orange Money ou en espèces auprès de DocSoins : contactez-nous (contact@docsoins.com)."}</p>
      <details className={`${card} p-4`} open={typeof window !== "undefined" && window.innerWidth >= 768} data-testid="plan-compare">
        <summary className="font-heading font-semibold text-[#0B3A5C] min-h-[44px] flex items-center justify-between cursor-pointer">Comparer les formules<ChevronDown className="w-4 h-4" /></summary>
        <div className="overflow-x-auto mt-2"><table className="w-full text-sm min-w-[560px]"><thead><tr className="text-left"><th className="py-2 pr-3 font-medium text-[#5B6B7A]">Option</th>{PLANS.map((p) => <th key={p.id} className="text-center font-heading text-[#0B3A5C] px-2">{prices[p.id]?.name}</th>)}</tr></thead>
          <tbody>{rows(prices).map((r) => <tr key={r[0]} className="border-t border-[#F1F4F8]"><td className={`py-2 pr-3 ${r[1] === SOON ? "text-[#9AA8B5]" : "text-[#0B3A5C]"}`}>{r[0]}</td>{r.slice(1).map((v, i) => <td key={i} className="text-center px-2"><Cell v={v} /></td>)}</tr>)}</tbody></table></div>
      </details>
      <section className={`${card} p-4`} data-testid="plan-faq"><h2 className="font-heading font-semibold text-[#0B3A5C] mb-2">Questions fréquentes</h2>
        {FAQ.map(([q, a]) => <details key={q} className="border-t border-[#F1F4F8]"><summary className="min-h-[48px] flex items-center cursor-pointer text-sm font-semibold text-[#0B3A5C]">{q}</summary><p className="text-sm text-[#5B6B7A] pb-3">{a}</p></details>)}
      </section>
      <Recap plan={chosen} online={online} methods={subMethods} testMode={testMode} defaultPhone={state?.phone} sub={sub} onPaid={load} onClose={() => setChosen(null)} />
    </div>
  );
};
