import { useCallback, useEffect, useState } from "react";
import { Loader2, Send, Upload, Lock } from "lucide-react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import { formatGNF, titleName } from "@/lib/format";

const PROVIDER = { SIMULATED: "Simulé (test)", DJOMY: "Djomy", MANUAL: "Activation manuelle", OFFLINE: "Hors ligne" };
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";

const ST = { SUCCESSFUL: ["Réussi", "bg-[#E8EEF9] text-[#1F5FD1]"], PENDING: ["En attente", "bg-[#FFF4DB] text-[#8A5A00]"], FAILED: ["Échoué", "bg-[#FDE8E8] text-[#C92A2A]"] };
const PAYOUT = { COMPLETE: "Complets", INCOMPLETE: "Incomplets", PENDING_CHANGE: "Modification en attente" };
const btn = "px-3 min-h-[40px] rounded-xl border border-[#E2E8F0] text-xs inline-flex items-center gap-1";
const readFile = (f) => new Promise((ok, ko) => { const r = new FileReader(); r.onload = () => ok(r.result); r.onerror = ko; r.readAsDataURL(f); });

const OfflineDialog = ({ pay, onClose, onDone }) => {
  const [f, setF] = useState({ method: "CASH", amount_gnf: pay?.amount_gnf || "", reference: "", proof: null, proof_name: "" });
  const [busy, setBusy] = useState(false);
  const submit = async () => {
    setBusy(true);
    try { await api.post("/admin/payment-help/subscriptions/offline", { user_id: pay.user_id, plan_name: pay.plan_name, method: f.method, amount_gnf: Number(f.amount_gnf), reference: f.reference, proof: f.proof, proof_name: f.proof_name, payment_id: pay.id }); toast.success("Paiement hors ligne enregistré, forfait activé"); onDone(); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); } finally { setBusy(false); }
  };
  return (
    <Dialog open={!!pay} onOpenChange={(o) => !o && onClose()}>
      <DialogContent data-testid="offline-dialog">
        <DialogHeader><DialogTitle>Paiement reçu hors ligne : {pay?.doctor_name}</DialogTitle></DialogHeader>
        <div className="space-y-3 text-sm">
          <div className="flex gap-4">{[["CASH", "Espèces"], ["TRANSFER", "Virement"]].map(([k, l]) => <label key={k} className="flex items-center gap-2 min-h-[44px]"><input type="radio" className="w-5 h-5 accent-[#1F5FD1]" checked={f.method === k} onChange={() => setF({ ...f, method: k })} data-testid={`offline-${k}`} />{l}</label>)}</div>
          <Input className="h-11 font-mono-num" inputMode="numeric" value={f.amount_gnf} onChange={(e) => setF({ ...f, amount_gnf: e.target.value.replace(/\D/g, "") })} placeholder="Montant (GNF)" data-testid="offline-amount" />
          <Input className="h-11" value={f.reference} onChange={(e) => setF({ ...f, reference: e.target.value })} placeholder="Référence du reçu ou du virement" data-testid="offline-reference" />
          <label className={`${btn} cursor-pointer`} data-testid="offline-proof-label"><Upload className="w-4 h-4" />{f.proof_name || "Justificatif (photo ou PDF, 2 Mo max.)"}
            <input type="file" accept="image/*,application/pdf" className="hidden" data-testid="offline-proof" onChange={async (e) => { const file = e.target.files?.[0]; if (!file) return; if (file.size > 2e6) { toast.error("2 Mo maximum"); return; } setF({ ...f, proof: await readFile(file), proof_name: file.name }); }} /></label>
          <button type="button" onClick={submit} disabled={busy || !f.proof || !Number(f.amount_gnf)} className="w-full min-h-[48px] rounded-xl bg-[#1F5FD1] text-white" data-testid="offline-submit">{busy ? <Loader2 className="w-4 h-4 animate-spin mx-auto" /> : "Enregistrer et activer le forfait"}</button>
        </div>
      </DialogContent>
    </Dialog>
  );
};

const PayoutEditDialog = ({ doc, onClose, onDone }) => {
  const [f, setF] = useState({ cash: !!doc?.cash, card: !!doc?.card, orange: "", mtn: "", rib: "" });
  useEffect(() => { setF({ cash: !!doc?.cash, card: !!doc?.card, orange: "", mtn: "", rib: "" }); }, [doc]);
  const submit = async () => {
    try { await api.put(`/payout/admin/${doc.id}`, { cash: f.cash, card: f.card, orange: f.orange || null, mtn: f.mtn || null, rib: f.rib || null }); toast.success("Modification en attente de confirmation par le médecin"); onDone(); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
  };
  return (
    <Dialog open={!!doc} onOpenChange={(o) => !o && onClose()}>
      <DialogContent data-testid="payout-admin-dialog">
        <DialogHeader><DialogTitle>Aider {doc?.name}</DialogTitle></DialogHeader>
        <div className="space-y-3 text-sm">
          {[["cash", "Espèces au cabinet"], ["card", "Carte acceptée au cabinet"]].map(([k, l]) => <label key={k} className="flex items-center justify-between min-h-[44px]">{l}<Switch checked={f[k]} onCheckedChange={(v) => setF({ ...f, [k]: v })} data-testid={`payout-admin-${k}`} /></label>)}
          {[["orange", "Orange Money marchand"], ["mtn", "MTN MoMo marchand"], ["rib", "RIB (facultatif)"]].map(([k, l]) => <Input key={k} className="h-11 font-mono-num" value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} placeholder={`${l}${doc?.[k] ? ` (actuel : ${doc[k]})` : ""}`} data-testid={`payout-admin-${k}`} />)}
          <p className="text-xs text-[#5B6B7A]">La modification reste « en attente » jusqu&apos;à ce que le médecin la confirme avec son code.</p>
          <button type="button" onClick={submit} className="w-full min-h-[48px] rounded-xl bg-[#1F5FD1] text-white" data-testid="payout-admin-submit">Proposer la modification</button>
        </div>
      </DialogContent>
    </Dialog>
  );
};

const StoreLinks = ({ settings }) => {
  const [v, setV] = useState({ app_store_url: settings?.app_store_url || "", play_store_url: settings?.play_store_url || "" });
  const save = async () => {
    try { await api.patch("/admin/settings", v); toast.success("Liens enregistrés"); } catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
  };
  return (
    <section className="bg-white rounded-2xl border border-[#E2E8F0] p-4 space-y-2" data-testid="store-links">
      <h3 className="font-heading font-semibold">Applications mobiles</h3>
      <p className="text-xs text-[#5B6B7A]">Chaque badge n&apos;apparaît sur l&apos;accueil que si son lien est renseigné.</p>
      {[["app_store_url", "Lien App Store"], ["play_store_url", "Lien Google Play"]].map(([k, l]) => <label key={k} className="block text-sm">{l}
        <input value={v[k]} onChange={(e) => setV({ ...v, [k]: e.target.value })} placeholder="https://…" className="mt-1 w-full h-11 rounded-xl border border-[#E2E8F0] px-3" data-testid={`store-${k}`} /></label>)}
      <button type="button" onClick={save} className="min-h-[44px] px-4 rounded-xl bg-[#1F5FD1] text-white text-sm font-semibold" data-testid="store-links-save">Enregistrer</button>
    </section>
  );
};

// Admin « Aide aux paiements » : abonnements, renvois de lien, paiements hors ligne, statut des moyens d'encaissement.
export const AdminPaymentHelp = ({ settings, part = "all" }) => {
  const [filter, setFilter] = useState("");
  const [pays, setPays] = useState([]);
  const [docs, setDocs] = useState([]);
  const [offline, setOffline] = useState(null);
  const [edit, setEdit] = useState(null);
  const [alerts, setAlerts] = useState([]);
  const [emails, setEmails] = useState([]);
  const [repeated, setRepeated] = useState([]);
  const [methods, setMethods] = useState(settings?.payment_methods_active || { CASH: true });
  const [subM, setSubM] = useState(settings?.subscription_methods || { ORANGE_MONEY: true, MTN_MOMO: true });
  const toggleSub = async (m, v) => {
    try { const { data } = await api.patch("/admin/settings", { subscription_methods: { ...subM, [m]: v } }); setSubM(data.subscription_methods); toast.success("Réglage enregistré"); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
  };
  const toggleMethod = async (m, v) => {
    try { const { data } = await api.patch("/admin/settings", { payment_methods_active: { ...methods, [m]: v } }); setMethods(data.payment_methods_active); toast.success("Réglage enregistré"); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
  };
  const load = useCallback(() => {
    api.get("/admin/payment-help/subscriptions", { params: filter ? { status: filter } : {} }).then(({ data }) => setPays(data.items)).catch(() => {});
    api.get("/payout/admin/doctors").then(({ data }) => setDocs(data.items)).catch(() => {});
    api.get("/receipts/admin/alerts").then(({ data }) => setAlerts(data.items)).catch(() => {});
    api.get("/notifications/admin/emails").then(({ data }) => { setEmails(data.items); setRepeated(data.repeated_failures || []); }).catch(() => {});
  }, [filter]);
  useEffect(() => { load(); }, [load]);
  const resend = async (p, channel) => {
    try { const { data } = await api.post(`/admin/payment-help/subscriptions/${p.id}/resend`, { channel }); toast.success(`Nouveau lien envoyé (${data.delivery === "simulated" ? "SIMULÉ" : channel})`); load(); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
  };
  if (part === "methods") return (
    <div className="space-y-6 max-w-4xl" data-testid="payment-methods-page">
      <section className="bg-white rounded-2xl border border-[#E2E8F0] p-4" data-testid="payment-methods-settings">
        <h3 className="font-heading font-semibold mb-2">Moyens de paiement</h3>
        {[["CASH", "Espèces"], ["ORANGE_MONEY", "Orange Money"], ["MTN_MOMO", "MTN Mobile Money"], ["PAYCARD", "PayCard"]].map(([m, l]) => (
          <label key={m} className="flex items-center justify-between min-h-[44px] text-sm border-t border-[#F1F4F8]">{l}
            <span className="flex items-center gap-2 text-xs">{methods[m] ? "Actif" : "En cours d'intégration"}<Switch checked={!!methods[m]} onCheckedChange={(v) => toggleMethod(m, v)} data-testid={`method-active-${m}`} /></span></label>
        ))}
        <p className="text-xs text-[#5B6B7A] mt-1">Commande la caisse, la page du médecin, l&apos;accueil et l&apos;affichage patient.</p>
      </section>
      <section className="bg-white rounded-2xl border border-[#E2E8F0] p-4" data-testid="subscription-methods-settings">
        <h3 className="font-heading font-semibold mb-2">Paiement des abonnements (Djomy)</h3>
        {[["ORANGE_MONEY", "Orange Money"], ["MTN_MOMO", "MTN MoMo"]].map(([m, l]) => (
          <label key={m} className="flex items-center justify-between min-h-[44px] text-sm border-t border-[#F1F4F8]">{l}
            <span className="flex items-center gap-2 text-xs">{subM[m] ? "Proposé" : "Masqué"}<Switch checked={!!subM[m]} onCheckedChange={(v) => toggleSub(m, v)} data-testid={`sub-method-${m}`} /></span></label>
        ))}
        <p className="text-xs text-[#5B6B7A] mt-1">Moyens proposés aux médecins dans « Mon forfait ». Le journal des paiements est dans « Aide aux paiements ».</p>
      </section>
      <div className="bg-white rounded-2xl border border-[#E2E8F0] p-4 flex items-start gap-3" data-testid="online-consult-switch-box">
        <Lock className="w-5 h-5 text-[#5B6B7A] mt-0.5" />
        <div className="flex-1"><p className="font-medium text-sm">Paiement en ligne des consultations</p>
          <p className="text-xs text-[#5B6B7A]">Désactivé. Activable quand le versement direct au médecin (Djomy sous-marchands) existera. Aujourd&apos;hui, le patient paie directement le médecin.</p></div>
        <Switch checked={false} disabled data-testid="online-consult-switch" />
      </div>
    </div>);
  return (
    <div className="space-y-6 max-w-4xl" data-testid="payment-help">
      <StoreLinks settings={settings} />
      {part === "all" && <section className="bg-white rounded-2xl border border-[#E2E8F0] p-4" data-testid="payment-methods-settings">
        <h3 className="font-heading font-semibold mb-2">Moyens de paiement</h3>
        {[["CASH", "Espèces"], ["ORANGE_MONEY", "Orange Money"], ["MTN_MOMO", "MTN Mobile Money"], ["PAYCARD", "PayCard"]].map(([m, l]) => (
          <label key={m} className="flex items-center justify-between min-h-[44px] text-sm border-t border-[#F1F4F8]">{l}
            <span className="flex items-center gap-2 text-xs">{methods[m] ? "Actif" : "En cours d'intégration"}<Switch checked={!!methods[m]} onCheckedChange={(v) => toggleMethod(m, v)} data-testid={`method-active-${m}`} /></span></label>
        ))}
        <p className="text-xs text-[#5B6B7A] mt-1">Commande la caisse, la page du médecin et l&apos;affichage patient.</p>
      </section>}
      {alerts.length > 0 && (
        <section className="bg-white rounded-2xl border border-[#C92A2A]/40 p-4" data-testid="payment-alerts">
          <h3 className="font-heading font-semibold mb-2 text-[#C92A2A]">Signalements patients</h3>
          {alerts.map((a) => <p key={a.id} className="text-sm py-1 border-t border-[#F1F4F8]" data-testid={`alert-${a.id}`}>{new Date(a.created_at).toLocaleString("fr-FR")} · {a.patient_name} conteste le reçu {a.number} ({formatGNF(a.amount_gnf)}, {a.doctor_name})</p>)}
        </section>
      )}
      <section className="bg-white rounded-2xl border border-[#E2E8F0] p-4">
        <div className="flex flex-wrap items-center gap-2 mb-3"><h3 className="font-heading font-semibold flex-1">Paiements d&apos;abonnement</h3>
          {[["", "Tous"], ["SUCCESSFUL", "Réussis"], ["PENDING", "En attente"], ["FAILED", "Échoués"]].map(([k, l]) => <button key={k} type="button" onClick={() => setFilter(k)} className={`${btn} ${filter === k ? "bg-[#1F5FD1] text-white border-[#1F5FD1]" : ""}`} data-testid={`pay-filter-${k || "all"}`}>{l}</button>)}</div>
        {pays.length === 0 && <p className="text-sm text-[#5B6B7A]" data-testid="pay-empty">Aucun paiement d&apos;abonnement.</p>}
        <ul className="divide-y divide-[#F1F4F8]">
          {pays.map((p) => (
            <li key={p.id} className="py-2 flex flex-wrap items-center gap-2 text-sm" data-testid={`sub-pay-${p.id}`}>
              <span className={`text-[11px] rounded-full px-2 py-0.5 ${ST[p.status]?.[1]}`}>{ST[p.status]?.[0] || p.status}</span>
              <span className="font-medium">{titleName(p.doctor_name) || "Médecin inconnu"}</span><span className="text-xs text-[#5B6B7A]">{p.plan_name} · {formatGNF(p.amount_gnf)} · {new Date(p.created_at).toLocaleDateString("fr-FR")} · {PROVIDER[p.provider] || p.provider}{p.offline_method ? ` (${p.offline_method === "CASH" ? "espèces" : "virement"})` : ""}</span>
              {p.status === "FAILED" && <span className="basis-full text-xs text-[#C92A2A]" data-testid={`sub-pay-reason-${p.id}`}>Motif : {p.failure_reason || "non communiqué par Djomy"}. Proposez un autre moyen (MTN MoMo, Orange Money, carte, espèces ou virement).</span>}
              {p.status !== "SUCCESSFUL" && (
                <span className="basis-full flex flex-wrap gap-1.5">
                  <button type="button" onClick={() => resend(p, "EMAIL")} className={btn} data-testid={`resend-email-${p.id}`}><Send className="w-3.5 h-3.5" />Renvoyer un lien de paiement (e-mail)</button>
                  <button type="button" onClick={() => setOffline(p)} className={btn} data-testid={`offline-${p.id}`}>Paiement reçu hors ligne</button>
                </span>
              )}
            </li>
          ))}
        </ul>
      </section>
      <section className="bg-white rounded-2xl border border-[#E2E8F0] p-4">
        <h3 className="font-heading font-semibold mb-2">Moyens d&apos;encaissement des médecins</h3>
        {docs.length === 0 && <p className="text-sm text-[#5B6B7A]">Aucun médecin validé.</p>}
        <ul className="divide-y divide-[#F1F4F8]">
          {docs.map((d) => (
            <li key={d.id} className="py-2 flex flex-wrap items-center gap-2 text-sm" data-testid={`payout-doc-${d.id}`}>
              <span className="font-medium flex-1">{d.name}</span>
              <span className={`text-[11px] rounded-full px-2 py-0.5 ${d.visible ? "bg-[#E8EEF9] text-[#1F5FD1]" : "bg-[#FDE8E8] text-[#C92A2A]"}`} data-testid={`visible-${d.id}`}>{d.visible ? "Visible" : `Non visible : ${d.missing.join(", ")}`}</span>
              <span className={`text-[11px] rounded-full px-2 py-0.5 ${d.status === "COMPLETE" ? "bg-[#E8EEF9] text-[#1F5FD1]" : "bg-[#FFF4DB] text-[#8A5A00]"}`} data-testid={`payout-status-${d.id}`}>{PAYOUT[d.status]}</span>
              <button type="button" onClick={() => setEdit(d)} className={btn} data-testid={`payout-edit-${d.id}`}>Saisir / corriger</button>
            </li>
          ))}
        </ul>
      </section>
      <section className="bg-white rounded-2xl border border-[#E2E8F0] p-4" data-testid="email-log">
        <h3 className="font-heading font-semibold mb-2">E-mails envoyés</h3>
        <p className="text-[11px] text-[#5B6B7A] mb-2">Suivi de livraison Brevo uniquement (ouvertures et clics non suivis).</p>
        {repeated.length > 0 && (
          <div className="mb-3 rounded-xl bg-[#FDECEC] text-[#C92A2A] text-xs p-2" data-testid="email-repeated-failures">
            <p className="font-semibold">Adresses en échec répété :</p>
            {repeated.map((r) => <p key={r.to + r.last}>{r.to} : {r.count} échecs (dernier le {new Date(r.last).toLocaleString("fr-FR")})</p>)}
          </div>
        )}
        {emails.length === 0 && <p className="text-sm text-[#5B6B7A]">Aucun e-mail.</p>}
        <ul className="text-xs divide-y divide-[#F1F4F8] max-h-80 overflow-y-auto">
          {emails.map((e) => <li key={e.id} className="py-1.5 flex flex-wrap gap-2" data-testid={`email-${e.id}`}><span>{new Date(e.at).toLocaleString("fr-FR")}</span><span>{e.kind}</span><span>{e.to}</span>
            <span className={["failed", "bounced", "blocked", "spam"].includes(e.status) ? "text-[#C92A2A]" : e.status === "skipped" ? "text-[#5B6B7A]" : "text-[#127F72]"}>{{ sent: "envoyé", delivered: "délivré", bounced: "rejeté", blocked: "bloqué", spam: "signalé comme spam", failed: "échec", skipped: "non envoyé" }[e.status] || e.status}{e.error ? ` (${e.error})` : ""}</span></li>)}
        </ul>
      </section>
      <OfflineDialog pay={offline} onClose={() => setOffline(null)} onDone={() => { setOffline(null); load(); }} />
      <PayoutEditDialog doc={edit} onClose={() => setEdit(null)} onDone={() => { setEdit(null); load(); }} />
    </div>
  );
};
