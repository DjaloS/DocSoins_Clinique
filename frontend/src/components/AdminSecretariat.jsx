import { useEffect, useState } from "react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import { formatGNF, dateDMY, titleName } from "@/lib/format";
import { Switch } from "@/components/ui/switch";
import { DateInputFR } from "@/components/DateInputFR";

const REASON = { OPTION_OFF: "Désactivée", OUT_OF_DATES: "Hors dates", SUBSCRIPTION_EXPIRED: "Forfait expiré" };
const input = "min-h-[40px] rounded-lg border border-[#E2E8F0] px-2 text-sm";

const Row = ({ r, onSaved }) => {
  const [f, setF] = useState({ enabled: r.enabled, seats: r.seats, start_date: r.start_date || "", end_date: r.end_date || "" });
  const [busy, setBusy] = useState(false);
  const save = async () => {
    setBusy(true);
    try { await api.put(`/v1/admin/secretariat/${r.user_id}`, { ...f, seats: Number(f.seats), start_date: f.start_date || null, end_date: f.end_date || null }); toast.success("Option enregistrée"); onSaved(); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); } finally { setBusy(false); }
  };
  return (
    <tr className="border-t border-[#F1F4F8] align-middle" data-testid={`sec-row-${r.user_id}`}>
      <td className="py-2 pr-3"><p className="font-semibold text-[#0B3A5C]">{titleName(r.name)}</p><p className="text-xs text-[#5B6B7A]">{r.plan_name} · {r.used} utilisée(s)</p>
        {r.request && <span className="text-xs font-semibold rounded-full px-2 py-0.5 bg-[#FDF3DD] text-[#8A5A00]" data-testid={`sec-request-${r.user_id}`}>Demande du {dateDMY(r.request.created_at)}</span>}</td>
      <td className="px-2"><Switch checked={f.enabled} onCheckedChange={(v) => setF({ ...f, enabled: v })} data-testid={`sec-toggle-${r.user_id}`} /></td>
      <td className="px-2"><input type="number" min={1} max={50} value={f.seats} onChange={(e) => setF({ ...f, seats: e.target.value })} className={`${input} w-16`} data-testid={`sec-seats-${r.user_id}`} /></td>
      <td className="px-2"><DateInputFR calendar placeholder="Selon le forfait" value={f.start_date} onChange={(v) => setF({ ...f, start_date: v })} className={`${input} w-32`} testId={`sec-start-${r.user_id}`} /></td>
      <td className="px-2"><DateInputFR calendar placeholder="Selon le forfait" value={f.end_date} onChange={(v) => setF({ ...f, end_date: v })} className={`${input} w-32`} testId={`sec-end-${r.user_id}`} /></td>
      <td className="px-2"><span className={`text-xs font-semibold rounded-full px-2 py-1 ${r.active ? "bg-[#E8EEF9] text-[#1F5FD1]" : "bg-[#F1F4F8] text-[#5B6B7A]"}`} data-testid={`sec-state-${r.user_id}`}>{r.active ? "Active" : REASON[r.reason]}</span></td>
      <td className="pl-2"><button type="button" onClick={save} disabled={busy} className="min-h-[40px] px-3 rounded-lg bg-[#1F5FD1] text-white text-sm font-semibold" data-testid={`sec-save-${r.user_id}`}>Enregistrer</button></td>
    </tr>);
};

// Admin : option Secrétariat par médecin / cabinet / clinique.
export const AdminSecretariat = () => {
  const [items, setItems] = useState(null);
  const load = () => api.get("/v1/admin/secretariat").then(({ data }) => setItems(data.items)).catch(() => setItems([]));
  useEffect(() => { load(); }, []);
  return (
    <div className="bg-white rounded-2xl border border-[#E2E8F0] p-5" data-testid="admin-secretariat">
      <h3 className="font-heading font-semibold text-[#0B3A5C]">Option Secrétariat</h3>
      <p className="text-sm text-[#5B6B7A] mb-3">Active l&apos;option, fixe le nombre de secrétaires et la période. Sans réglage, la formule s&apos;applique (Cabinet : 2, Clinique : 10). L&apos;accès n&apos;est effectif que si le forfait est à jour.</p>
      <div className="overflow-x-auto"><table className="w-full text-sm min-w-[960px]"><thead><tr className="text-left text-[#5B6B7A]"><th className="py-2 font-medium">Médecin</th><th className="px-2 font-medium">Activée</th><th className="px-2 font-medium">Places</th><th className="px-2 font-medium">Début</th><th className="px-2 font-medium">Fin</th><th className="px-2 font-medium">État</th><th /></tr></thead>
        <tbody>{(items || []).map((r) => <Row key={`${r.user_id}-${r.enabled}-${r.seats}`} r={r} onSaved={load} />)}</tbody></table></div>
      {items && !items.length && <p className="text-sm text-[#5B6B7A]">Aucun médecin.</p>}
    </div>);
};

const PlanCard = ({ p, onSaved }) => {
  const [f, setF] = useState(p);
  const [busy, setBusy] = useState(false);
  const set = (k, num) => (e) => setF({ ...f, [k]: num ? Number(e.target.value) : e.target.value });
  const save = async () => {
    setBusy(true);
    try { const { id, ...body } = f; await api.put(`/v1/admin/plans/${id}`, body); toast.success("Formule enregistrée"); onSaved(); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); } finally { setBusy(false); }
  };
  const field = (label, k, num, extra = {}) => (
    <label className="block text-xs font-medium text-[#5B6B7A]">{label}<input type={num ? "number" : "text"} min={0} value={f[k]} onChange={set(k, num)} className={`${input} w-full mt-1 text-[#0B3A5C]`} data-testid={`plan-admin-${p.id}-${k}`} {...extra} /></label>);
  return (
    <div className="rounded-xl border border-[#E2E8F0] p-4 space-y-3" data-testid={`plan-admin-${p.id}`}>
      {field("Nom", "name")}{field("Description", "description")}
      <div className="grid grid-cols-2 gap-2">{field("Prix (GNF / mois)", "price_gnf", true)}{field("Praticiens", "practitioners", true)}</div>
      <label className="block text-xs font-medium text-[#5B6B7A]">Secrétariat
        <select value={f.secretariat} onChange={set("secretariat")} className={`${input} w-full mt-1 text-[#0B3A5C]`} data-testid={`plan-admin-${p.id}-secretariat`}>
          <option value="included">Inclus dans la formule</option><option value="addon">Option mensuelle payante</option><option value="none">Non disponible</option></select></label>
      <div className="grid grid-cols-2 gap-2">{field("Secrétaires incluses", "secretary_seats", true)}{field("Prix de l'option (GNF / mois)", "addon_price_gnf", true)}</div>
      {field("Quota assistant de rédaction (comptes rendus / mois)", "ai_quota", true)}
      <label className="flex items-center gap-2 text-xs font-medium text-[#5B6B7A]"><input type="checkbox" checked={!!f.clinic_access} onChange={(e) => setF({ ...f, clinic_access: e.target.checked })} data-testid={`plan-admin-${p.id}-clinic_access`} />Accès au groupe Clinique (visites, laboratoire, soins, pharmacie)</label>
      <p className="text-xs text-[#5B6B7A]">Aperçu : {formatGNF(f.price_gnf)} / mois</p>
      <button type="button" onClick={save} disabled={busy} className="w-full min-h-[44px] rounded-lg bg-[#1F5FD1] text-white text-sm font-semibold" data-testid={`plan-admin-${p.id}-save`}>Enregistrer</button>
    </div>);
};

// Admin : formules (prix, options, quotas) sans code.
const METHODS = [["CASH", "Espèces"], ["ORANGE_MONEY", "Orange Money"], ["MTN_MOMO", "MTN Mobile Money"], ["TRANSFER", "Virement"]];
const fmtD = (iso) => (iso ? new Date(iso).toLocaleDateString("fr-FR") : "");

// Admin : activation manuelle d'un forfait (paiement reçu hors ligne) + reçu e-mail.
export const AdminManualActivation = () => {
  const [plans, setPlans] = useState([]);
  const [doctors, setDoctors] = useState([]);
  const [hist, setHist] = useState([]);
  const [f, setF] = useState({ doctor_user_id: "", plan_name: "CABINET", months: 1, amount_gnf: "", method: "CASH", note: "", clinic_name: "", clinic_address: "", clinic_city: "" });
  const [busy, setBusy] = useState(false);
  const load = () => api.get("/v1/admin/subscriptions/manual").then(({ data }) => setHist(data.items)).catch(() => {});
  useEffect(() => { api.get("/v1/admin/plans").then(({ data }) => setPlans(data.items)).catch(() => {}); api.get("/v1/admin/secretariat").then(({ data }) => setDoctors(data.items)).catch(() => {}); load(); }, []);
  const price = (plans.find((p) => p.id === f.plan_name)?.price_gnf || 0) * f.months;
  const set = (k, num) => (e) => setF({ ...f, [k]: num ? Number(e.target.value) : e.target.value });
  const submit = async (e) => {
    e.preventDefault(); setBusy(true);
    try { const { data } = await api.post("/v1/admin/subscriptions/manual", { ...f, amount_gnf: f.amount_gnf === "" ? price : Number(f.amount_gnf) }); toast.success(`Forfait activé. Reçu ${data.reference} ${data.email_status === "sent" ? "envoyé par e-mail" : "(e-mail non envoyé)"}`); setF({ ...f, amount_gnf: "", note: "" }); load(); }
    catch (x) { toast.error(formatApiErrorDetail(x.response?.data?.detail)); } finally { setBusy(false); }
  };
  const sel = `${input} w-full mt-1 text-[#0B3A5C]`;
  return (
    <div className="bg-white rounded-2xl border border-[#E2E8F0] p-5 mb-6" data-testid="admin-manual-activation">
      <h3 className="font-heading font-semibold text-[#0B3A5C]">Activer un forfait à la main</h3>
      <p className="text-sm text-[#5B6B7A] mb-3">Pour un paiement reçu en espèces, Orange Money ou virement. Le médecin reçoit un reçu par e-mail.</p>
      <form onSubmit={submit} className="grid sm:grid-cols-2 lg:grid-cols-6 gap-3 items-end">
        <label className="block text-xs font-medium text-[#5B6B7A] lg:col-span-2">Médecin<select required value={f.doctor_user_id} onChange={set("doctor_user_id")} className={sel} data-testid="manual-doctor"><option value="">Choisir…</option>{doctors.map((d) => <option key={d.user_id} value={d.user_id}>{titleName(d.name)}</option>)}</select></label>
        <label className="block text-xs font-medium text-[#5B6B7A]">Formule<select value={f.plan_name} onChange={set("plan_name")} className={sel} data-testid="manual-plan">{plans.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></label>
        <label className="block text-xs font-medium text-[#5B6B7A]">Durée<select value={f.months} onChange={set("months", true)} className={sel} data-testid="manual-months">{[1, 3, 6, 12].map((m) => <option key={m} value={m}>{m} mois</option>)}</select></label>
        <label className="block text-xs font-medium text-[#5B6B7A]">Montant reçu (GNF)<input type="number" min={0} value={f.amount_gnf} placeholder={new Intl.NumberFormat("fr-FR").format(price).replace(/\u202f/g, " ")} onChange={set("amount_gnf")} className={sel} data-testid="manual-amount" /></label>
        <label className="block text-xs font-medium text-[#5B6B7A]">Moyen<select value={f.method} onChange={set("method")} className={sel} data-testid="manual-method">{METHODS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></label>
        <label className="block text-xs font-medium text-[#5B6B7A] sm:col-span-2 lg:col-span-5">Note (facultatif)<input value={f.note} onChange={set("note")} maxLength={200} className={sel} data-testid="manual-note" /></label>
        {plans.find((p) => p.id === f.plan_name)?.clinic_access && <>
          <label className="block text-xs font-medium text-[#5B6B7A] lg:col-span-2">Nom de la clinique (si elle n&apos;existe pas)<input value={f.clinic_name} onChange={set("clinic_name")} maxLength={120} className={sel} data-testid="manual-clinic-name" /></label>
          <label className="block text-xs font-medium text-[#5B6B7A] lg:col-span-2">Adresse<input value={f.clinic_address} onChange={set("clinic_address")} maxLength={200} className={sel} data-testid="manual-clinic-address" /></label>
          <label className="block text-xs font-medium text-[#5B6B7A]">Ville<input value={f.clinic_city} onChange={set("clinic_city")} maxLength={80} className={sel} data-testid="manual-clinic-city" /></label></>}
        <button type="submit" disabled={busy} className="min-h-[44px] px-3 rounded-lg bg-[#1F5FD1] text-white text-sm font-semibold sm:col-span-2 lg:col-span-1 leading-tight" data-testid="manual-submit">Activer + reçu</button>
      </form>
      {hist.length > 0 && <ul className="mt-4 space-y-1 text-sm text-[#0B3A5C]" data-testid="manual-history">{hist.map((h) => <li key={h.id}>{fmtD(h.created_at)} · {h.reference} · {titleName(h.doctor_name)} · {plans.find((p) => p.id === h.plan_name)?.name || h.plan_name} {h.months} mois · {formatGNF(h.amount_gnf)} · {METHODS.find((m) => m[0] === h.method)?.[1]} · jusqu&apos;au {fmtD(h.expires_at)}</li>)}</ul>}
    </div>);
};

// Admin : formules (prix, options, quotas) sans code.
export const AdminPlans = () => {
  const [items, setItems] = useState([]);
  const load = () => api.get("/v1/admin/plans").then(({ data }) => setItems(data.items)).catch(() => {});
  useEffect(() => { load(); }, []);
  return (<>
    <div className="bg-white rounded-2xl border border-[#E2E8F0] p-5 mb-6" data-testid="admin-plans">
      <h3 className="font-heading font-semibold text-[#0B3A5C]">Formules</h3>
      <p className="text-sm text-[#5B6B7A] mb-3">Les changements s&apos;affichent aussitôt dans « Mon forfait » ; les abonnements en cours gardent leur prix jusqu&apos;au renouvellement.</p>
      <div className="grid md:grid-cols-3 gap-4">{items.map((p) => <PlanCard key={JSON.stringify(p)} p={p} onSaved={load} />)}</div>
    </div>
    </>);
};
