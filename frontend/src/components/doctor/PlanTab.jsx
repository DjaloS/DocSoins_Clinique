import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Check, Minus, Loader2, ChevronDown } from "lucide-react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import { formatGNF, dateDMY } from "@/lib/format";
import { feats, rows, FAQ, Cell, METHOD_NAMES, METHOD_LOGOS, NO_PAY, fmtPhone, localDigits, validPhone, Waiting } from "@/components/doctor/PlanPage";

const TRIAL_PLAN = "CABINET";
const ORDER = ["INDEPENDANT", "CABINET", "CLINIQUE"];
const DESC = { INDEPENDANT: "Un médecin, un infirmier ou une sage-femme qui exerce seul", CABINET: "Un cabinet avec secrétariat", CLINIQUE: "Plusieurs praticiens dans un même établissement" };
const card = "bg-white rounded-2xl border border-[#E3E9F0] shadow-[0_1px_2px_rgba(11,58,92,.04),0_6px_18px_rgba(11,58,92,.04)]";
const long = (iso) => new Date(iso).toLocaleDateString("fr-FR", { day: "numeric", month: "long" });
const daysLeft = (iso) => Math.ceil((new Date(iso).setHours(0, 0, 0, 0) - new Date().setHours(0, 0, 0, 0)) / 864e5);
const ends = (iso) => { const n = daysLeft(iso); return n <= 0 ? `aujourd'hui, le ${long(iso)}` : n === 1 ? `demain, le ${long(iso)}` : `dans ${n} jours, le ${long(iso)}`; };

const Banner = ({ sub, P, total, onChoose, onRenew }) => {
  if (!sub) return null;
  const trial = sub.plan_name === "ESSAI";
  const n = daysLeft(sub.expires_at);
  const pct = Math.max(4, Math.min(100, (n / (total || 60)) * 100));
  const name = P[trial ? TRIAL_PLAN : sub.plan_name]?.name || sub.plan_name;
  const btn = "min-h-[44px] px-5 rounded-xl bg-[#F2A516] text-[#0B3A5C] text-sm font-semibold shrink-0";
  return (
    <div className="rounded-2xl bg-[#0B3A5C] text-white px-5 py-4 flex flex-wrap items-center gap-4" data-testid="plan-banner">
      <div className="flex-1 min-w-[240px]">
        {!sub.active ? <>
          <p className="text-sm text-[#C9D9F5]">{trial ? "Votre essai gratuit est terminé" : `Formule ${name}, expirée le ${dateDMY(sub.expires_at)}`}</p>
          <p className="text-xl font-semibold mt-0.5" data-testid="plan-banner-title">Agenda, consultations et ordonnances sont en lecture seule</p>
          <p className="text-[12.5px] text-[#C9D9F5] mt-1">Vos données sont conservées. Choisissez une formule pour tout retrouver.</p>
        </> : trial ? <>
          <p className="text-sm text-[#C9D9F5]">Votre essai gratuit, formule {name}</p>
          <p className="text-xl sm:text-2xl font-semibold mt-0.5" data-testid="plan-banner-title">Il se termine {ends(sub.expires_at)}</p>
          <div className="h-1.5 rounded-full bg-white/20 mt-2.5 max-w-[420px]"><div className="h-full rounded-full bg-[#F2A516]" style={{ width: `${pct}%` }} /></div>
          <p className="text-[12.5px] text-[#C9D9F5] mt-2">{feats(TRIAL_PLAN, P).filter((f) => f[1]).slice(1, 4).map((f) => f[0]).join(", ")}. Choisissez une formule pour continuer sans interruption.</p>
        </> : <>
          <p className="text-sm text-[#C9D9F5]">Formule {name}, payée jusqu&apos;au {dateDMY(sub.expires_at)}</p>
          <p className="text-xl font-semibold mt-0.5" data-testid="plan-banner-title">Encore {n} jour{n > 1 ? "s" : ""}</p>
        </>}
      </div>
      {sub.active && !trial ? <button type="button" onClick={onRenew} className={btn} data-testid="plan-renew">Renouveler</button>
        : <button type="button" onClick={onChoose} className={btn} data-testid="plan-choose">Choisir ma formule</button>}
    </div>
  );
};

const ClinicFields = ({ cl, setCl }) => (
  <div className="grid gap-2 mb-3" data-testid="plan-clinic-fields"><p className="text-[13px] font-semibold">Votre clinique (créée à la souscription, vous en êtes administrateur)</p>
    {[["clinic_name", "Nom de la clinique"], ["clinic_address", "Adresse"], ["clinic_city", "Ville"]].map(([k, l]) => <input key={k} aria-label={l} placeholder={l} value={cl[k]} onChange={(e) => setCl({ ...cl, [k]: e.target.value })} className="w-full min-h-[44px] rounded-xl border-[1.5px] border-[#C4D2E4] px-3.5 text-sm" data-testid={`plan-${k}`} />)}</div>
);

// Essai gratuit Clinique en libre-service : crée la clinique puis ouvre le mode Clinique.
const TrialActivate = ({ days, onCancel, onDone }) => {
  const [cl, setCl] = useState({ clinic_name: "", clinic_address: "", clinic_city: "" });
  const [busy, setBusy] = useState(false);
  const navigate = useNavigate();
  const ok = cl.clinic_name.trim().length >= 2 && cl.clinic_city.trim().length >= 2;
  const go = async () => {
    setBusy(true);
    try {
      const { data } = await api.post("/clinic/trial", { name: cl.clinic_name, address: cl.clinic_address, city: cl.clinic_city });
      toast.success(`Essai Clinique de ${data.days} jours démarré`);
      if (data.clinic_mode) { navigate("/clinique"); return; }
      toast.info("Clinique créée. Le mode Clinique s'ouvrira dès que DocSoins l'aura activé.");
      onDone();
    } catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); } finally { setBusy(false); }
  };
  return <div className={`${card} p-5 text-sm`} data-testid="plan-clinic-trial">
    <p className="font-semibold mb-1">Essai gratuit de la formule Clinique ({trialLabel(days)})</p>
    <p className="text-[12.5px] text-[#5B6E85] mb-3">Sans paiement. Vous devenez directeur de la clinique. Un seul essai par compte ; ensuite, l&apos;équipe DocSoins active votre formule pour garder la même clinique.</p>
    <ClinicFields cl={cl} setCl={setCl} />
    <div className="flex gap-2.5">
      <button type="button" onClick={onCancel} className="min-h-[44px] px-4 rounded-xl border-[1.5px] border-[#C4D2E4] text-sm font-semibold" data-testid="plan-trial-cancel">Annuler</button>
      <button type="button" onClick={go} disabled={busy || !ok} className="flex-1 min-h-[44px] rounded-xl bg-[#1F5FD1] text-white text-sm font-semibold inline-flex items-center justify-center gap-2 disabled:opacity-50" data-testid="plan-trial-start">{busy && <Loader2 className="w-4 h-4 animate-spin" />}Démarrer l&apos;essai gratuit</button>
    </div>
  </div>;
};

const trialLabel = (d) => (d % 30 === 0 ? `${d / 30} mois` : `${d} jours`);

const PayPanel = ({ plan, months, methods, online, defaultPhone, onCancel, onPaid, testMode }) => {
  const [method, setMethod] = useState(methods[0] || "");
  const [phone, setPhone] = useState(fmtPhone(defaultPhone) || "+224 ");
  const [busy, setBusy] = useState(false);
  const [pay, setPay] = useState(null);
  const [cl, setCl] = useState({ clinic_name: "", clinic_address: "", clinic_city: "" });
  useEffect(() => { setPay(null); }, [plan.id, months]);
  const total = (plan.price_gnf || 0) * months;
  const ok = validPhone(phone);
  const go = async () => {
    setBusy(true);
    try { const { data } = await api.post("/v1/subscriptions/renew", { plan_name: plan.id, months, method, phone: localDigits(phone), ...(plan.clinic_access ? cl : {}) }); setPay({ ...data, method, phone }); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); } finally { setBusy(false); }
  };
  return (
    <div className={`${card} border-2 !border-[#1F5FD1] p-5 flex flex-wrap gap-5`} data-testid="plan-pay-panel">
      <div className="flex-[1_1_240px]">
        <p className="text-[13px] text-[#5B6E85]">Votre choix</p>
        <p className="font-semibold" data-testid="plan-pay-choice">{plan.name}, {months} mois</p>
        <p className="text-2xl font-semibold mt-1" data-testid="plan-recap-amount">{formatGNF(total)}</p>
        <p className="text-[12.5px] text-[#5B6E85] mt-1">Sans renouvellement automatique. Vous recevez un reçu par e-mail.</p>
        {testMode && <p className="mt-2 rounded-lg bg-[#FFF4DC] px-3 py-1.5 text-[12.5px] font-semibold" data-testid="plan-test-banner">Mode test : aucun argent réel n&apos;est débité</p>}
      </div>
      <div className="flex-[1_1_300px]">
        {pay ? <Waiting pay={pay} onRetry={() => setPay(null)} onDone={onPaid} /> : online && methods.length ? <>
          <div className="flex gap-2 mb-3">{methods.map((m) => { const L = METHOD_LOGOS[m]; return <button key={m} type="button" onClick={() => setMethod(m)} className={`min-h-[44px] px-3 rounded-xl border text-sm font-semibold inline-flex items-center gap-2 ${method === m ? "bg-[#0B3A5C] text-white border-[#0B3A5C]" : "border-[#DCE4EE]"}`} data-testid={`plan-method-${m}`}><L className="h-6 w-6" />{METHOD_NAMES[m]}</button>; })}</div>
          {plan.clinic_access && <ClinicFields cl={cl} setCl={setCl} />}
          <label className="block text-[13px] font-semibold">Numéro qui paie
            <input value={phone} onChange={(e) => setPhone(fmtPhone(e.target.value) || "+224 ")} inputMode="tel" className={`mt-1.5 w-full min-h-[44px] rounded-xl border-[1.5px] px-3.5 text-sm ${phone.length > 6 && !ok ? "border-[#B42318]" : "border-[#C4D2E4]"}`} data-testid="plan-phone" /></label>
          <div className="flex gap-2.5 mt-3">
            <button type="button" onClick={onCancel} className="min-h-[44px] px-4 rounded-xl border-[1.5px] border-[#C4D2E4] text-sm font-semibold" data-testid="plan-pay-cancel">Annuler</button>
            <button type="button" onClick={go} disabled={busy || !method || !ok || (plan.clinic_access && cl.clinic_name.trim().length < 2)} className="flex-1 min-h-[44px] rounded-xl bg-[#1F5FD1] text-white text-sm font-semibold inline-flex items-center justify-center gap-2 disabled:opacity-50" data-testid="plan-pay">{busy && <Loader2 className="w-4 h-4 animate-spin" />}Payer {formatGNF(total)}</button>
          </div>
        </> : <div className="text-sm" data-testid="plan-offline-pay"><p className="font-semibold">Paiement par Orange Money ou en espèces auprès de DocSoins : contactez-nous à contact@docsoins.com.</p>
          <button type="button" onClick={onCancel} className="mt-3 min-h-[44px] px-4 rounded-xl border-[1.5px] border-[#C4D2E4] text-sm font-semibold" data-testid="plan-pay-cancel">Annuler</button></div>}
      </div>
    </div>
  );
};

// Onglet Forfait de Mon cabinet.
export const PlanTab = () => {
  const [state, setState] = useState(null);
  const [P, setP] = useState({});
  const [meta, setMeta] = useState({ online: false, methods: [], test: false, trial: 60 });
  const [trial, setTrial] = useState(false);
  const [months, setMonths] = useState(1);
  const [chosen, setChosen] = useState(null);
  const [params, setParams] = useSearchParams();
  const load = () => api.get("/v1/subscriptions/me").then(({ data }) => setState(data)).catch(() => setState({}));
  useEffect(() => {
    api.get("/v1/subscriptions/plans").then(({ data }) => { setP(Object.fromEntries(data.items.map((p) => [p.id, p]))); setMeta({ online: !!data.online_payment, methods: data.methods || [], test: !!data.test_mode, payOn: !!data.payments_enabled }); }).catch(() => {});
    const ref = params.get("ref");
    if (!ref) { load(); return; }
    api.post(`/v1/subscriptions/confirm/${ref}`).then(() => toast.success("Paiement confirmé : votre forfait est actif"))
      .catch((e) => toast.error(formatApiErrorDetail(e.response?.data?.detail))).finally(() => { setParams({ v: "cabinet", s: "forfait" }, { replace: true }); load(); });
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const sub = state?.subscription;
  const mine = sub ? (sub.plan_name === "ESSAI" ? TRIAL_PLAN : sub.plan_name) : null;
  const order = [mine, ...ORDER.filter((x) => x !== mine)].filter(Boolean);
  const choose = (id) => { setChosen(id); setTimeout(() => document.querySelector("[data-testid=plan-pay-panel],[data-testid=plan-no-pay]")?.scrollIntoView({ behavior: "smooth", block: "nearest" }), 50); };
  const trialOk = !!state?.clinic_trial?.available;
  const freeTrial = (id) => !meta.payOn && id === "CLINIQUE" && trialOk;
  const label = (id, sel, cur) => (freeTrial(id) ? `Essayer ${trialLabel(state.clinic_trial.days)} gratuitement` : sel && meta.payOn ? "Formule choisie"
    : cur ? (meta.payOn ? "Continuer avec cette formule" : sub?.plan_name === "ESSAI" ? "Votre essai continue" : "Votre formule") : "Choisir cette formule");
  return (
    <div className="flex flex-col gap-4 text-[#0B3A5C]" data-testid="plan-page">
      <Banner sub={sub} P={P} onChoose={() => choose(mine || TRIAL_PLAN)} onRenew={() => choose(mine)} />
      <div className="flex flex-wrap items-center gap-3">
        <p className="font-semibold flex-1">Choisissez votre formule</p>
        <div className="flex gap-1.5" data-testid="plan-durations">{[1, 3, 6, 12].map((m) => <button key={m} type="button" onClick={() => setMonths(m)} className={`min-h-[40px] px-3.5 rounded-full border text-[13px] font-semibold ${months === m ? "bg-[#0B3A5C] text-white border-[#0B3A5C]" : "bg-white border-[#DCE4EE]"}`} data-testid={`plan-months-${m}`}>{m} mois</button>)}</div>
      </div>
      <div className="grid md:grid-cols-3 gap-4">
        {ORDER.map((id) => { const p = P[id] || {}; const cur = id === mine; const sel = chosen === id; return (
          <div key={id} style={{ order: typeof window !== "undefined" && window.innerWidth < 768 ? order.indexOf(id) : 0 }} className={`${card} p-5 flex flex-col relative ${cur ? "border-2 !border-[#1F5FD1]" : ""}`} data-testid={`plan-card-${id}`}>
            {cur && <span className="absolute -top-3 left-4 rounded-full bg-[#E8EEF9] text-[#1A52B8] text-[12px] font-semibold px-2.5 py-0.5" data-testid="plan-current-tag">{sub?.plan_name === "ESSAI" ? "Formule de votre essai" : "Votre formule"}</span>}
            <p className="font-semibold text-lg">{p.name}</p>
            <p className="text-[13px] text-[#5B6E85] mt-0.5">{p.description || DESC[id]}</p>
            <p className="text-[26px] font-semibold mt-3" data-testid={`plan-price-${id}`}>{formatGNF(p.price_gnf || 0)}<span className="text-sm font-medium text-[#5B6E85]"> par mois</span></p>
            <p className="text-[12.5px] text-[#5B6E85]" data-testid={`plan-total-${id}`}>{months === 1 ? "Payé chaque mois" : `Soit ${formatGNF((p.price_gnf || 0) * months)} pour ${months} mois`}</p>
            <ul className="mt-3 space-y-2 flex-1">{feats(id, P).slice(0, 6).map(([f, ok]) => <li key={f} className={`flex gap-2 text-[13.5px] ${ok ? "" : "text-[#9AA9BC]"}`}>{ok ? <Check className="w-4 h-4 text-[#1F5FD1] shrink-0 mt-0.5" /> : <Minus className="w-4 h-4 shrink-0 mt-0.5" />}{f}</li>)}</ul>
            {state?.can_pay !== false && <button type="button" onClick={() => (freeTrial(id) ? (setChosen(null), setTrial(true)) : choose(id))}
              className={`mt-4 min-h-[44px] rounded-xl text-sm font-semibold ${freeTrial(id) ? "bg-[#0E6B47] text-white" : (sel || cur) && meta.payOn ? "bg-[#1F5FD1] text-white" : "border-[1.5px] border-[#C4D2E4]"}`} data-testid={`plan-subscribe-${id}`}>
              {label(id, sel, cur)}</button>}
            {id === "CLINIQUE" && meta.payOn && trialOk && <button type="button" onClick={() => { setChosen(null); setTrial(true); }} className="mt-2 min-h-[44px] rounded-xl border-[1.5px] border-[#1F5FD1] text-[#1F5FD1] text-sm font-semibold" data-testid="plan-clinic-trial-btn">Essayer {trialLabel(state.clinic_trial.days)} gratuitement</button>}
          </div>); })}
      </div>
      {trial && <TrialActivate days={state?.clinic_trial?.days || 60} onCancel={() => setTrial(false)} onDone={() => { setTrial(false); load(); }} />}
      {chosen && !meta.payOn && <p className="rounded-xl border border-[#9FD3B8] bg-[#EAF7F0] px-4 py-3 text-sm text-[#0E5A3C]" data-testid="plan-no-pay">{NO_PAY}</p>}
      {chosen && meta.payOn && P[chosen] && <PayPanel plan={{ id: chosen, ...P[chosen] }} months={months} methods={meta.methods} online={meta.online} testMode={meta.test} defaultPhone={state?.phone} onCancel={() => setChosen(null)} onPaid={() => { setChosen(null); load(); }} />}
      <details className={`${card} px-5 py-2`} data-testid="plan-compare">
        <summary className="font-semibold min-h-[44px] flex items-center justify-between cursor-pointer">Comparer les formules en détail<ChevronDown className="w-4 h-4" /></summary>
        <div className="overflow-x-auto mb-3"><table className="w-full text-sm min-w-[560px]"><thead><tr className="text-left"><th className="py-2 pr-3 font-medium text-[#5B6E85]">Option</th>{ORDER.map((id) => <th key={id} className="text-center px-2">{P[id]?.name}</th>)}</tr></thead>
          <tbody>{rows(P).map((r) => <tr key={r[0]} className="border-t border-[#EEF2F6]"><td className="py-2 pr-3">{r[0]}</td>{r.slice(1).map((v, i) => <td key={i} className="text-center px-2"><Cell v={v} /></td>)}</tr>)}</tbody></table></div>
      </details>
      <div className="flex flex-col gap-2" data-testid="plan-faq">{FAQ.map(([q, a]) => <details key={q} className={`${card} px-5 py-1`}><summary className="min-h-[48px] flex items-center justify-between cursor-pointer text-sm font-semibold">{q}<span className="text-[#5B6E85]">+</span></summary><p className="text-sm text-[#5B6E85] pb-3">{a}</p></details>)}</div>
    </div>
  );
};
