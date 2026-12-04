import { useEffect, useMemo, useState } from "react";
import { AlertTriangle } from "lucide-react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import { loadCatalog } from "@/lib/drugCatalog";
import { loadFamilies, allergyRisk } from "@/lib/allergy";
import { emptyLine, posologyText, qtyLabel, needsQty, lineSummary } from "@/lib/posology";
import { enqueuePrescription } from "@/lib/offlineQueue";
import { flush as flushSync } from "@/lib/syncManager";
import { titleName } from "@/lib/format";
import { DictationPanel } from "@/components/rx/DictationPanel";
import { useTemplates } from "@/components/rx/RxTemplates";
import { MedBuilder, updLine } from "@/components/rx/MedBuilder";
import { pill, btnPri, btnGhost, inp, Lbl } from "@/components/consult/ConsultLayout";

export const EMPTY_RX = { lines: [], notes: "", validity: 90, renewals: 0 };
const VALID = [[15, "15 jours"], [30, "1 mois"], [90, "3 mois"]];
const RENEW = [[0, "Aucun"], [1, "1 fois"], [2, "2 fois"], [3, "3 fois"]];
const strip = ({ quantity_edited: _q, boxes_edited: _b, ...l }) => Object.fromEntries(Object.entries(l).filter(([, v]) => v !== null && v !== undefined));

// Signature : vérifie la signature du médecin, puis chiffre et met en file l'ordonnance (envoi en arrière-plan).
export const signRx = async ({ userId, patientId, patientName, rx, weight }) => {
  if (navigator.onLine) {
    const [sig, me] = await Promise.all([api.get("/doctors/me/signature").catch(() => null), api.get("/doctors/me").catch(() => null)]);
    if (sig && !sig.data?.data_url) return { needSignature: true };
    if (me && !me.data?.onmg_number) { toast.error("Pour signer, ajoutez votre n° d'Ordre dans Mon cabinet."); return null; }
  }
  const items = rx.lines.map(strip);
  const clientRef = crypto.randomUUID();
  const payload = { client_ref: clientRef, patient_id: patientId, patient_name: patientName || "Patient", items, notes: rx.notes,
    validity_days: rx.validity, renewals: rx.renewals, patient_weight: weight ? String(weight) : null, alerts_ack: [], replaces_id: null, renew_of: null };
  if (navigator.onLine) {
    try { await api.post("/v1/prescriptions", payload); return { clientRef, text: items.map(lineSummary).join(" ; ") }; }
    catch (e) {
      if (e.response && e.response.status < 500 && ![401, 408, 429].includes(e.response.status)) {
        toast.error(`Ordonnance non enregistrée : ${formatApiErrorDetail(e.response.data?.detail)}`); return null;
      }
    }
  }
  await enqueuePrescription(userId, payload);
  flushSync();
  return { clientRef, text: items.map(lineSummary).join(" ; ") };
};

const Warn = ({ w, patientName, onCancel, onForce }) => {
  const [ask, setAsk] = useState(false);
  const [reason, setReason] = useState("");
  return (
    <div className="border-2 border-[#F2A516] bg-[#FFF8E8] rounded-[14px] px-4 py-3.5 flex flex-col gap-2.5" data-testid="rx-allergy-warning">
      <div className="flex gap-2.5 items-start text-[#5C4510]"><AlertTriangle className="w-[22px] h-[22px] shrink-0 text-[#B7791F]" />
        <div><b className="text-[15px]">Allergie : {titleName(patientName)} est allergique à {w.risk.allergy.toLowerCase()}</b>
          <p className="text-sm mt-0.5">{w.line.name} appartient à la famille des {w.risk.family.label}. Il n&apos;a pas été ajouté.</p></div></div>
      {ask && <label className="text-[13px] font-semibold text-[#5C4510]">Motif (obligatoire, noté dans le dossier)
        <textarea autoFocus value={reason} onChange={(e) => setReason(e.target.value)} className={`${inp} mt-1.5 py-2 min-h-[72px]`} placeholder="Ex. allergie ancienne non confirmée, tolérance déjà vérifiée" data-testid="rx-override-reason" /></label>}
      <div className="flex flex-wrap gap-2.5">
        <button type="button" onClick={onCancel} className={btnPri} data-testid="rx-warning-cancel">Ne pas l&apos;ajouter</button>
        {ask ? <button type="button" disabled={reason.trim().length < 3} onClick={() => onForce(reason.trim())} className={`${btnGhost} !border-[#E6C77E] !text-[#5C4510] disabled:opacity-50`} data-testid="rx-override-confirm">Confirmer l&apos;ajout avec ce motif</button>
          : <button type="button" onClick={() => setAsk(true)} className={`${btnGhost} !border-[#E6C77E] !text-[#5C4510]`} data-testid="rx-warning-force">L&apos;ajouter quand même, avec un motif</button>}
      </div>
    </div>
  );
};

const SaveModel = ({ lines, notes, list, store }) => {
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const save = async () => {
    try { const { data } = await api.post("/drugs/templates", { name: name.trim(), items: lines.map(strip), notes }); store([...list, data].sort((a, b) => a.name.localeCompare(b.name))); setOpen(false); setName(""); toast.success("Modèle enregistré"); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
  };
  if (!open) return <button type="button" onClick={() => (lines.length ? setOpen(true) : toast.info("Ajoutez d'abord des médicaments à l'ordonnance"))} className={`${pill(false)} border-dashed`} data-testid="rx-model-save-open">+ Enregistrer comme modèle</button>;
  return (
    <div className="flex gap-2 w-full sm:w-auto">
      <input autoFocus value={name} onChange={(e) => setName(e.target.value)} placeholder="Nom du modèle" className={`${inp} sm:w-56`} data-testid="rx-model-name" />
      <button type="button" disabled={name.trim().length < 2} onClick={save} className={btnPri} data-testid="rx-model-save">Enregistrer</button>
    </div>
  );
};

// Étape Ordonnance de la consultation.
export const ConsultRx = ({ rx, setRx, record, patientId, patientName }) => {
  const [catalog, setCatalog] = useState([]);
  const [families, setFamilies] = useState([]);
  const [favorites, setFavorites] = useState([]);
  const [cur, setCur] = useState(emptyLine);
  const [queue, setQueue] = useState([]);
  const [dictate, setDictate] = useState(false);
  const [list, store] = useTemplates();
  const [top, setTop] = useState([]);
  const [lastMine, setLastMine] = useState(null);
  useEffect(() => {
    api.get("/drugs/top").then(({ data }) => setTop(data.items)).catch(() => {});
    if (patientId) api.get(`/prescriptions/patient/${patientId}`).then(({ data }) => setLastMine(data.items.find((p) => p.mine && p.items?.length) || null)).catch(() => {});
  }, [patientId]);
  const toLine = (i) => updLine({ ...emptyLine(), ...i, intakes: { ...emptyLine().intakes, ...(i.intakes || {}) }, boxes_edited: !!i.boxes }, {});
  useEffect(() => {
    loadCatalog().then(({ items }) => setCatalog(items)).catch(() => {});
    loadFamilies().then(setFamilies);
    api.get("/drugs/favorites").then(({ data }) => setFavorites(data.keys)).catch(() => {});
    api.get("/drugs/templates").then(({ data }) => store(data.items)).catch(() => {});
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const byId = useMemo(() => Object.fromEntries(catalog.map((d) => [d.id, d])), [catalog]);
  const lines = rx.lines;
  const allergies = record?.allergies || [];
  const toggleFav = (id) => { const next = favorites.includes(id) ? favorites.filter((f) => f !== id) : [...favorites, id]; setFavorites(next); api.put("/drugs/favorites", { keys: next }).catch(() => {}); };

  // Chaque ajout (saisie, dictée, modèle) passe par le contrôle des allergies par famille thérapeutique.
  const addMany = (items) => {
    const ok = [], risky = [];
    items.forEach((l) => { const r = allergyRisk(l, allergies, byId, families); if (r) risky.push({ line: l, risk: r }); else ok.push(l); });
    if (ok.length) setRx((x) => ({ ...x, lines: [...x.lines, ...ok] }));
    if (risky.length) setQueue((q) => [...q, ...risky]);
    return risky.length === 0;
  };
  const add = () => {
    if (!cur.name) return;
    if (needsQty(cur)) { toast.error(`Indiquez le nombre de flacons pour ${cur.name}`); return; }
    addMany([cur]);
    setCur(emptyLine());
  };
  const applyModel = (t) => {
    addMany(t.items.map((i) => updLine({ ...emptyLine(), ...i, intakes: { ...emptyLine().intakes, ...(i.intakes || {}) }, boxes_edited: !!i.boxes }, {})));
    toast.success(`Modèle « ${t.name} » ajouté : vérifiez les doses`);
    api.post(`/drugs/templates/${t.id}/used`).catch(() => {});
  };
  const force = async (reason) => {
    const w = queue[0];
    try { await api.post("/records/allergy-override", { patient_id: patientId, drug: w.line.name, family: w.risk.family.label, allergy: w.risk.allergy, reason }); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); return; }
    setRx((x) => ({ ...x, lines: [...x.lines, { ...w.line, allergy_override: reason }] }));
    setQueue((q) => q.slice(1));
    toast.success("Médicament ajouté. Le motif est noté dans le dossier et l'historique.");
  };
  return (
    <div className="flex flex-col gap-3.5" data-testid="consult-rx">
      <div className="flex flex-wrap items-center gap-x-[30px] gap-y-3 bg-[#F4F8FF] rounded-[14px] px-6 py-[18px]">
        <button type="button" onClick={() => setDictate(true)} aria-label="Dicter un médicament" className="w-16 h-16 rounded-full bg-[#1F5FD1] flex items-center justify-center shrink-0" data-testid="rx-dictate-btn">
          <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#fff" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5 11a7 7 0 0 0 14 0M12 18v3" /></svg></button>
        <div className="flex-[1_1_240px]"><p className="font-semibold">Touchez le micro et dictez le médicament</p><p className="text-sm text-[#34506B] mt-0.5">Exemple : « Paracétamol 500, deux boîtes, un comprimé si douleur »</p></div>
      </div>
      <DictationPanel open={dictate} onClose={() => setDictate(false)} line={cur} catalog={catalog} title={cur.name || "Nouveau médicament"} onApply={(p) => setCur((c) => updLine(c, p))} />
      {!allergies.length && !record?.no_known_allergy && <p className="rounded-xl bg-[#FFF4DC] border border-[#F2C86A] text-[#5C4510] text-sm font-semibold px-4 py-2.5" data-testid="rx-allergies-unknown">Allergies non renseignées pour ce patient</p>}
      {lastMine && <button type="button" onClick={() => { const ok = addMany(lastMine.items.map(toLine)); toast.success(ok ? "Dernière ordonnance recopiée : vérifiez les doses" : "Dernière ordonnance recopiée, avec une alerte allergie à traiter"); }}
        className="self-start min-h-[44px] px-4 rounded-xl border-[1.5px] border-[#1F5FD1] text-[#1F5FD1] text-sm font-semibold" data-testid="rx-renew-last">Renouveler la dernière ordonnance</button>}
      <div><Lbl>Mes modèles d&apos;ordonnance</Lbl>
        <div className="flex flex-wrap gap-2" data-testid="rx-models">
          {list.map((t) => <button key={t.id} type="button" onClick={() => applyModel(t)} className={pill(false)} data-testid={`rx-model-${t.id}`}>{t.name}</button>)}
          <SaveModel lines={lines} notes={rx.notes} list={list} store={store} />
        </div>
      </div>
      {queue[0] && <Warn key={queue[0].line.name + queue.length} w={queue[0]} patientName={patientName} onCancel={() => setQueue((q) => q.slice(1))} onForce={force} />}
      {lines.map((m, i) => (
        <div key={`${m.name}-${i}`} className="flex flex-wrap sm:flex-nowrap items-center gap-3 px-3.5 py-3 bg-[#F4F8FF] rounded-xl text-sm" data-testid={`rx-med-${i}`}>
          <span className="w-7 h-7 rounded-lg bg-white flex items-center justify-center font-bold text-[12.5px] text-[#1F5FD1] shrink-0">{i + 1}</span>
          <div className="flex-1 min-w-[10rem]"><b>{m.name}</b><p className="text-[13px] text-[#5B6E85]">{posologyText(m) || m.dosage}</p>
            {m.allergy_override && <p className="text-[12.5px] text-[#6E5110]">Ajouté malgré l&apos;allergie : {m.allergy_override}</p>}</div>
          {qtyLabel(m) && <span className="rounded-full bg-[#E8EEF9] text-[#1A52B8] text-[12.5px] font-semibold px-2.5 py-1 whitespace-nowrap" data-testid={`rx-med-qty-${i}`}>{qtyLabel(m)}</span>}
          <button type="button" onClick={() => setRx((x) => ({ ...x, lines: x.lines.filter((_, j) => j !== i) }))} className="text-sm font-semibold text-[#B02E24] min-h-[36px]" data-testid={`rx-med-remove-${i}`}>Retirer</button>
        </div>
      ))}
      {!cur.name && top.length > 0 && <div><Lbl>Mes médicaments les plus prescrits</Lbl>
        <div className="flex flex-wrap gap-2" data-testid="rx-top">{top.map((t) => <button key={t.name} type="button" onClick={() => addMany([toLine(t)])} className={pill(false)} data-testid={`rx-top-${t.name.slice(0, 12).replace(/\W/g, "-")}`}>{t.name}</button>)}</div></div>}
      <MedBuilder cur={cur} setCur={setCur} catalog={catalog} favorites={favorites} onToggleFav={toggleFav} onAdd={add} />
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
        <div><Lbl>Valable</Lbl><div className="flex flex-wrap gap-2">{VALID.map(([v, l]) => <button key={v} type="button" onClick={() => setRx((x) => ({ ...x, validity: v }))} className={pill(rx.validity === v)} data-testid={`rx-valid-${v}`}>{l}</button>)}</div></div>
        <div><Lbl>Renouvellement</Lbl><div className="flex flex-wrap gap-2">{RENEW.map(([v, l]) => <button key={v} type="button" onClick={() => setRx((x) => ({ ...x, renewals: v }))} className={pill(rx.renewals === v)} data-testid={`rx-renew-${v}`}>{l}</button>)}</div></div>
      </div>
    </div>
  );
};

// Aperçu de l'ordonnance (colonne de droite).
export const RxPreviewCard = ({ lines, doctor, doctorName, patientName, age, signedCount }) => (
  <div className="bg-white border border-[#E3E9F0] rounded-2xl px-5 py-[18px] shadow-[0_1px_2px_rgba(11,58,92,.04),0_6px_18px_rgba(11,58,92,.04)]" data-testid="rx-preview-card">
    <p className="text-base font-semibold mb-2.5">Aperçu de l&apos;ordonnance</p>
    <div className="border border-[#E3E9F0] rounded-xl p-4 text-[12.5px] leading-[1.55]">
      <b className="text-sm">{titleName(doctorName)}</b>
      <p className="text-[#5B6E85]">{[doctor?.specialty, doctor?.clinic_name, doctor?.district].filter(Boolean).join(", ")}</p>
      <div className="border-t border-[#E3E9F0] my-2.5 pt-2"><b>Ordonnance</b>, {new Date().toLocaleDateString("fr-FR")}<br />{titleName(patientName)}{age !== null && age !== undefined ? `, ${age} an${age > 1 ? "s" : ""}` : ""}</div>
      {lines.map((m, i) => <div key={i} data-testid={`rx-preview-item-${i}`}>{i + 1}. <b>{m.name}</b>{qtyLabel(m) ? `, ${qtyLabel(m)}` : ""}<br /><span className="text-[#5B6E85]">{posologyText(m) || m.dosage}</span></div>)}
      {!lines.length && <p className="text-[#5B6E85]">{signedCount ? `${signedCount} ordonnance${signedCount > 1 ? "s" : ""} déjà signée${signedCount > 1 ? "s" : ""}. Aucun autre médicament pour l'instant.` : "Aucun médicament pour l'instant."}</p>}
      <div className="flex justify-between items-end mt-[18px]">
        <div className="w-[52px] h-[52px] outline outline-1 outline-[#E3E9F0]" style={{ background: "repeating-conic-gradient(#0B3A5C 0 25%, #fff 0 50%) 0 0 / 13px 13px" }} aria-hidden />
        <div className="text-right"><b>Code à la signature</b><p className="text-[11.5px] text-[#5B6E85]">Vérifiable sur docsoins.com</p></div>
      </div>
    </div>
  </div>
);
