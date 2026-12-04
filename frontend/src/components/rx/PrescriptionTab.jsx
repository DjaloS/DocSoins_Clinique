import { useEffect, useMemo, useState } from "react";
import { Plus, Stethoscope, Loader2, X, Baby, HeartPulse, Eye } from "lucide-react";
import { toast } from "sonner";
import api from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { Textarea } from "@/components/ui/textarea";
import { FindPatient } from "@/components/FindPatient";
import { PatientPicker } from "@/components/PatientPicker";
import { RxLine, RxLineSummary } from "@/components/rx/RxLine";
import { RxAlerts, RxInteractionsNote } from "@/components/rx/RxAlerts";
import { RxTemplatesMenu, RxSaveTemplate } from "@/components/rx/RxTemplates";
import { RxPreview } from "@/components/rx/RxPreview";
import { Sheet, SheetContent, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { RxHistory, RxActions, RxStatusBadge } from "@/components/rx/RxHistory";
import { AccessRequest } from "@/components/EmergencyAccess";
import { loadCatalog } from "@/lib/drugCatalog";
import { emptyLine, autoQuantity, autoBoxes, computeAlerts, ageYears, weightKg, lineSummary, needsQty } from "@/lib/posology";
import { enqueuePrescription } from "@/lib/offlineQueue";
import { flush as flushSync, loadPending, subscribe as onSync } from "@/lib/syncManager";

const FAV = "guidoc_rx_favorites";
const sel = "h-11 w-full rounded-xl border border-[#E2E8F0] px-3 text-sm bg-white";
const fromItems = (items) => items.map((i) => ({ ...emptyLine(), ...i, intakes: { ...emptyLine().intakes, ...(i.intakes || {}) }, quantity_edited: false, boxes_edited: !!i.boxes }));

const PatientSummary = ({ name, record }) => {
  const age = ageYears(record?.patient_birth_date);
  const w = weightKg(record);
  return (
    <div className="rounded-2xl bg-[#F6FAF7] border border-[#CFE3D8] p-3 mb-4 text-sm space-y-1" data-testid="rx-patient-summary">
      <p className="font-semibold text-[#1A2E26]" data-testid="rx-selected-patient">Ordonnance pour : {name}</p>
      <p className="text-[#5A6E65]" data-testid="rx-summary-age-weight">{age !== null ? `${age} an${age > 1 ? "s" : ""}` : "Âge non renseigné"} · {w ? `${w} kg` : "Poids non renseigné"}</p>
      {record?.allergies?.length > 0 && <p className="text-[#C92A2A]" data-testid="rx-summary-allergies">Allergies : {record.allergies.join(", ")}</p>}
      <div className="flex flex-wrap gap-1.5">
        {age !== null && age < 15 && <span className="inline-flex items-center gap-1 text-[11px] bg-[#EEF4FB] text-[#1A4FA0] rounded-full px-2 py-0.5"><Baby className="w-3 h-3" />Enfant</span>}
        {record?.pregnant && <span className="inline-flex items-center gap-1 text-[11px] bg-[#FDECF3] text-[#A0265A] rounded-full px-2 py-0.5"><HeartPulse className="w-3 h-3" />Enceinte</span>}
        {record?.breastfeeding && <span className="text-[11px] bg-[#FDECF3] text-[#A0265A] rounded-full px-2 py-0.5">Allaitement</span>}
      </div>
    </div>
  );
};

const RxOptions = ({ validity, setValidity, renewals, setRenewals }) => (
  <div className="grid grid-cols-2 gap-2 mb-4">
    <label><span className="text-sm font-medium text-[#0B3A5C]">Validité</span>
      <select className={sel} value={validity} onChange={(e) => setValidity(Number(e.target.value))} data-testid="rx-validity">
        {[30, 60, 90, 180, 365].map((n) => <option key={n} value={n}>{n === 365 ? "1 an" : `${n} jours`}</option>)}
      </select>
    </label>
    <label><span className="text-sm font-medium text-[#0B3A5C]">Renouvellements</span>
      <select className={sel} value={renewals} onChange={(e) => setRenewals(Number(e.target.value))} data-testid="rx-renewals">
        {[0, 1, 2, 3, 4, 5, 6].map((n) => <option key={n} value={n}>{n === 0 ? "Aucun" : `${n} fois`}</option>)}
      </select>
    </label>
  </div>
);

export const PrescriptionTab = ({ patients, patientId, patientName, onSelectPatient, lastRx, embedded = false, onQueued, pendingRef = null, reviseRx = null, draft = null, onDraft }) => {
  const { user } = useAuth();
  const [catalog, setCatalog] = useState([]);
  const [meta, setMeta] = useState({ count: 0, interactions_configured: false });
  const [favorites, setFavorites] = useState(() => JSON.parse(localStorage.getItem(FAV) || "[]"));
  const [record, setRecord] = useState(null);
  const [lines, setLines] = useState(() => (draft?.lines?.length ? draft.lines : [emptyLine()]));
  const [notes, setNotes] = useState(draft?.notes || "");
  const [validity, setValidity] = useState(draft?.validity || 90);
  const [renewals, setRenewals] = useState(draft?.renewals || 0);
  const [renewOf, setRenewOf] = useState(null);
  const [acked, setAcked] = useState([]);
  const [replaces, setReplaces] = useState(null);
  const [saving, setSaving] = useState(false);
  const [hiddenLast, setHiddenLast] = useState(null);
  const [reload, setReload] = useState(0);
  const [editing, setEditing] = useState(0);
  const [preview, setPreview] = useState(false);
  const [resumeRef, setResumeRef] = useState(null);
  const [queued, setQueued] = useState([]);
  useEffect(() => onSync((st) => setQueued(st.items.filter((i) => i.kind === "rx" && i.failed))), []);
  // Ordonnance en cours de saisie remontée au brouillon de consultation (reprise sur un autre appareil).
  useEffect(() => { onDraft?.(lines.some((l) => l.name) || notes ? { lines, notes, validity, renewals } : null); }, [lines, notes, validity, renewals]); // eslint-disable-line react-hooks/exhaustive-deps

  const resume = (ref) => loadPending(ref).then((p) => {
    if (!p || p.patient_id !== patientId) return;
    setLines(fromItems(p.items || [])); setEditing(-1); setNotes(p.notes || ""); setValidity(p.validity_days || 90); setRenewals(p.renewals || 0);
    setRenewOf(p.renew_of || null); setResumeRef(ref);
    setReplaces(null);
    if (p.replaces_id) api.get(`/prescriptions/${p.replaces_id}/document`).then(({ data }) => setReplaces(data)).catch(() => setReplaces({ id: p.replaces_id, code: "l'ancienne version", version: "?" }));
    toast.success("Ordonnance en attente rechargée : vérifiez puis validez et signez");
  }).catch(() => {});
  useEffect(() => { if (pendingRef) resume(pendingRef); }, [pendingRef, patientId]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (reviseRx) revise(reviseRx); }, [reviseRx?.id]); // eslint-disable-line react-hooks/exhaustive-deps
  const toSign = queued.filter((i) => i.patientId === patientId && i.ref !== resumeRef);

  useEffect(() => {
    loadCatalog().then(({ items, meta: m }) => { setCatalog(items); setMeta(m); }).catch(() => {});
    api.get("/drugs/favorites").then(({ data }) => { setFavorites(data.keys); localStorage.setItem(FAV, JSON.stringify(data.keys)); }).catch(() => {});
  }, []);

  useEffect(() => {
    setRecord(null);
    if (!patientId) return;
    api.get(`/records/${patientId}`).then(({ data }) => setRecord(data))
      .catch((e) => setRecord(e.response?.status === 403 ? { noCare: true, allergies: [], vitals: {} } : { allergies: [], vitals: {}, offline: true }));
  }, [patientId, reload]);

  const alerts = useMemo(() => computeAlerts(lines, record), [lines, record]);
  const byId = useMemo(() => Object.fromEntries(catalog.map((d) => [d.id, d])), [catalog]);
  const age = ageYears(record?.patient_birth_date);
  const weight = weightKg(record);

  const toggleFav = (id) => {
    const next = favorites.includes(id) ? favorites.filter((f) => f !== id) : [...favorites, id];
    setFavorites(next); localStorage.setItem(FAV, JSON.stringify(next));
    api.put("/drugs/favorites", { keys: next }).catch(() => {});
  };
  const updLine = (idx, patch) => setLines((ls) => ls.map((l, i) => {
    if (i !== idx) return l;
    const m = { ...l, ...patch };
    const q = m.quantity_edited ? m : { ...m, quantity: autoQuantity(m) };
    return q.boxes_edited ? q : { ...q, boxes: autoBoxes(q) };
  }));
  const ack = (id, on) => setAcked((a) => (on ? [...a, id] : a.filter((x) => x !== id)));
  const reset = () => { setResumeRef(null); setLines([emptyLine()]); setEditing(0); setNotes(""); setAcked([]); setReplaces(null); setRenewals(0); setValidity(90); };
  const load = (items, n, msg) => { setLines(fromItems(items)); setEditing(-1); setNotes(n || ""); setAcked([]); toast.success(msg); };
  const addLine = () => { setLines((ls) => [...ls.filter((l) => l.name), emptyLine()]); setEditing(lines.filter((l) => l.name).length); };
  const removeLine = (idx) => { const next = lines.filter((_, i) => i !== idx); setLines(next.length ? next : [emptyLine()]); setEditing(next.length ? -1 : 0); };
  const renew = (rx) => { setReplaces(null); setRenewOf(rx.id); load(rx.items, rx.notes, "Ordonnance recopiée : vérifiez puis validez"); };
  const revise = (rx) => { setReplaces(rx); setHiddenLast(rx.id); setRenewals(rx.renewals || 0); load(rx.items, rx.notes, `Correction de ${rx.code} : la nouvelle version annulera l'ancienne`); };

  const save = async () => {
    if (!patientId) { toast.error("Veuillez choisir un patient dans la liste"); return; }
    const items = lines.filter((l) => l.name).map(({ quantity_edited: _q, boxes_edited: _b, ...l }) => l);
    if (!items.length) { toast.error("Ajoutez au moins un médicament"); return; }
    const noQty = items.find(needsQty);
    if (noQty) { toast.error(`Indiquez la quantité à délivrer pour ${noQty.name}`); return; }
    if (!alerts.every((a) => acked.includes(a.id))) { toast.error("Cochez « J'ai pris connaissance » sur chaque alerte"); return; }
    setSaving(true);
    if (navigator.onLine) {
      const [sig, me] = await Promise.all([api.get("/doctors/me/signature").catch(() => null), api.get("/doctors/me").catch(() => null)]);
      const missing = [sig && !sig.data?.data_url && "votre signature", me && !me.data?.onmg_number && "votre n° d'Ordre"].filter(Boolean);
      if (missing.length) { setSaving(false); toast.error(`Pour signer, ajoutez ${missing.join(" et ")} dans Mon cabinet.`); return; }
    }
    try {
      // Offline-first : chiffrement local (IndexedDB) puis synchronisation en arrière-plan.
      const clientRef = resumeRef || crypto.randomUUID();
      await enqueuePrescription(user.id, {
        client_ref: clientRef, patient_id: patientId, patient_name: patientName || "Patient",
        items, notes, validity_days: validity, renewals, patient_weight: weight ? String(weight) : null,
        alerts_ack: alerts.map((a) => a.id), replaces_id: replaces?.id || null, renew_of: replaces ? null : renewOf,
      });
      onQueued?.(clientRef, items.map(lineSummary).join(" ; "));
      toast.success(navigator.onLine ? "Ordonnance enregistrée (chiffrée). Envoi en cours." : "Hors-ligne : ordonnance enregistrée localement (chiffrée)");
      reset(); flushSync();
    } catch { toast.error("Impossible d'enregistrer l'ordonnance localement. Vérifiez votre connexion puis réessayez."); }
    finally { setSaving(false); }
  };

  return (
    <div className={embedded ? "" : "bg-white rounded-2xl border border-[#E2E8F0] p-3 sm:p-5 max-w-5xl"} data-testid="rx-tab">
      {!embedded && <FindPatient onSelect={onSelectPatient} />}
      {!embedded && <div className="mb-4"><PatientPicker patients={patients} value={patientId} onChange={onSelectPatient} testId="rx-patient-select" /></div>}
      {patientId && !embedded && (record?.noCare || record?.limited) && <AccessRequest patientId={patientId} limited={!!record?.limited} onGranted={() => setReload((n) => n + 1)} />}
      {patientId && !embedded && <PatientSummary name={patientName} record={record} />}
      {toSign.map((i) => (
        <div key={i.ref} className="flex flex-wrap items-center gap-2 rounded-xl border border-[#F2A516] bg-[#FFF8EA] p-3 mb-3 text-sm text-[#0B3A5C]" data-testid={`rx-pending-${i.ref}`}>
          <span className="flex-1">Ordonnance à signer du {new Date(i.createdAt).toLocaleString("fr-FR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" })}</span>
          <button type="button" onClick={() => resume(i.ref)} className="min-h-[40px] px-3 rounded-lg bg-[#1F5FD1] text-white text-xs font-semibold" data-testid={`rx-pending-open-${i.ref}`}>Ouvrir et signer</button>
        </div>
      ))}
      {resumeRef && <p className="rounded-xl bg-[#FFF4DC] text-[#0B3A5C] text-sm p-3 mb-4" data-testid="rx-resume-banner">Ordonnance en attente rechargée : vérifiez puis cliquez sur « {replaces ? "Valider la nouvelle version" : "Valider et signer"} ».</p>}
      {replaces && (
        <div className="flex items-center gap-2 rounded-xl bg-[#FFF4DB] text-[#8A5A00] text-sm p-3 mb-4" data-testid="rx-revise-banner">
          <span className="flex-1">Correction de {replaces.code} (v{replaces.version}) : la validation créera une nouvelle version et annulera l&apos;ancienne.</span>
          <button type="button" aria-label="Abandonner la correction" className="w-11 h-11 flex items-center justify-center" onClick={reset}><X className="w-4 h-4" /></button>
        </div>
      )}
      <div className="flex flex-wrap items-center gap-2 mb-3">
        <RxTemplatesMenu onApply={(t) => load(t.items, t.notes, `Modèle « ${t.name} » appliqué : vérifiez puis validez`)} />
        <button type="button" onClick={() => setPreview(true)} className="min-[1200px]:hidden inline-flex items-center gap-1.5 px-4 min-h-[44px] rounded-xl border border-[#1F5FD1] text-sm font-semibold text-[#1F5FD1] whitespace-nowrap" data-testid="rx-preview-btn"><Eye className="w-4 h-4" />Voir l&apos;aperçu</button>
      </div>
      {meta.count === 0 && <p className="text-sm text-[#5B6B7A] mb-3" data-testid="rx-catalog-empty">Base de médicaments non importée : saisissez librement le médicament (marqué « hors base »).</p>}
      <div className="min-[1200px]:grid min-[1200px]:grid-cols-[minmax(600px,1fr)_340px] min-[1200px]:gap-5">
      <div className="min-w-0" data-testid="rx-form-column">
      <Sheet open={preview} onOpenChange={setPreview}>
        <SheetContent side="right" className="w-full sm:max-w-[400px] overflow-y-auto" data-testid="rx-preview-panel">
          <SheetHeader><SheetTitle>Aperçu de l&apos;ordonnance</SheetTitle></SheetHeader>
          <div className="mt-4"><RxPreview lines={lines} notes={notes} patientName={patientName} doctorName={user.name} validity={validity} renewals={renewals} patientAge={age} weight={weight} /></div>
        </SheetContent>
      </Sheet>
      {lines.map((it, idx) => (editing === idx || !it.name ? (
        <RxLine key={idx} it={it} idx={idx} catalog={catalog} catalogRef={byId[it.drug_id]} favorites={favorites} onToggleFav={toggleFav}
          onChange={(p) => updLine(idx, p)} onRemove={() => removeLine(idx)} onDone={() => setEditing(-1)}
          weight={weight} isChild={age !== null && age < 15} />
      ) : <RxLineSummary key={idx} it={it} idx={idx} onEdit={() => setEditing(idx)} onRemove={() => removeLine(idx)} />))}
      <RxInteractionsNote configured={meta.interactions_configured} />
      <button type="button" onClick={addLine} className="inline-flex items-center gap-1 px-3 min-h-[44px] rounded-xl border border-[#1F5FD1] text-[#1F5FD1] text-sm mb-4" data-testid="rx-add-item-btn"><Plus className="w-4 h-4" />Ajouter un médicament</button>
      <RxOptions validity={validity} setValidity={setValidity} renewals={renewals} setRenewals={setRenewals} />
      <Textarea placeholder="Notes / conseils pharmacie" value={notes} onChange={(e) => setNotes(e.target.value)} className="mb-4" data-testid="rx-notes-input" />
      <RxAlerts alerts={alerts} acked={acked} onAck={ack} />
      <div className="mb-3"><RxSaveTemplate items={lines} notes={notes} /></div>
      <button type="button" onClick={save} disabled={saving} className="w-full inline-flex items-center justify-center rounded-xl bg-[#0B3A5C] hover:bg-[#082C47] text-white min-h-[54px] font-semibold" data-testid="rx-save-btn">
        {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : <><Stethoscope className="w-4 h-4 mr-2" />{replaces ? "Valider la nouvelle version" : "Valider et signer l'ordonnance"}</>}
      </button>
      </div>
      <div className="hidden min-[1200px]:block"><div className="sticky top-20"><p className="text-sm font-medium text-[#0B3A5C] mb-2">Aperçu de l&apos;ordonnance</p>
        <RxPreview lines={lines} notes={notes} patientName={patientName} doctorName={user.name} validity={validity} renewals={renewals} patientAge={age} weight={weight} /></div></div>
      </div>
      {lastRx && hiddenLast !== lastRx.id && (
        <div className="mt-4 rounded-2xl border border-[#CFE3D8] bg-[#F6FAF7] p-3" data-testid="rx-last-created">
          <p className="text-sm text-[#1A2E26] flex flex-wrap items-center gap-2">Ordonnance de {lastRx.patient_name} <span className="font-mono-num text-xs">{lastRx.code}</span><RxStatusBadge status={lastRx.status} /></p>
          <RxActions rx={{ ...lastRx, mine: true }} />
        </div>
      )}
      <RxHistory patientId={record?.noCare ? null : patientId} refreshKey={`${lastRx?.id}-${reload}`} onRenew={renew} onRevise={revise} onCancelled={setHiddenLast} />
    </div>
  );
};
