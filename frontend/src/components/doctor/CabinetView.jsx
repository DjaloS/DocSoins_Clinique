import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Loader2 } from "lucide-react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { titleName } from "@/lib/format";
import { Switch } from "@/components/ui/switch";
import { SignaturePad } from "@/components/SignaturePad";
import { HoursTab } from "@/components/doctor/HoursTab";
import { PayTab } from "@/components/doctor/PayTab";
import { PhotoUpload } from "@/components/doctor/PhotoUpload";
import { VisibilityNotice } from "@/components/doctor/VisibilityNotice";
import { TeamPage } from "@/components/doctor/TeamPage";
import { useTeam } from "@/components/doctor/TeamPage";
import { PlanTab } from "@/components/doctor/PlanTab";
import { TwoFactorCard } from "@/components/TwoFactorCard";
import { PasswordInput } from "@/components/PasswordInput";
import { PublicPreview } from "@/components/doctor/PublicPreview";
import { useTemplates } from "@/components/rx/RxTemplates";
import { loadFamilies, drugFamily } from "@/lib/allergy";
import { posologyText, qtyLabel, emptyLine } from "@/lib/posology";
import { loadCatalog } from "@/lib/drugCatalog";
import { MedBuilder, updLine } from "@/components/rx/MedBuilder";
import SecuritySettings from "@/pages/SecuritySettings";

export const CAB_TABS = [["profil", "Profil"], ["signature", "Signature"], ["horaires", "Horaires"], ["encaissement", "Encaissement"], ["modeles", "Modèles"], ["forfait", "Forfait"], ["securite", "Sécurité"]];
const OLD = { tarifs: "encaissement", equipe: "forfait" };
const LANGS = [["Français"], ["Anglais"], ["Arabe"], ["Pular", "Poular"], ["Soussou"], ["Malinké"], ["Kissi"], ["Guerzé (Kpèlè)", "Guerzé"]];
const sortFr = (l) => [...l].sort((a, b) => a.localeCompare(b, "fr", { sensitivity: "base" }));
const FIELDS = ["name", "specialty", "secondary_specialties", "onmg_number", "address", "city", "district", "phone", "languages", "bio", "consultation_fee_gnf", "refund_deadline_hours"];
const card = "bg-white rounded-2xl border border-[#E3E9F0] shadow-[0_1px_2px_rgba(11,58,92,.04),0_6px_18px_rgba(11,58,92,.04)] p-5";
const input = "mt-1.5 w-full min-h-[44px] rounded-xl border-[1.5px] border-[#C4D2E4] bg-white px-3.5 text-sm text-[#0B3A5C] focus:outline-none focus:border-[#1F5FD1]";
const chip = (on) => `min-h-[40px] px-[15px] rounded-full border text-[13.5px] font-semibold disabled:opacity-40 ${on ? "bg-[#0B3A5C] border-[#0B3A5C] text-white" : "bg-white border-[#DCE4EE] text-[#0B3A5C]"}`;
const saveBtn = "inline-flex items-center gap-1.5 min-h-[44px] px-5 rounded-xl bg-[#1F5FD1] text-white text-sm font-semibold disabled:opacity-60";

const pick = (p) => Object.fromEntries(FIELDS.map((k) => [k, k === "languages" || k === "secondary_specialties" ? p[k] || [] : k === "consultation_fee_gnf" ? p[k] || 0 : k === "name" ? titleName(p.name) : k === "city" ? p.city || "Conakry" : k === "refund_deadline_hours" ? p[k] || 24 : p[k] || ""]));

const useSave = (profile, setProfile, onSaved) => {
  const [busy, setBusy] = useState(false);
  const save = async (patch) => {
    setBusy(true);
    try { const { data } = await api.patch("/doctors/me", { ...pick(profile), ...patch }); setProfile(data); onSaved(); toast.success("Modifications enregistrées"); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
    finally { setBusy(false); }
  };
  return [save, busy];
};

const Field = ({ label, children, className = "" }) => <label className={`block text-[13px] font-semibold text-[#0B3A5C] ${className}`}>{label}{children}</label>;

const ProfileSection = ({ profile, setProfile, meta, save, busy, refreshKey, clinic }) => {
  const { user, setUser } = useAuth();
  const [f, setF] = useState(pick(profile));
  useEffect(() => { setF((cur) => ({ ...cur, phone: profile.phone || "" })); }, [profile.phone]);
  const upd = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const toggleLang = (l) => setF({ ...f, languages: f.languages.includes(l) ? f.languages.filter((x) => x !== l) : [...f.languages, l] });
  const official = meta.specialties || [];
  const toggleSec = (s) => {
    if (f.secondary_specialties.includes(s)) { setF({ ...f, secondary_specialties: f.secondary_specialties.filter((x) => x !== s) }); return; }
    if (f.secondary_specialties.length >= 3) { toast.info("3 spécialités secondaires au plus"); return; }
    setF({ ...f, secondary_specialties: [...f.secondary_specialties, s] });
  };
  const onPhoto = (url) => { setProfile({ ...profile, photo_url: url }); setUser({ ...user, avatar_url: url }); };
  return (
    <section className="flex flex-col gap-4" data-testid="cabinet-profile">
      {!clinic && <VisibilityNotice doctorId={profile.id} refreshKey={refreshKey} />}
      <div className={card} data-testid="cabinet-photo-card">
        <PhotoUpload url={profile.photo_url} name={profile.name} onChange={onPhoto} />
      </div>
      <form className={`${card} grid sm:grid-cols-2 lg:grid-cols-4 gap-4`} onSubmit={(e) => { e.preventDefault(); save({ ...f, languages: sortFr(f.languages), consultation_fee_gnf: Number(f.consultation_fee_gnf) || 0 }); }}>
        <Field label="Nom affiché"><input className={input} value={f.name} onChange={upd("name")} required minLength={2} data-testid="profile-name" /></Field>
        <Field label="Spécialité"><select className={input} value={official.includes(f.specialty) ? f.specialty : ""} required onChange={(e) => setF({ ...f, specialty: e.target.value, secondary_specialties: f.secondary_specialties.filter((x) => x !== e.target.value) })} data-testid="profile-specialty">
          <option value="" disabled>Choisir dans la liste officielle</option>{official.map((s) => <option key={s}>{s}</option>)}</select></Field>
        <Field label="Adresse"><input className={input} value={f.address} onChange={upd("address")} data-testid="profile-address" /></Field>
        {!clinic && <Field label="Tarif de la consultation"><input type="number" min={0} step={1000} className={input} value={f.consultation_fee_gnf || ""} onChange={upd("consultation_fee_gnf")} placeholder="Ex. 30 000" data-testid="profile-fee" /></Field>}
        <Field label="Téléphone du cabinet (+224)"><input className={input} type="tel" value={f.phone} onChange={upd("phone")} placeholder="6XX XX XX XX" data-testid="profile-phone" /></Field>
        <Field label="Ville"><select className={input} value={f.city} onChange={(e) => setF({ ...f, city: e.target.value, district: "" })} data-testid="profile-city">
          {[...new Set([f.city, ...(meta.cities || [])])].filter(Boolean).map((s) => <option key={s}>{s}</option>)}</select></Field>
        {f.city === "Conakry" ? <Field label="Commune ou quartier"><select className={input} value={f.district} onChange={upd("district")} required data-testid="profile-district">
          <option value="">Choisir</option>{[...new Set([f.district, ...(meta.districts || [])])].filter(Boolean).map((s) => <option key={s}>{s}</option>)}</select></Field>
          : <Field label="Quartier"><input className={input} value={f.district} onChange={upd("district")} maxLength={60} required data-testid="profile-district" /></Field>}
        <Field label="Numéro d'inscription à l'Ordre"><input className={input} value={f.onmg_number} onChange={upd("onmg_number")} data-testid="profile-onmg" />
          <span className="block text-[12px] font-normal text-[#5B6E85] mt-1" data-testid="profile-onmg-hint">Ordre national des médecins de Guinée (ONMG) ou du Sénégal (ONMS). Jamais affiché aux patients.</span></Field>
        <fieldset className="sm:col-span-2 lg:col-span-4" data-testid="profile-secondary"><legend className="text-[13px] font-semibold mb-2">Spécialités secondaires (3 au plus, vérifiées par DocSoins)</legend>
          <div className="flex flex-wrap gap-2">{official.filter((s) => s !== f.specialty).map((s) => { const on = f.secondary_specialties.includes(s); return (
            <button key={s} type="button" onClick={() => toggleSec(s)} aria-pressed={on} className={chip(on)} data-testid={`profile-secondary-${s}`}>{s}</button>); })}</div>
        </fieldset>
        <fieldset className="sm:col-span-2 lg:col-span-4" data-testid="profile-languages"><legend className="text-[13px] font-semibold mb-2">Langues de consultation</legend>
          <div className="flex flex-wrap gap-2">{LANGS.map(([v, l]) => <button key={v} type="button" onClick={() => toggleLang(v)} aria-pressed={f.languages.includes(v)} className={chip(f.languages.includes(v))} data-testid={`profile-lang-${l || v}`}>{l || v}</button>)}</div>
        </fieldset>
        <Field label="Présentation courte" className="sm:col-span-2 lg:col-span-4"><textarea className={`${input} py-2 min-h-[80px]`} maxLength={600} value={f.bio} onChange={upd("bio")} data-testid="profile-bio" /></Field>
        <div className="sm:col-span-2 lg:col-span-4 flex flex-wrap items-center gap-x-8 gap-y-3 text-sm">
          <label className="flex items-center gap-2.5"><Switch checked disabled aria-label="Consultations au cabinet" data-testid="profile-switch-cabinet" />Consultations au cabinet</label>
          <label className="flex items-center gap-2.5"><Switch checked={false} disabled aria-label="Téléconsultation vidéo" data-testid="profile-switch-video" />Téléconsultation vidéo
            <span className="rounded-full bg-[#FFE7B0] text-[#0B3A5C] text-[11.5px] font-semibold px-2 py-0.5">Bientôt</span></label>
          <button type="submit" disabled={busy} className={`${saveBtn} ml-auto`} data-testid="profile-save">{busy && <Loader2 className="w-4 h-4 animate-spin" />}Enregistrer</button>
        </div>
      </form>
    </section>
  );
};

const SignatureTab = ({ onSaved }) => (
  <section className={`${card} max-w-[640px]`} data-testid="cabinet-signature">
    <SignaturePad onSaved={onSaved} />
  </section>
);

const RISK = { penicillines: "une pénicilline", sulfamides: "un sulfamide", ains: "de l'aspirine ou un anti-inflammatoire" };

const ModelEditor = ({ t, onSaved, onCancel }) => {
  const [lines, setLines] = useState(() => t.items.map((m) => updLine({ ...emptyLine(), ...m, intakes: { ...emptyLine().intakes, ...(m.intakes || {}) }, boxes_edited: !!m.boxes }, {})));
  const [cur, setCur] = useState(emptyLine);
  const [adding, setAdding] = useState(false);
  const [catalog, setCatalog] = useState([]);
  const [busy, setBusy] = useState(false);
  useEffect(() => { loadCatalog().then(({ items }) => setCatalog(items)).catch(() => {}); }, []);
  const add = () => { if (!cur.name) return; setLines([...lines, cur]); setCur(emptyLine()); setAdding(false); };
  const change = (m, i) => { setCur(updLine({ ...emptyLine(), ...m, intakes: { ...emptyLine().intakes, ...(m.intakes || {}) } }, {})); setLines(lines.filter((_, j) => j !== i)); setAdding(true); };
  const save = async () => {
    setBusy(true);
    const items = lines.map(({ quantity_edited: _q, boxes_edited: _b, ...l }) => l);
    try { await api.patch(`/drugs/templates/${t.id}`, { items }); onSaved(items); toast.success("Modèle enregistré"); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); } finally { setBusy(false); }
  };
  return (
    <div className="mt-3 flex flex-col gap-3" data-testid={`model-editor-${t.id}`}>
      {lines.map((m, i) => (
        <div key={`${m.name}-${i}`} className="flex flex-wrap items-center gap-3 px-3.5 py-3 bg-[#F4F8FF] rounded-xl text-sm" data-testid={`model-edit-med-${i}`}>
          <span className="w-7 h-7 rounded-lg bg-white flex items-center justify-center font-bold text-[12.5px] text-[#1F5FD1]">{i + 1}</span>
          <div className="flex-1 min-w-[10rem]"><b>{m.name}</b><p className="text-[13px] text-[#5B6E85]">{posologyText(m) || m.dosage}</p></div>
          {qtyLabel(m) && <span className="rounded-full bg-[#E8EEF9] text-[#1A52B8] text-[12.5px] font-semibold px-2.5 py-1" data-testid={`model-edit-qty-${i}`}>{qtyLabel(m)}</span>}
          <button type="button" onClick={() => change(m, i)} className="text-sm font-semibold text-[#1F5FD1] min-h-[36px]" data-testid={`model-edit-change-${i}`}>Modifier</button>
          <button type="button" onClick={() => setLines(lines.filter((_, j) => j !== i))} className="text-sm font-semibold text-[#B02E24] min-h-[36px]" data-testid={`model-edit-remove-${i}`}>Retirer</button>
        </div>))}
      {adding ? <MedBuilder cur={cur} setCur={setCur} catalog={catalog} favorites={[]} onToggleFav={() => {}} onAdd={add} />
        : <button type="button" onClick={() => setAdding(true)} className="self-start text-sm font-semibold text-[#1F5FD1] min-h-[40px]" data-testid={`model-edit-add-${t.id}`}>+ Ajouter un médicament</button>}
      <div className="flex flex-wrap gap-2.5 justify-end">
        <button type="button" onClick={onCancel} className="min-h-[44px] px-4 rounded-xl border-[1.5px] border-[#C4D2E4] text-sm font-semibold" data-testid={`model-edit-cancel-${t.id}`}>Annuler</button>
        <button type="button" onClick={save} disabled={busy || !lines.length} className={saveBtn} data-testid={`model-edit-save-${t.id}`}>{busy && <Loader2 className="w-4 h-4 animate-spin" />}Enregistrer le modèle</button>
      </div>
    </div>
  );
};

const ModelRow = ({ t, families, onDelete, onRename, onItems }) => {
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState(false);
  const [edit, setEdit] = useState(false);
  const [name, setName] = useState(t.name);
  const fam = t.items.map((i) => drugFamily(i, {}, families)?.key).find((k) => RISK[k]);
  const n = t.items.length;
  return (
    <div className="py-3 border-t border-[#EEF2F6] mt-2" data-testid={`model-row-${t.id}`}>
      <div className="flex flex-wrap items-center gap-3">
        <div className="flex-1 min-w-[12rem]">
          {edit ? <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); onRename(t, name.trim()).then((ok) => ok && setEdit(false)); }}>
            <input autoFocus value={name} onChange={(e) => setName(e.target.value)} className={`${input} !mt-0`} data-testid={`model-name-${t.id}`} />
            <button type="submit" disabled={name.trim().length < 2} className={saveBtn} data-testid={`model-rename-save-${t.id}`}>OK</button></form>
            : <><b className="text-sm">{t.name}</b><p className="text-[12.5px] text-[#5B6E85]">{n} médicament{n > 1 ? "s" : ""}, utilisé {t.uses || 0} fois</p></>}
        </div>
        <button type="button" onClick={() => setOpen(!open)} className="text-sm font-semibold text-[#1F5FD1] min-h-[40px]" data-testid={`model-view-${t.id}`}>{open ? "Masquer" : "Voir"}</button>
        <button type="button" onClick={() => setEdit(!edit)} className="text-sm font-semibold text-[#1F5FD1] min-h-[40px]" data-testid={`model-rename-${t.id}`}>Renommer</button>
        <button type="button" onClick={() => onDelete(t)} className="text-sm font-semibold text-[#B02E24] min-h-[40px]" data-testid={`model-delete-${t.id}`}>Supprimer</button>
      </div>
      {fam && <p className="text-[12.5px] text-[#5B6E85] mt-1" data-testid={`model-risk-${t.id}`}>Contient {RISK[fam]} : l&apos;alerte allergie s&apos;applique si le patient y est allergique.</p>}
      {open && !editing && <div className="mt-2 flex flex-col gap-2" data-testid={`model-detail-${t.id}`}>{t.items.map((m0, i) => { const m = updLine({ ...emptyLine(), ...m0, intakes: { ...emptyLine().intakes, ...(m0.intakes || {}) }, boxes_edited: !!m0.boxes }, {}); return (
        <div key={i} className="flex flex-wrap items-center gap-3 px-3.5 py-3 bg-[#F4F8FF] rounded-xl text-sm">
          <span className="w-7 h-7 rounded-lg bg-white flex items-center justify-center font-bold text-[12.5px] text-[#1F5FD1]">{i + 1}</span>
          <div className="flex-1 min-w-[10rem]"><b>{m.name}</b><p className="text-[13px] text-[#5B6E85]">{posologyText(m) || m.dosage}</p></div>
          {qtyLabel(m) && <span className="rounded-full bg-[#E8EEF9] text-[#1A52B8] text-[12.5px] font-semibold px-2.5 py-1">{qtyLabel(m)}</span>}
        </div>); })}
        <button type="button" onClick={() => setEditing(true)} className="self-start text-sm font-semibold text-[#1F5FD1] min-h-[40px]" data-testid={`model-edit-${t.id}`}>Modifier les médicaments</button></div>}
      {open && editing && <ModelEditor t={t} onCancel={() => setEditing(false)} onSaved={(items) => { onItems(t, items); setEditing(false); }} />}
    </div>
  );
};

const ModelsTab = () => {
  const [list, store] = useTemplates();
  const [families, setFamilies] = useState([]);
  useEffect(() => { api.get("/drugs/templates").then(({ data }) => store(data.items)).catch(() => {}); loadFamilies().then(setFamilies); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const del = async (t) => {
    if (!window.confirm(`Supprimer le modèle « ${t.name} » ?`)) return;
    try { await api.delete(`/drugs/templates/${t.id}`); store(list.filter((x) => x.id !== t.id)); toast.success("Modèle supprimé"); } catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
  };
  const rename = async (t, name) => {
    try { await api.patch(`/drugs/templates/${t.id}`, { name }); store(list.map((x) => (x.id === t.id ? { ...x, name } : x))); toast.success("Modèle renommé"); return true; }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); return false; }
  };
  return (
    <section className={`${card} max-w-[760px]`} data-testid="cabinet-models">
      <p className="text-base font-semibold">Mes modèles d&apos;ordonnance</p>
      <p className="text-[13px] text-[#5B6E85] mt-1">Créez un modèle depuis une ordonnance, avec « + Enregistrer comme modèle ».</p>
      {list.map((t) => <ModelRow key={t.id} t={t} families={families} onDelete={del} onRename={rename} onItems={(x, items) => store(list.map((y) => (y.id === x.id ? { ...y, items } : y)))} />)}
      {!list.length && <p className="text-sm text-[#5B6E85] mt-3">Aucun modèle pour l&apos;instant.</p>}
    </section>
  );
};

const PasswordCard = () => {
  const { setUser } = useAuth();
  const [cur, setCur] = useState("");
  const [pw, setPw] = useState("");
  const [busy, setBusy] = useState(false);
  const ok = pw.length >= 8 && /\d/.test(pw) && cur;
  const submit = async (e) => {
    e.preventDefault(); setBusy(true);
    try { const { data } = await api.post("/auth/change-password", { current_password: cur, new_password: pw }); setUser(data); setCur(""); setPw(""); toast.success("Mot de passe changé"); }
    catch (er) { toast.error(formatApiErrorDetail(er.response?.data?.detail)); } finally { setBusy(false); }
  };
  return (
    <form onSubmit={submit} className={`${card} flex flex-col gap-3`} data-testid="password-card">
      <p className="text-base font-semibold">Mot de passe</p>
      <Field label="Mot de passe actuel"><PasswordInput value={cur} onChange={(e) => setCur(e.target.value)} autoComplete="current-password" data-testid="password-current" /></Field>
      <Field label="Nouveau mot de passe"><PasswordInput value={pw} onChange={(e) => setPw(e.target.value)} autoComplete="new-password" data-testid="password-new" />
        <span className="block text-[12px] font-normal text-[#5B6E85] mt-1" data-testid="password-hint">8 caractères minimum, avec un chiffre</span></Field>
      <button type="submit" disabled={!ok || busy} className={`${saveBtn} justify-center`} data-testid="password-save">{busy && <Loader2 className="w-4 h-4 animate-spin" />}Changer le mot de passe</button>
    </form>
  );
};

const SecretariatCard = ({ onPlan }) => {
  const [d] = useTeam();
  const plan = d?.plan_name === "ESSAI" ? "d'essai" : d?.plan_label;
  const n = d?.plan_seats || 0;
  const msg = !d?.plan_label ? "" : d.plan_mode === "included" && n ? `Votre formule ${plan} comprend ${n} place${n > 1 ? "s" : ""} de secrétariat.`
    : d.plan_mode === "addon" ? `Option disponible avec votre formule ${plan}.` : d.upgrade_plan ? `Disponible avec la formule ${d.upgrade_plan}.` : "";
  return (
    <section className={card} data-testid="secretariat-card">
      <p className="text-base font-semibold">Mon secrétariat</p>
      <p className="text-[13px] text-[#5B6E85] mt-0.5">Le secrétariat ne voit jamais le contenu médical.</p>
      <div className="mb-3" />
      {d && d.active === false && !(d.members || []).length
        ? <p className="text-sm" data-testid="secretariat-unavailable">{msg} <button type="button" onClick={onPlan} className="font-semibold text-[#1F5FD1] min-h-[40px]" data-testid="secretariat-plan-link">Voir le forfait</button></p>
        : <div className="[&_h1]:hidden [&_[data-testid=team-back]]:!hidden"><TeamPage /></div>}
    </section>
  );
};

const SecurityTab = ({ onPlan }) => (
  <div className="flex flex-col gap-4" data-testid="cabinet-security">
    <div className="grid lg:grid-cols-2 gap-4 items-start"><TwoFactorCard /><PasswordCard /></div>
    <SecretariatCard onPlan={onPlan} />
    <div className="[&_h1]:!text-base [&_h1]:!font-semibold [&>div]:!max-w-none"><SecuritySettings noMfa /></div>
  </div>
);

// « Mon cabinet » : en-tête, onglets (défilement latéral sur téléphone), aperçu de la fiche publique.
export const CabinetView = ({ profile, setProfile, onSignatureSaved, clinic }) => {
  const tabs = clinic ? CAB_TABS.filter(([k]) => !["encaissement", "forfait"].includes(k)) : CAB_TABS;
  const [meta, setMeta] = useState({});
  const [refreshKey, setRefreshKey] = useState(0);
  const [params, setParams] = useSearchParams();
  const [save, busy] = useSave(profile, setProfile, () => setRefreshKey((n) => n + 1));
  useEffect(() => { api.get("/doctors/meta").then(({ data }) => setMeta(data)).catch(() => {}); }, []);
  const raw = params.get("s") || "profil";
  const tab = tabs.some(([k]) => k === raw) ? raw : (tabs.some(([k]) => k === OLD[raw]) && OLD[raw]) || "profil";
  const preview = params.get("apercu") === "1";
  const bar = useRef(null);
  const go = (k) => setParams({ v: "cabinet", s: k });
  useEffect(() => { bar.current?.querySelector(`[data-testid=cabinet-tab-${tab}]`)?.scrollIntoView({ inline: "nearest", block: "nearest" }); }, [tab]);
  if (preview) return <PublicPreview doctorId={profile.id} profile={profile} onBack={() => (window.history.state?.idx > 0 ? window.history.back() : setParams({ v: "cabinet", s: tab }, { replace: true }))} onEdit={() => setParams({ v: "cabinet", s: "profil" }, { replace: true })} />;
  return (
    <div className="text-[#0B3A5C] min-w-0" data-testid="cabinet-view">
      <div className="flex flex-col sm:flex-row sm:items-center gap-3 mb-3">
        <h1 className="text-2xl sm:text-[28px] font-semibold sm:flex-1 whitespace-nowrap">Mon cabinet</h1>
        <button type="button" onClick={() => setParams({ v: "cabinet", s: tab, apercu: "1" })} className="w-full sm:w-auto min-h-[44px] px-4 rounded-xl border-[1.5px] border-[#C4D2E4] bg-white text-sm font-semibold" data-testid="cabinet-public-preview-btn">Voir ma fiche publique</button>
      </div>
      <nav ref={bar} className="flex gap-1 overflow-x-auto no-scrollbar border-b border-[#E3E9F0] mb-4" data-testid="cabinet-tabs">
        {tabs.map(([k, l]) => <button key={k} type="button" onClick={() => go(k)} aria-current={tab === k ? "page" : undefined}
          className={`shrink-0 min-h-[44px] px-3 text-sm whitespace-nowrap border-b-2 -mb-px ${tab === k ? "border-[#1F5FD1] text-[#1F5FD1]" : "border-transparent text-[#5B6E85]"} font-semibold`} data-testid={`cabinet-tab-${k}`}>{l}</button>)}
      </nav>
      {tab === "profil" && <ProfileSection clinic={clinic} profile={profile} setProfile={setProfile} meta={meta} save={save} busy={busy} refreshKey={refreshKey} />}
      {tab === "signature" && <SignatureTab onSaved={onSignatureSaved} />}
      {tab === "horaires" && <HoursTab doctorId={profile.id} />}
      {tab === "encaissement" && <PayTab />}
      {tab === "modeles" && <ModelsTab />}
      {tab === "forfait" && <div data-testid="cabinet-plan"><PlanTab /></div>}
      {tab === "securite" && <SecurityTab onPlan={() => go(clinic ? "profil" : "forfait")} />}
    </div>
  );
};
