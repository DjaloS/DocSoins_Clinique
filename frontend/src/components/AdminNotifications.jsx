import { useEffect, useState } from "react";
import { Loader2, Send, Mail, MessageSquare, MessageCircle } from "lucide-react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import { Switch } from "@/components/ui/switch";
import { titleName } from "@/lib/format";

const CH = [["email", "E-mail", Mail], ["sms", "SMS", MessageSquare], ["whatsapp", "WhatsApp", MessageCircle]];
const USAGES = [["confirmation", "Confirmation de rendez-vous"], ["reminder", "Rappel la veille"], ["cancellation", "Annulation"], ["documents", "Ordonnance ou compte rendu disponible"]];
const card = "bg-white rounded-[14px] border border-[#E2E8F0] p-4 sm:p-5";
const inp = "mt-1 w-full h-10 rounded-lg border border-[#E2E8F0] px-2 text-sm";

// WhatsApp Business préparé (canal désactivé) : fournisseur, identifiants non secrets, test, modèles Meta.
const WhatsAppSetup = ({ c, templates, onSave }) => {
  const [f, setF] = useState({ provider: c.provider || "", phone_number_id: c.phone_number_id || "", business_account_id: c.business_account_id || "", from_number: c.from_number || "" });
  const [to, setTo] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  useEffect(() => { if (!err) return undefined; const t = setTimeout(() => setErr(""), 5000); return () => clearTimeout(t); }, [err]);
  const test = async () => {
    setBusy(true); setErr("");
    try { const { data } = await api.post("/admin/notifications/test", { channel: "whatsapp", to }); toast.success(`Test WhatsApp envoyé à ${data.to}`); }
    catch (e) { setErr(formatApiErrorDetail(e.response?.data?.detail)); } finally { setBusy(false); }
  };
  return (
    <section className={card} data-testid="wa-setup">
      <h3 className="font-heading font-semibold text-[#0B3A5C]">WhatsApp Business : préparation</h3>
      <p className="text-xs text-[#5B6B7A] mb-3">Les clés se saisissent dans les Secrets ({c.secret_name}) · {c.configured ? "configurées" : "absentes"}. Ici : identifiants non secrets uniquement.</p>
      <div className="grid sm:grid-cols-2 gap-3">
        <label className="text-sm text-[#0B3A5C]">Fournisseur<select value={f.provider} onChange={(e) => setF({ provider: e.target.value, phone_number_id: "", business_account_id: "", from_number: "" })} className={inp} data-testid="wa-provider">
          <option value="">Choisir</option><option value="meta">Meta Cloud API (direct)</option><option value="twilio">Twilio</option></select></label>
        {f.provider === "meta" && <>
          <label className="text-sm text-[#0B3A5C]">Identifiant du numéro (Phone number ID)<input value={f.phone_number_id} onChange={(e) => setF({ ...f, phone_number_id: e.target.value })} className={inp} data-testid="wa-phone-id" /></label>
          <label className="text-sm text-[#0B3A5C]">Identifiant du compte (WABA ID)<input value={f.business_account_id} onChange={(e) => setF({ ...f, business_account_id: e.target.value })} className={inp} data-testid="wa-waba-id" /></label></>}
        {f.provider === "twilio" && <label className="text-sm text-[#0B3A5C]">Numéro expéditeur WhatsApp<input value={f.from_number} onChange={(e) => setF({ ...f, from_number: e.target.value })} placeholder="+224 6XX XX XX XX" className={inp} data-testid="wa-from" /></label>}
      </div>
      <div className="flex flex-wrap items-end gap-2 mt-3">
        <button type="button" onClick={() => onSave(f)} className="min-h-[44px] px-4 rounded-xl bg-[#1F5FD1] text-white text-sm font-semibold" data-testid="wa-save">Enregistrer</button>
        <label className="text-sm text-[#0B3A5C]">Numéro de test<input value={to} onChange={(e) => setTo(e.target.value)} placeholder="+224 6XX XX XX XX" className={inp} data-testid="wa-test-to" /></label>
        <button type="button" onClick={test} disabled={busy} className="min-h-[44px] px-4 rounded-xl border border-[#E2E8F0] text-sm font-semibold text-[#0B3A5C] inline-flex items-center gap-1.5" data-testid="notif-test-whatsapp">{busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}Envoyer un test</button>
      </div>
      {err && <p className="mt-2 text-sm text-[#B42318]" role="alert" data-testid="wa-test-error">{err}</p>}
      <h4 className="font-semibold text-sm text-[#0B3A5C] mt-5 mb-2">Modèles à faire approuver par Meta (catégorie Utilitaire, français)</h4>
      <div className="grid md:grid-cols-3 gap-3">{templates.map((t) => (
        <div key={t.name} className="rounded-xl bg-[#F4F6F8] p-3 text-sm" data-testid={`wa-template-${t.name}`}>
          <p className="font-semibold text-[#0B3A5C]">{t.title}</p><p className="text-xs text-[#5B6B7A] font-mono break-all">{t.name}</p>
          <p className="mt-2 text-[#0B3A5C]">{t.body}</p></div>))}</div>
      <p className="text-xs text-[#5B6B7A] mt-2">Aucun contenu médical : seulement un lien sécurisé (7 jours) et un code de vérification.</p>
    </section>
  );
};

// Admin « Notifications » : canaux, usages, activation par médecin, journal des envois (remise seulement).
export const AdminNotifications = () => {
  const [s, setS] = useState(null);
  const [log, setLog] = useState([]);
  const [busy, setBusy] = useState("");
  useEffect(() => {
    api.get("/admin/notifications").then(({ data }) => setS(data)).catch(() => {});
    api.get("/notifications/admin/emails").then(({ data }) => setLog(data.items || [])).catch(() => {});
  }, []);
  const save = async (next) => {
    try { const { data } = await api.put("/admin/notifications", { channels: next.channels, usages: next.usages }); setS(data); toast.success("Réglages enregistrés"); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
  };
  const setCh = (k, patch) => save({ ...s, channels: { ...s.channels, [k]: { ...s.channels[k], ...patch } } });
  const [askOff, setAskOff] = useState(false);
  const toggle = (k, v) => (k === "email" && !v ? setAskOff(true) : setCh(k, { enabled: v }));
  const test = async (k) => {
    setBusy(k);
    try { const { data } = await api.post("/admin/notifications/test", { channel: k }); toast.success(data.status === "sent" ? `E-mail de test envoyé à ${data.to}` : `Envoi : ${data.status}`); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); } finally { setBusy(""); }
  };
  const docToggle = async (d, enabled) => {
    await api.patch(`/admin/notifications/doctors/${d.id}`, { enabled });
    setS({ ...s, doctors: s.doctors.map((x) => (x.id === d.id ? { ...x, notif_disabled: !enabled } : x)) });
  };
  if (!s) return <Loader2 className="w-5 h-5 animate-spin text-[#1F5FD1]" />;
  return (
    <div className="space-y-5 max-w-5xl" data-testid="admin-notifications">
      {!s.channels.email.enabled && <p className="rounded-xl bg-[#FDECEA] border border-[#F5C2C0] text-[#B42318] font-semibold px-4 py-3" role="alert" data-testid="email-off-banner">E-mail désactivé : aucun rappel ni confirmation n&apos;est envoyé</p>}
      {askOff && <div className="rounded-xl border border-[#E2E8F0] bg-white p-4 space-y-3" data-testid="email-off-confirm">
        <p className="text-sm text-[#0B3A5C] font-semibold">Désactiver l&apos;e-mail ? Plus aucun rappel, confirmation ni document ne sera envoyé aux patients (seuls les e-mails de compte partent).</p>
        <div className="flex gap-2"><button type="button" onClick={() => setAskOff(false)} className="min-h-[44px] px-4 rounded-xl border border-[#E2E8F0] text-sm font-semibold" data-testid="email-off-cancel">Garder activé</button>
          <button type="button" onClick={() => { setAskOff(false); setCh("email", { enabled: false }); }} className="min-h-[44px] px-4 rounded-xl bg-[#B42318] text-white text-sm font-semibold" data-testid="email-off-ok">Désactiver</button></div></div>}
      <div className="grid md:grid-cols-3 gap-4">
        {CH.map(([k, l, I]) => { const c = s.channels[k]; return (
          <div key={k} className={card} data-testid={`notif-channel-${k}`}>
            <div className="flex items-center justify-between"><p className="font-heading font-semibold text-[#0B3A5C] flex items-center gap-2"><I className="w-4 h-4 text-[#1F5FD1]" />{l}</p>
              <Switch checked={c.enabled} disabled={k === "whatsapp"} onCheckedChange={(v) => toggle(k, v)} data-testid={`notif-switch-${k}`} /></div>
            {k === "whatsapp" && <p className="text-xs font-semibold text-[#8A5A00] mt-1" data-testid="wa-disabled-note">Désactivé : en attente de l&apos;approbation des modèles Meta.</p>}
            <p className="text-xs text-[#5B6B7A] mt-2">Fournisseur : <b>{c.provider || "non choisi"}</b></p>
            <p className="text-xs text-[#5B6B7A]">Clé (secrets) : <code>{c.secret_name}</code> · {c.configured ? "configurée" : "absente"}</p>
            <label className="text-xs text-[#5B6B7A] flex items-center gap-2 mt-2">Quota / jour
              <input type="number" min={0} defaultValue={c.daily_quota} onBlur={(e) => Number(e.target.value) !== c.daily_quota && setCh(k, { daily_quota: Number(e.target.value) })} className="w-20 h-9 rounded-lg border border-[#E2E8F0] px-2" data-testid={`notif-quota-${k}`} /></label>
            <p className="text-xs text-[#5B6B7A] mt-1">Envoyés aujourd&apos;hui : {c.sent_today} / {c.daily_quota}</p>
            {k !== "whatsapp" && <button type="button" onClick={() => test(k)} disabled={busy === k} className="mt-3 inline-flex items-center gap-1.5 min-h-[44px] px-4 rounded-xl border border-[#E2E8F0] text-sm font-semibold text-[#0B3A5C]" data-testid={`notif-test-${k}`}>
              {busy === k ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}Envoyer un test</button>}
          </div>); })}
      </div>
      <WhatsAppSetup c={s.channels.whatsapp} templates={s.whatsapp_templates || []} onSave={(patch) => setCh("whatsapp", patch)} />
      <section className={card}><h3 className="font-heading font-semibold text-[#0B3A5C] mb-2">Usages</h3>
        {USAGES.map(([k, l]) => <label key={k} className="flex items-center justify-between min-h-[48px] border-t border-[#F1F4F8] text-sm text-[#0B3A5C]">{l}
          <Switch checked={!!s.usages[k]} onCheckedChange={(v) => save({ ...s, usages: { ...s.usages, [k]: v } })} data-testid={`notif-usage-${k}`} /></label>)}
      </section>
      <section className={card}><h3 className="font-heading font-semibold text-[#0B3A5C] mb-2">Activation par médecin</h3>
        {s.doctors.map((d) => <label key={d.id} className="flex items-center justify-between min-h-[48px] border-t border-[#F1F4F8] text-sm text-[#0B3A5C]">{titleName(d.name)}
          <Switch checked={!d.notif_disabled} onCheckedChange={(v) => docToggle(d, v)} data-testid={`notif-doctor-${d.id}`} /></label>)}
      </section>
      <section className={card} data-testid="notif-log"><h3 className="font-heading font-semibold text-[#0B3A5C]">Journal des envois</h3>
        <p className="text-xs text-[#5B6B7A] mb-2">Statut de remise uniquement (aucun suivi d&apos;ouverture ni de clic).</p>
        <div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr className="text-left text-xs text-[#5B6B7A]"><th className="py-2 pr-3">Date</th><th className="pr-3">Canal</th><th className="pr-3">Destinataire</th><th className="pr-3">Type</th><th>Statut</th></tr></thead>
          <tbody>{log.slice(0, 30).map((e) => <tr key={e.id} className="border-t border-[#F1F4F8]"><td className="py-2 pr-3 whitespace-nowrap">{(e.at || "").slice(0, 16).replace("T", " ")}</td><td className="pr-3">E-mail</td><td className="pr-3">{e.to}</td><td className="pr-3">{e.kind}</td><td>{e.status}</td></tr>)}</tbody></table></div>
      </section>
    </div>
  );
};
