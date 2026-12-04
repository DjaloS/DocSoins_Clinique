import { useEffect, useState } from "react";
import { toast } from "sonner";
import api from "@/lib/api";
import { Switch } from "@/components/ui/switch";
import { errText, TIMEZONES } from "@/lib/clinic";
import { Btn, Card, ErrorText, Field, INPUT } from "@/components/clinic/ClinicUi";

const EMPTY = { name: "", address: "", city: "", country: "Guinée", timezone: "Africa/Conakry", phone: "", director_name: "", director_email: "", mode: "trial", pilot_until: "" };
const MODES = [["trial", "Essai gratuit"], ["pilot", "Pilote"], ["subscription", "Abonnement payant"]];

// Durée de l'essai gratuit Clinique (réglage admin, 60 jours par défaut).
const PaymentsSwitch = () => {
  const [on, setOn] = useState(null);
  useEffect(() => { api.get("/admin/settings").then(({ data }) => setOn(!!data.subscription_payments_enabled)).catch(() => {}); }, []);
  const save = (v) => api.patch("/admin/settings", { subscription_payments_enabled: v }).then(() => { setOn(v); toast.success(v ? "Paiements en ligne allumés" : "Paiements en ligne éteints"); }).catch((e) => toast.error(errText(e)));
  if (on === null) return null;
  return <Card className="flex items-center justify-between gap-4" testId="admin-online-payments">
    <div><p className="font-semibold text-[#0B3A5C]">Paiements en ligne</p><p className="text-[13px] text-[#5F7085]">Éteint : aucun formulaire de paiement nulle part ; essai Clinique gratuit et activation des formules à la main par DocSoins.</p></div>
    <Switch checked={on} onCheckedChange={save} data-testid="admin-online-payments-switch" />
  </Card>;
};

const TrialDays = () => {
  const [days, setDays] = useState("");
  useEffect(() => { api.get("/admin/settings").then(({ data }) => setDays(String(data.clinic_trial_days || 60))).catch(() => {}); }, []);
  const save = () => api.patch("/admin/settings", { clinic_trial_days: Number(days) }).then(() => toast.success("Durée de l'essai enregistrée")).catch((e) => toast.error(errText(e)));
  return <Card className="flex flex-wrap items-end gap-3" testId="admin-clinic-trial-days">
    <Field label="Durée de l'essai gratuit Clinique (jours)"><input type="number" min={7} max={365} className={`${INPUT} w-32`} value={days} onChange={(e) => setDays(e.target.value)} data-testid="admin-trial-days" /></Field>
    <Btn kind="ghost" onClick={save} disabled={Number(days) < 7} data-testid="admin-trial-days-save">Enregistrer</Btn>
  </Card>;
};

const CreateForm = ({ onDone }) => {
  const [f, setF] = useState(EMPTY);
  const [err, setErr] = useState("");
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const create = async () => {
    setErr("");
    try { const { data } = await api.post("/admin/clinic-mode/clinics", { ...f, pilot_until: f.mode === "pilot" && f.pilot_until ? f.pilot_until : null }); toast.success(data.invite ? "Clinique créée, invitation envoyée au directeur" : "Clinique créée"); setF(EMPTY); onDone(); }
    catch (e) { setErr(errText(e)); }
  };
  return (
    <Card testId="admin-clinic-create" className="space-y-3">
      <h2 className="font-heading text-lg font-bold text-[#0B3A5C]">Créer une clinique</h2>
      <div className="grid sm:grid-cols-2 gap-3">
        <Field label="Nom"><input className={INPUT} value={f.name} onChange={set("name")} data-testid="admin-clinic-name" /></Field>
        <Field label="Téléphone"><input className={INPUT} value={f.phone} onChange={set("phone")} data-testid="admin-clinic-phone" /></Field>
        <Field label="Adresse"><input className={INPUT} value={f.address} onChange={set("address")} data-testid="admin-clinic-address" /></Field>
        <Field label="Ville"><input className={INPUT} value={f.city} onChange={set("city")} data-testid="admin-clinic-city" /></Field>
        <Field label="Pays"><input className={INPUT} value={f.country} onChange={set("country")} data-testid="admin-clinic-country" /></Field>
        <Field label="Fuseau horaire"><select className={INPUT} value={f.timezone} onChange={set("timezone")} data-testid="admin-clinic-tz">{TIMEZONES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></Field>
        <Field label="Nom du directeur"><input className={INPUT} value={f.director_name} onChange={set("director_name")} data-testid="admin-clinic-director-name" /></Field>
        <Field label="E-mail du directeur"><input type="email" className={INPUT} value={f.director_email} onChange={set("director_email")} data-testid="admin-clinic-director-email" /></Field>
        <Field label="Mode"><select className={INPUT} value={f.mode} onChange={set("mode")} data-testid="admin-clinic-billing-mode">{MODES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></Field>
        {f.mode === "pilot" && <Field label="Fin du pilote (facultatif)"><input type="date" className={INPUT} value={f.pilot_until} onChange={set("pilot_until")} data-testid="admin-clinic-pilot-until" /></Field>}
      </div>
      <ErrorText testId="admin-clinic-create-error">{err}</ErrorText>
      <Btn onClick={create} disabled={f.name.length < 2 || f.city.length < 2 || (f.director_email && (!f.director_email.includes("@") || f.director_name.length < 2))} data-testid="admin-clinic-create-submit">Créer la clinique</Btn>
    </Card>
  );
};

const DirectorInvite = ({ c, onDone }) => {
  const [f, setF] = useState({ name: "", email: "" });
  const [err, setErr] = useState("");
  const send = async () => {
    setErr("");
    try { await api.post(`/admin/clinic-mode/clinics/${c.id}/director`, f); toast.success("Invitation du directeur envoyée"); onDone(); }
    catch (e) { setErr(errText(e)); }
  };
  return (
    <div className="mt-3 space-y-2">
      <div className="flex flex-wrap gap-2">
        <input className={`${INPUT} sm:w-56`} placeholder="Nom du directeur" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} data-testid={`admin-director-name-${c.id}`} />
        <input className={`${INPUT} sm:w-64`} type="email" placeholder="E-mail du directeur" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} data-testid={`admin-director-email-${c.id}`} />
        <Btn onClick={send} disabled={f.name.length < 2 || !f.email.includes("@")} data-testid={`admin-director-send-${c.id}`}>Inviter le directeur</Btn>
      </div>
      <ErrorText testId={`admin-director-error-${c.id}`}>{err}</ErrorText>
    </div>
  );
};

const BILL = { active: "Actif", grace: "Période de grâce", read_only: "Lecture seule", none: "Sans abonnement Clinique" };

// Statut pilote : activé à la main, sans paiement, date de fin facultative.
const PilotControl = ({ c, onDone }) => {
  const b = c.billing || {};
  const [until, setUntil] = useState(b.pilot_until ? b.pilot_until.slice(0, 10) : "");
  const save = (mode) => api.put(`/admin/clinic-mode/clinics/${c.id}/billing`, { mode, pilot_until: mode === "pilot" && until ? until : null })
    .then(() => { toast.success(mode === "pilot" ? "Statut pilote enregistré" : "Retour à l'abonnement"); onDone(); }).catch((e) => toast.error(errText(e)));
  return <div className="mt-2 flex flex-wrap items-center gap-2 text-[13px]" data-testid={`admin-clinic-billing-${c.id}`}>
    <span className="rounded-full px-2.5 py-1 font-semibold bg-[#E8EEF9] text-[#1A52B8]">{b.mode === "demo" ? "Démonstration" : b.mode === "pilot" ? "Pilote" : b.mode === "trial" ? "Essai" : "Abonnement"} · {BILL[b.state] || ""}</span>
    <label className="flex items-center gap-1.5 text-[#34506B]">Fin du pilote (facultatif)<input type="date" value={until} onChange={(e) => setUntil(e.target.value)} className="min-h-[40px] rounded-lg border border-[#C4D2E4] px-2" data-testid={`admin-pilot-until-${c.id}`} /></label>
    <Btn kind="ghost" onClick={() => save("pilot")} data-testid={`admin-pilot-on-${c.id}`}>Passer en pilote</Btn>
    {b.mode === "pilot" && <Btn kind="ghost" onClick={() => save("subscription")} data-testid={`admin-pilot-off-${c.id}`}>Revenir à l&apos;abonnement</Btn>}
  </div>;
};

// Nombres de comptes par service : réglés ici seulement, jamais par la clinique.
const SeatsControl = ({ c, keys, labels, onDone }) => {
  const [s, setS] = useState(c.seats.limits);
  const save = () => api.put(`/admin/clinic-mode/clinics/${c.id}/seats`, { seats: Object.fromEntries(keys.map((k) => [k, Number(s[k])])) })
    .then(() => { toast.success("Nombres de comptes enregistrés"); onDone(); }).catch((e) => toast.error(errText(e)));
  return <div className="mt-2 flex flex-wrap items-end gap-2 text-[13px]" data-testid={`admin-clinic-seats-${c.id}`}>
    {keys.map((k) => <label key={k} className="flex flex-col text-[#34506B]">{labels[k]} <span className="text-[11px] text-[#5F7085]">{c.seats.used[k]} utilisée(s)</span>
      <input type="number" min={0} max={500} value={s[k]} onChange={(e) => setS({ ...s, [k]: e.target.value })} className="w-20 min-h-[40px] rounded-lg border border-[#C4D2E4] px-2" data-testid={`admin-seat-${c.id}-${k}`} /></label>)}
    <Btn kind="ghost" onClick={save} data-testid={`admin-seats-save-${c.id}`}>Enregistrer les nombres</Btn>
  </div>;
};

const SeatRequest = ({ r, onDone }) => {
  const [v, setV] = useState(r.wanted);
  const decide = (decision) => api.post(`/admin/clinic-mode/seat-requests/${r.id}`, { decision, value: decision === "accept" ? Number(v) : null })
    .then(() => { toast.success("Demande traitée, la clinique est prévenue"); onDone(); }).catch((e) => toast.error(errText(e)));
  return <div className="py-2.5 border-b border-[#EEF2F6] last:border-0 flex flex-wrap items-center gap-2 text-sm" data-testid={`admin-seat-request-${r.id}`}>
    <p className="flex-1 min-w-[220px] text-[#34506B]"><b className="text-[#0B3A5C]">{r.clinic_name}</b> · {r.service_label} : {r.current} vers {r.wanted} · {r.by_name}{r.message && <><br /><span className="text-[#5F7085]">{r.message}</span></>}</p>
    {r.status === "PENDING" ? <><input type="number" min={0} value={v} onChange={(e) => setV(e.target.value)} className="w-20 min-h-[40px] rounded-lg border border-[#C4D2E4] px-2" data-testid={`admin-seat-request-value-${r.id}`} />
      <Btn kind="ghost" onClick={() => decide("accept")} data-testid={`admin-seat-request-accept-${r.id}`}>{Number(v) === r.wanted ? "Accepter" : "Accepter avec ce nombre"}</Btn>
      <Btn kind="ghost" onClick={() => decide("refuse")} data-testid={`admin-seat-request-refuse-${r.id}`}>Refuser</Btn></>
      : <span className="text-[13px] text-[#5F7085]">{r.status === "REFUSED" ? "Refusée" : `Accordée : ${r.granted}`}</span>}
  </div>;
};

const SeatRequests = ({ onDone }) => {
  const [items, setItems] = useState([]);
  const load = () => api.get("/admin/clinic-mode/seat-requests").then(({ data }) => setItems(data.items)).catch(() => {});
  useEffect(() => { load(); }, []);
  if (!items.length) return null;
  return <Card testId="admin-seat-requests"><h2 className="font-heading text-lg font-bold text-[#0B3A5C] mb-1">Demandes d&apos;augmentation ({items.filter((i) => i.status === "PENDING").length} en attente)</h2>
    {items.map((r) => <SeatRequest key={r.id} r={r} onDone={() => { load(); onDone(); }} />)}</Card>;
};

export const AdminClinicMode = () => {
  const [d, setD] = useState(null);
  const load = () => api.get("/admin/clinic-mode").then(({ data }) => setD(data)).catch(() => setD({ enabled: false, clinics: [] }));
  useEffect(() => { load(); document.body.classList.add("clinic-space"); return () => document.body.classList.remove("clinic-space"); }, []);
  if (!d) return null;
  const toggle = (v) => api.put("/admin/clinic-mode", { enabled: v }).then(() => { toast.success(v ? "Mode Clinique activé" : "Mode Clinique désactivé"); load(); }).catch((e) => toast.error(errText(e)));
  return (
    <div className="space-y-5 max-w-4xl" data-testid="admin-clinic-mode">
      <Card className="flex items-center justify-between gap-4">
        <div><p className="font-semibold text-[#0B3A5C]">Mode DocSoins Clinique</p><p className="text-[13px] text-[#5F7085]">Désactivé : DocSoins fonctionne exactement comme avant pour les médecins, cabinets et patients.</p></div>
        <Switch checked={d.enabled} onCheckedChange={toggle} data-testid="admin-clinic-mode-switch" />
      </Card>
      <PaymentsSwitch />
      <TrialDays />
      <SeatRequests onDone={load} />
      <CreateForm onDone={load} />
      <Card testId="admin-clinic-list">
        <h2 className="font-heading text-lg font-bold text-[#0B3A5C] mb-1">Cliniques ({d.clinics.length})</h2>
        {!d.clinics.length && <p className="text-sm text-[#5F7085]">Aucune clinique pour l&apos;instant.</p>}
        {d.clinics.map((c) => (
          <div key={c.id} className="py-3 border-b border-[#EEF2F6] last:border-0" data-testid={`admin-clinic-${c.id}`}>
            <p className="font-semibold text-[#0B3A5C]">{c.name}</p>
            <p className="text-[13px] text-[#5F7085]">{[c.address, c.city, c.country].filter(Boolean).join(", ")} · {c.members} membre(s){c.pending_invites ? ` · ${c.pending_invites} invitation(s) en attente` : ""}</p>
            {c.members === 0 && !c.pending_invites && <DirectorInvite c={c} onDone={load} />}
            <PilotControl c={c} onDone={load} />
            <SeatsControl key={JSON.stringify(c.seats.limits)} c={c} keys={d.seat_keys} labels={d.seat_labels} onDone={load} />
          </div>))}
      </Card>
    </div>
  );
};
