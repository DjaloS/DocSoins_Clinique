import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Loader2 } from "lucide-react";
import api, { formatApiErrorDetail } from "@/lib/api";
import { dateDMY, formatGNF, titleName } from "@/lib/format";
import { fr } from "date-fns/locale";
import { Calendar } from "@/components/ui/calendar";

const card = "bg-white rounded-[14px] border border-[#E2E8F0]";
const field = "w-full h-11 rounded-xl border border-[#E2E8F0] bg-white px-3 text-sm";
const btn = "min-h-[44px] px-4 rounded-xl text-sm font-semibold whitespace-nowrap disabled:opacity-50";
export const PLAN_OPTS = [["INDEPENDANT", "Solo"], ["CABINET", "Cabinet"], ["CLINIQUE", "Clinique"]];
const PLAN_LABEL = { ESSAI: "Essai", INDEPENDANT: "Solo", CABINET: "Cabinet", CLINIQUE: "Clinique" };
const STATE_CLS = { TRIAL: "bg-[#E8EEF9] text-[#1F5FD1]", ACTIVE: "bg-[#E6F4EE] text-[#0A6E4F]", EXPIRED: "bg-[#FFF4DC] text-[#8A5A00]",
  SUSPENDED: "bg-[#FDECEA] text-[#B42318]", BLOCKED: "bg-[#FDECEA] text-[#B42318]", DELETION_PENDING: "bg-[#FFF4DC] text-[#8A5A00]" };
export const StateBadge = ({ s, label, testId }) => <span className={`text-xs font-semibold rounded-full px-2.5 py-1 whitespace-nowrap ${STATE_CLS[s] || "bg-[#EEF1F5] text-[#5F7085]"}`} data-testid={testId}>{label}</span>;

// Confirmation : motif, nom du compte retapé, puis code de double authentification (demandé par le serveur).
export const ConfirmAction = ({ open, title, text, name, needReason = true, onClose, onConfirm, children, danger = false, confirmLabel = "Confirmer" }) => {
  const [reason, setReason] = useState(""), [typed, setTyped] = useState(""), [busy, setBusy] = useState(false), [error, setError] = useState("");
  useEffect(() => { if (open) { setReason(""); setTyped(""); setError(""); } }, [open]);
  if (!open) return null;
  const ok = typed.trim().toLowerCase() === (name || "").trim().toLowerCase() && (!needReason || reason.trim());
  const go = async () => {
    setBusy(true); setError("");
    try { await onConfirm({ reason, confirm_name: typed }); onClose(); }
    catch (e) { setError(formatApiErrorDetail(e.response?.data?.detail)); } finally { setBusy(false); }
  };
  return (
    <div className="fixed inset-0 z-[90] bg-black/40 flex items-end sm:items-center justify-center sm:p-4" role="dialog" aria-modal="true" data-testid="admin-confirm-dialog">
      <div className="bg-white w-full sm:max-w-lg rounded-t-3xl sm:rounded-2xl p-5 space-y-3 max-h-[92vh] overflow-y-auto">
        <h3 className="font-heading font-bold text-lg text-[#0B3A5C]">{title}</h3>
        {text && <p className="text-sm text-[#5F7085]">{text}</p>}
        {children}
        {needReason && <label className="block text-sm font-medium text-[#0B3A5C]">Motif (obligatoire)
          <textarea value={reason} onChange={(e) => setReason(e.target.value)} maxLength={300} rows={2} className="mt-1 w-full rounded-xl border border-[#E2E8F0] p-3 text-sm" data-testid="admin-confirm-reason" /></label>}
        <label className="block text-sm font-medium text-[#0B3A5C]">Pour confirmer, tapez <strong>{name}</strong>
          <input value={typed} onChange={(e) => setTyped(e.target.value)} className={`${field} mt-1`} data-testid="admin-confirm-name" /></label>
        <p className="text-xs text-[#5F7085]">Votre code de double authentification vous sera ensuite demandé.</p>
        {error && <p className="text-sm text-[#B42318]" data-testid="admin-confirm-error">{error}</p>}
        <div className="grid grid-cols-2 gap-2">
          <button type="button" onClick={onClose} className={`${btn} border border-[#E2E8F0] text-[#0B3A5C]`} data-testid="admin-confirm-cancel">Annuler</button>
          <button type="button" disabled={!ok || busy} onClick={go} className={`${btn} text-white ${danger ? "bg-[#B42318]" : "bg-[#1F5FD1]"}`} data-testid="admin-confirm-submit">{busy ? <Loader2 className="w-4 h-4 animate-spin mx-auto" /> : confirmLabel}</button>
        </div>
      </div>
    </div>
  );
};

// Rubrique « Compte » : bloquer, débloquer, supprimer définitivement (médecin, secrétaire, patient).
export const AccountActions = ({ acc, onDone }) => {
  const [dlg, setDlg] = useState(null);
  const [appts, setAppts] = useState("keep");
  const run = (path, extra = {}) => async (b) => { const { data } = await api.post(`/admin/accounts/users/${acc.id}/${path}`, { ...b, ...extra }); toast.success("Action enregistrée"); onDone(data); };
  if (acc.protected) return <p className="text-sm text-[#5F7085]" data-testid="account-protected">Compte admin : il ne peut être ni bloqué ni supprimé.</p>;
  const blocked = acc.account_status === "BLOCKED";
  const noDelete = acc.has_medical && acc.role !== "patient";
  return (
    <div className="space-y-2" data-testid="account-actions">
      <p className="text-sm text-[#0B3A5C]">État du compte : <StateBadge s={acc.account_status} label={{ BLOCKED: "Bloqué", DELETION_PENDING: "En cours de suppression" }[acc.account_status] || "Actif"} testId="account-status" />{acc.blocked_reason && <span className="text-[#5F7085]"> · {acc.blocked_reason}</span>}</p>
      <div className="flex flex-wrap gap-2">
        {blocked ? <button type="button" onClick={() => setDlg("unblock")} className={`${btn} bg-[#1F5FD1] text-white`} data-testid="account-unblock">Débloquer</button>
          : <button type="button" onClick={() => setDlg("block")} className={`${btn} border border-[#F3C1BC] text-[#B42318] bg-white`} data-testid="account-block">Bloquer le compte</button>}
        <button type="button" disabled={noDelete || acc.account_status === "DELETION_PENDING"} onClick={() => setDlg("delete")} className={`${btn} border border-[#E2E8F0] text-[#B42318] bg-white`} data-testid="account-delete">Supprimer définitivement</button>
      </div>
      {noDelete && <p className="text-xs text-[#5F7085]" data-testid="account-delete-reason">Ce compte a des dossiers médicaux : bloquez-le plutôt.</p>}
      {acc.has_medical && acc.role === "patient" && <p className="text-xs text-[#5F7085]">Patient avec documents : la suppression suit la règle habituelle (compte désactivé 30 jours, puis supprimé).</p>}
      <ConfirmAction open={dlg === "block"} name={acc.name} title="Bloquer le compte" danger confirmLabel="Bloquer" onClose={() => setDlg(null)} onConfirm={run("block", { appointments: appts })}
        text={`${acc.name} ne pourra plus se connecter (« Votre compte est bloqué. Contactez contact@docsoins.com »).${acc.role === "doctor" ? " Sa fiche disparaît de l'annuaire et ses secrétaires sont aussi bloquées." : ""}`}>
        {acc.role === "doctor" && acc.upcoming_appointments > 0 && <fieldset className="space-y-1" data-testid="block-appts-choice"><legend className="text-sm font-medium text-[#0B3A5C]">{acc.upcoming_appointments} rendez-vous à venir</legend>
          {[["cancel", "Les annuler et prévenir les patients"], ["keep", "Les garder"]].map(([k, l]) => <label key={k} className="flex items-center gap-2 min-h-[40px] text-sm"><input type="radio" checked={appts === k} onChange={() => setAppts(k)} data-testid={`block-appts-${k}`} />{l}</label>)}</fieldset>}
      </ConfirmAction>
      <ConfirmAction open={dlg === "unblock"} name={acc.name} title="Débloquer le compte" needReason={false} onClose={() => setDlg(null)} onConfirm={run("unblock")} />
      <ConfirmAction open={dlg === "delete"} name={acc.name} title="Supprimer définitivement" danger confirmLabel="Supprimer" onClose={() => setDlg(null)} onConfirm={run("delete")}
        text={acc.has_medical ? "Le compte est désactivé 30 jours puis supprimé." : "Le compte et ses données de connexion sont supprimés. Action irréversible."} />
    </div>
  );
};

const isoD = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const addMonths = (iso, n) => { const [y, m, d] = iso.slice(0, 10).split("-").map(Number); const last = new Date(y, m - 1 + n + 1, 0).getDate(); return isoD(new Date(y, m - 1 + n, Math.min(d, last))); };

// Nouvelle date de fin : calendrier (dates passées grisées) et raccourcis calculés depuis la fin actuelle.
const ExtendForm = ({ f, setF, endAt }) => {
  const base = endAt && endAt.slice(0, 10) > isoD(new Date()) ? endAt.slice(0, 10) : isoD(new Date());
  const sel = f.end_date ? new Date(`${f.end_date}T12:00:00`) : undefined;
  return (
    <div className="space-y-2" data-testid="sub-extend-form">
      <p className="text-sm font-medium text-[#0B3A5C]">Nouvelle date de fin{f.end_date && <> : <strong data-testid="sub-extend-date-value">{dateDMY(f.end_date)}</strong></>}</p>
      <div className="rounded-xl border border-[#E2E8F0] flex justify-center" data-testid="sub-extend-calendar"><Calendar mode="single" locale={fr} weekStartsOn={1} selected={sel} defaultMonth={sel || new Date(`${base}T12:00:00`)}
        disabled={{ before: new Date(new Date().setHours(24, 0, 0, 0)) }} onSelect={(d) => d && setF({ ...f, end_date: isoD(d), days: "", months: "" })} /></div>
      <div className="grid grid-cols-4 gap-1.5">{[1, 2, 3, 6].map((n) => { const v = addMonths(base, n); return (
        <button key={n} type="button" onClick={() => setF({ ...f, end_date: v, days: "", months: "" })} className={`min-h-[40px] rounded-full text-xs font-semibold whitespace-nowrap ${f.end_date === v ? "bg-[#0B3A5C] text-white" : "border border-[#E2E8F0] text-[#0B3A5C]"}`} data-testid={`sub-extend-plus-${n}`}>+ {n} mois</button>); })}</div>
      <p className="text-xs text-[#5F7085]">Les raccourcis partent de la fin actuelle ({dateDMY(base)}).</p>
    </div>);
};

const SUB_ACTIONS = [["extend", "Prolonger"], ["activate", "Activer un forfait"], ["change", "Changer de forfait"], ["suspend", "Suspendre l'abonnement"], ["end", "Mettre fin à l'abonnement"]];

const SubForm = ({ kind, f, setF, endAt }) => {
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  if (kind === "extend") return <ExtendForm f={f} setF={setF} endAt={endAt} />;
  if (kind === "activate" || kind === "change") return (
    <div className="grid grid-cols-2 gap-2">
      <label className="text-xs text-[#5F7085]">Forfait<select value={f.plan} onChange={set("plan")} className={field} data-testid="sub-plan-select">{PLAN_OPTS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></label>
      {kind === "activate" && <label className="text-xs text-[#5F7085]">Durée (mois)<input inputMode="numeric" value={f.months} onChange={set("months")} className={field} data-testid="sub-activate-months" /></label>}
      {kind === "activate" && <p className="col-span-2 text-xs text-[#5F7085]">Paiement reçu en main propre : un reçu admin est créé.</p>}
    </div>);
  if (kind === "end") return (
    <div className="flex flex-col gap-1">{[["now", "Immédiatement"], ["term", "À la date de fin"]].map(([k, l]) => <label key={k} className="flex items-center gap-2 min-h-[40px] text-sm"><input type="radio" checked={f.mode === k} onChange={() => setF({ ...f, mode: k })} data-testid={`sub-end-${k}`} />{l}</label>)}</div>);
  if (kind === "suspend") return <p className="text-sm text-[#5F7085]">Le médecin garde l&apos;accès en lecture à ses dossiers et à sa caisse. Plus de nouveaux rendez-vous et fiche retirée de l&apos;annuaire.</p>;
  return null;
};

// Rubrique « Abonnement » de la fiche d'un médecin.
export const SubscriptionPanel = ({ acc, onDone }) => {
  const [dlg, setDlg] = useState(null);
  const [f, setF] = useState({ days: "", months: "", end_date: "", plan: "INDEPENDANT", mode: "now" });
  const s = acc.subscription;
  const send = async (b) => {
    const body = { action: dlg, ...b, days: Number(f.days) || 0, months: Number(f.months) || (dlg === "activate" ? 1 : 0), end_date: f.end_date || null, plan: f.plan, mode: f.mode };
    await api.post(`/admin/accounts/users/${acc.id}/subscription`, body); toast.success("Abonnement mis à jour"); onDone();
  };
  const open = (k) => { setF({ days: "", months: "", end_date: "", plan: s?.plan_name && s.plan_name !== "ESSAI" ? s.plan_name : "INDEPENDANT", mode: "now" }); setDlg(k); };
  return (
    <div className="space-y-3" data-testid="subscription-panel">
      <div className="flex flex-wrap items-center gap-2 text-sm text-[#0B3A5C]">
        <StateBadge s={acc.state} label={{ TRIAL: "Essai", ACTIVE: "Actif", EXPIRED: "Expiré", SUSPENDED: "Suspendu", BLOCKED: "Bloqué" }[acc.state]} testId="sub-state" />
        <span data-testid="sub-plan">Forfait : <strong>{PLAN_LABEL[s?.plan_name] || "Essai"}</strong></span>
        <span data-testid="sub-end">Fin : <strong>{dateDMY(s?.expires_at)}</strong>{s?.end_at_term ? " (non renouvelé)" : ""}</span>
      </div>
      <div className="flex flex-wrap gap-2">
        {SUB_ACTIONS.filter(([k]) => !(k === "suspend" && acc.state === "SUSPENDED")).map(([k, l]) => <button key={k} type="button" onClick={() => open(k)} className={`${btn} border ${k === "suspend" || k === "end" ? "border-[#F3C1BC] text-[#B42318]" : "border-[#E2E8F0] text-[#0B3A5C]"} bg-white`} data-testid={`sub-action-${k}`}>{l}</button>)}
        {acc.state === "SUSPENDED" && <button type="button" onClick={() => open("reactivate")} className={`${btn} bg-[#1F5FD1] text-white`} data-testid="sub-action-reactivate">Réactiver</button>}
      </div>
      <div><p className="text-sm font-semibold text-[#0B3A5C] mb-1">Historique des paiements</p>
        {acc.payments.length === 0 ? <p className="text-sm text-[#5F7085]" data-testid="sub-payments-empty">Aucun paiement.</p>
          : <ul className="divide-y divide-[#EEF1F5] text-sm" data-testid="sub-payments">{acc.payments.map((p) => <li key={p.reference} className="py-2 flex flex-wrap gap-x-3"><span className="text-[#0B3A5C] font-medium">{dateDMY(p.created_at)}</span><span>{PLAN_LABEL[p.plan_name] || p.plan_name} · {p.months} mois</span><span>{formatGNF(p.amount_gnf || 0)}</span><span className="text-[#5F7085]">{p.method === "ADMIN_MANUAL" ? "En main propre (admin)" : p.method} · {p.status === "SUCCESSFUL" ? "payé" : p.status}</span><span className="text-xs text-[#5F7085]">{p.reference}</span></li>)}</ul>}
      </div>
      <ConfirmAction open={!!dlg} name={acc.name} title={(SUB_ACTIONS.find(([k]) => k === dlg) || [0, "Réactiver l'abonnement"])[1]} needReason={["extend", "suspend", "end"].includes(dlg)}
        danger={["suspend", "end"].includes(dlg)} onClose={() => setDlg(null)} onConfirm={send}><SubForm kind={dlg} f={f} setF={setF} endAt={s?.expires_at} /></ConfirmAction>
    </div>
  );
};

export const useAccount = (uid) => {
  const [acc, setAcc] = useState(null);
  const load = useCallback(() => { if (uid) api.get(`/admin/accounts/users/${uid}`).then(({ data }) => setAcc(data)).catch((e) => toast.error(formatApiErrorDetail(e.response?.data?.detail))); }, [uid]);
  useEffect(() => { setAcc(null); load(); }, [load]);
  return [acc, load];
};

export const AccountSheet = ({ uid, onClose, onChanged }) => {
  const [acc, load] = useAccount(uid);
  const done = () => { load(); onChanged(); };
  return (
    <div className="fixed inset-0 z-[80] bg-black/30 flex justify-end" onClick={onClose} data-testid="account-sheet">
      <div className="bg-[#F4F6F8] w-full sm:max-w-xl h-full overflow-y-auto p-4 sm:p-6 space-y-4" onClick={(e) => e.stopPropagation()}>
        <button type="button" onClick={onClose} className="min-h-[44px] text-sm font-semibold text-[#1F5FD1]" data-testid="account-sheet-close">← Fermer</button>
        {!acc ? <Loader2 className="w-5 h-5 animate-spin text-[#1F5FD1]" /> : <>
          <div className={`${card} p-4`}><p className="font-heading font-bold text-lg text-[#0B3A5C]" data-testid="account-sheet-name">{titleName(acc.name)}</p>
            <p className="text-sm text-[#5F7085]">{[acc.email, acc.phone].filter(Boolean).join(" · ")}</p></div>
          {acc.role === "doctor" && <section className={`${card} p-4`}><h3 className="font-heading font-bold text-[#0B3A5C] mb-2">Abonnement</h3><SubscriptionPanel acc={acc} onDone={done} /></section>}
          <section className={`${card} p-4`}><h3 className="font-heading font-bold text-[#0B3A5C] mb-2">Compte</h3><AccountActions acc={acc} onDone={done} /></section>
        </>}
      </div>
    </div>
  );
};
