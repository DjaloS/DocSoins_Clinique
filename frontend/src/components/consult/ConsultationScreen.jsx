import { useEffect, useRef, useState } from "react";
import { CheckCircle2, Loader2 } from "lucide-react";
import { toast } from "sonner";
import api from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { AccessRequest } from "@/components/EmergencyAccess";
import { ConsentNotice, PatientHistoryNote } from "@/components/ConsentCheck";
import { PrescriptionTab } from "@/components/rx/PrescriptionTab";
import { STEPS } from "@/components/consult/PatientBanner";
import { TopBanner, StepTabs, StepFooter, KeepInMind, ConsultMarks, card, shortDate } from "@/components/consult/ConsultLayout";
import { ConsultRx, RxPreviewCard, signRx, EMPTY_RX } from "@/components/rx/ConsultRx";
import { ConsultPay, payConsult, payCheck, EMPTY_PAY } from "@/components/consult/ConsultPay";
import { BeforeFinish, FinishScreen } from "@/components/consult/FinishParts";
import { StepMic } from "@/components/consult/StepMic";
import { ControlSection, controlText } from "@/components/consult/ControlSection";
import { parseVitals, parseMotif, parseDiagnosis } from "@/lib/stepDictation";

const VT = [["tension", "Tension", ""], ["temperature", "température", " °C"], ["pouls", "pouls", "/min"], ["spo2", "saturation", " %"], ["poids", "poids", " kg"], ["taille", "taille", " cm"], ["glycemie", "glycémie", " g/L"], ["perimetre_cranien", "périmètre crânien", " cm"], ["freq_resp", "fréquence respiratoire", "/min"]];
const vitalsText = (v = {}) => { const p = VT.filter(([k]) => v[k]).map(([k, l, u]) => `${l} ${v[k]}${u}`); return p.length ? `Constantes : ${p.join(", ")}.` : ""; };
const EX = { 1: "Antécédents : hypertension. Traitement : amlodipine 5 mg", 2: "Tension 14 9, température 37 1, pouls 78", 3: "Fièvre depuis trois jours. Examen : gorge rouge, pas de raideur",
  4: "Angine bactérienne probable", 7: "Conduite à tenir : repos et bien s'hydrater" };
import { MedicalSummary, Line } from "@/components/patient/MedicalSummary";
import { ageYears, weightKg } from "@/lib/posology";
import { PatientSearch } from "@/components/consult/PatientSearch";
import { VitalsSection } from "@/components/consult/VitalsSection";
import { NotesSection, DiagnosisSection } from "@/components/consult/ClinicalSections";
import { ReportSection, ReportPreview } from "@/components/consult/ReportSection";
import { enqueue, saveDraft, loadDraft, clearDraft } from "@/lib/offlineQueue";
import { flush as flushSync, subscribe as onSync } from "@/lib/syncManager";
import { onSession } from "@/lib/session";
import { ReviseDialog, VersionHistoryLink } from "@/components/consult/ConsultVersions";
import { formatApiErrorDetail, isNetworkError } from "@/lib/api";
import { formatGNF, longDateTime, titleName } from "@/lib/format";
import { lineSummary } from "@/lib/posology";
import { Input } from "@/components/ui/input";

const EMPTY = { motif: "", note: "", exam: "", diagnosis: "", icd10: "" };
const toOut = (f) => ({ motif: f.motif, note: [f.note, f.exam && `Examen clinique : ${f.exam}`].filter(Boolean).join("\n"), diagnosis: f.diagnosis, icd10: f.icd10 });
const EDITABLE = ["allergies", "antecedents", "treatments", "blood_type", "vitals", "pregnant", "due_date", "breastfeeding"];
const editable = (r) => Object.fromEntries(EDITABLE.map((k) => [k, r?.[k]]));
const toRecordIn = (pid, r) => ({ patient_id: pid, allergies: r.allergies || [], no_known_allergy: !!r.no_known_allergy && !(r.allergies || []).length, antecedents: r.antecedents || "", treatments: r.treatments || "",
  blood_type: r.blood_type || null, vitals: r.vitals || {}, pregnant: !!r.pregnant, due_date: r.pregnant ? (r.due_date || null) : null, breastfeeding: !!r.breastfeeding });
const OPEN = ["ARRIVED", "CONFIRMED", "PENDING"];

const useConsultState = (userId, patientId, skipDraft) => {
  const [record, setRecord] = useState(null);
  const [noCare, setNoCare] = useState(false);
  const [form, setForm] = useState(EMPTY);
  const [rxRefs, setRxRefs] = useState([]);
  const [rxText, setRxText] = useState([]);
  const [reload, setReload] = useState(0);
  const [loads, setLoads] = useState(0);
  const [draft, setDraft] = useState(null);
  useEffect(() => {
    setRecord(null); setNoCare(false); setForm(EMPTY); setRxRefs([]); setRxText([]); setDraft(null);
    if (!patientId) return;
    // Brouillon du serveur en priorité (autre appareil, après déconnexion), sinon celui de l'appareil.
    const getDraft = () => api.get(`/consult-drafts/${patientId}`).then(({ data }) => data.data)
      .catch((e) => (e.response?.status === 404 ? null : loadDraft(userId, patientId)));
    Promise.allSettled([api.get(`/records/${patientId}`), skipDraft ? Promise.resolve(null) : getDraft()]).then(([r, d]) => {
      const draft = d.status === "fulfilled" ? d.value : null;
      setDraft(draft);
      if (r.status === "rejected" && r.reason?.response?.status === 403) { setNoCare(true); return; }
      const base = r.status === "fulfilled" ? r.value.data : { patient_id: patientId, allergies: [], vitals: {}, clinical_notes: [], vitals_history: [], offline: !r.reason?.response };
      setRecord(draft?.record ? { ...base, ...draft.record } : base);
      if (draft) { setForm({ ...EMPTY, ...draft.form }); setRxRefs(draft.rxRefs || []); }
      setLoads((n) => n + 1);
    });
  }, [userId, patientId, reload, skipDraft]);
  return { record, setRecord, noCare, form, setForm, rxRefs, setRxRefs, rxText, setRxText, loads, draft, reloadAll: () => setReload((n) => n + 1) };
};

// Brouillon de la NOUVELLE consultation : enregistré sur le serveur toutes les 10 s et à chaque étape (copie chiffrée sur l'appareil).
// Jamais écrit pendant la modification d'une consultation terminée. « Enregistré » seulement après confirmation du serveur.
const useAutoDraft = (userId, patientId, data) => {
  const ref = useRef(data);
  ref.current = data;
  const [st, setSt] = useState({ at: null, failed: false });
  const sent = useRef({ json: null, busy: false });
  useEffect(() => onSession((ss) => { if (ss.expired) setSt((v) => ({ ...v, failed: true })); }), []);
  useEffect(() => { sent.current = { json: null, busy: false }; setSt({ at: null, failed: false }); }, [patientId]);
  const saveNow = async (force = false) => {
    const { record, payload, name, off, ready } = ref.current;
    if (!record || off || !ready || !patientId || sent.current.busy) return false;
    const body = { ...payload, record: editable(record) };
    const json = JSON.stringify(body);
    if (sent.current.json === null || (json === sent.current.json && !force)) return false;
    saveDraft(userId, patientId, body).catch(() => {});
    sent.current.busy = true;
    try {
      await api.put(`/consult-drafts/${patientId}`, { patient_name: name || "", step: payload.step, data: body });
      sent.current.json = json; setSt({ at: new Date(), failed: false }); return true;
    } catch { setSt((v) => ({ ...v, failed: true })); return false; } finally { sent.current.busy = false; }
  };
  useEffect(() => {
    if (!patientId) return undefined;
    const t = setInterval(() => { saveNow(st.failed); }, 10000);
    const leave = () => { saveNow(true); };
    window.addEventListener("beforeunload", leave);
    document.addEventListener("visibilitychange", leave);
    return () => { clearInterval(t); window.removeEventListener("beforeunload", leave); document.removeEventListener("visibilitychange", leave); saveNow(true); };
  }, [userId, patientId, st.failed]); // eslint-disable-line react-hooks/exhaustive-deps
  const markBase = () => { const { record, payload } = ref.current; if (record) sent.current.json = JSON.stringify({ ...payload, record: editable(record) }); };
  return [st, saveNow, markBase];
};

const HEAD = { 2: ["Constantes", "Renseignez seulement ce qui a été mesuré."], 3: ["Motif et examen", "Saisissez une seule fois : c'est repris dans le compte rendu."],
  7: ["Compte rendu", "Pré-rempli avec la consultation. Relisez, complétez, signez."], 8: ["Encaissement", "Dernière étape avant de terminer."] };
const Panel = ({ n, children, footer, action }) => {
  const [title, sub] = HEAD[n] || [STEPS[Number(n) - 1][1]];
  return (
    <section id={`consult-step-${n}`} className={`${card} px-5 py-[18px] flex flex-col gap-3.5 min-w-0`} data-testid={`consult-step-${n}`}>
      <div className="flex flex-wrap items-start justify-between gap-3"><div><h3 className="text-lg font-semibold">{title}</h3>{sub && <p className="text-[13px] text-[#5B6E85]">{sub}</p>}</div>{action}</div>
      {children}
      {footer}
    </section>
  );
};

// Écran de consultation : carte patient + étapes à gauche (ordinateur), étape en cours à droite ; accordéon numéroté sur mobile.
export const ConsultationScreen = ({ patients, appts, patientId, patientName, onSelectPatient, lastRx, doctorId, doctorFee, doctor, onFinished, initialStep = "1", pendingRx = null, editConsult = null, onEditDone, onEditConsult, onBack, onNeedSignature, onStartNext, onViewConsult, onHome }) => {
  const { user } = useAuth();
  const s = useConsultState(user.id, patientId, !!editConsult);
  const { record, setRecord, form, rxRefs } = s;
  const [busy, setBusy] = useState(false);
  const [followUp, setFollowUp] = useState(null);
  const [active, setActive] = useState("1");
  const [seen, setSeen] = useState({});
  const [skipped, setSkipped] = useState({});
  const [reportMade, setReportMade] = useState(false);
  const [paid, setPaid] = useState(false);
  const [consultRef, setConsultRef] = useState(() => crypto.randomUUID());
  const [rxDraft, setRxDraft] = useState(null);
  const [ready, setReady] = useState(false);
  const [pay, setPay] = useState(EMPTY_PAY);
  const [report, setReport] = useState(null);
  const [rxN, setRxN] = useState(0);
  const [ended, setEnded] = useState(null);
  const [control, setControl] = useState(null);
  const [dictated, setDictated] = useState(null);
  const [baseVitals, setBaseVitals] = useState("");
  const rx = rxDraft ? { ...EMPTY_RX, ...rxDraft, lines: (rxDraft.lines || []).filter((l) => l.name) } : EMPTY_RX;
  const setRx = (f) => setRxDraft((p) => f(p ? { ...EMPTY_RX, ...p, lines: (p.lines || []).filter((l) => l.name) } : EMPTY_RX));
  const payload = { form, rxRefs, rxText: s.rxText, step: active, seen, followUp, control, reportMade, report, rxN, paid, consultRef, rxDraft };
  const [draftSt, saveNow, markBase] = useAutoDraft(user.id, patientId, { record, payload, name: record?.patient_name || patientName, off: !!editConsult, ready });
  // Reprise : étape, ordonnance en cours et état de chaque étape restaurés depuis le brouillon.
  useEffect(() => {
    setReady(false);
    if (!s.loads) return;
    const d = s.draft;
    if (d && !editConsult) {
      if (d.step) setActive(d.step);
      setSeen(d.seen || {}); setFollowUp(d.followUp || null); setControl(d.control || null); setReportMade(!!d.reportMade); setReport(d.report || null); setRxN(d.rxN || 0); setPaid(!!d.paid); setRxDraft(d.rxDraft || null);
      if (d.rxText) s.setRxText(d.rxText);
      if (d.consultRef) setConsultRef(d.consultRef);
    }
    setTimeout(() => setReady(true), 0);
    setBaseVitals(JSON.stringify(s.record?.vitals || {}));
  }, [s.loads]); // eslint-disable-line react-hooks/exhaustive-deps
  const [edit, setEdit] = useState(null);
  const [reviseOpen, setReviseOpen] = useState(false);
  const [amount, setAmount] = useState("");
  const [consults, setConsults] = useState([]);
  useEffect(() => { setConsults([]); if (patientId) api.get(`/consultations/patient/${patientId}`).then(({ data }) => setConsults(data.items)).catch(() => {}); }, [patientId, editConsult?.id, s.record === null]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { setConsultRef(editConsult?.client_ref || crypto.randomUUID()); setEdit(null); }, [patientId, editConsult?.id]); // eslint-disable-line react-hooks/exhaustive-deps
  // Modification : toutes les étapes pré-remplies avec la dernière version.
  useEffect(() => {
    if (!editConsult?.id || !record) return;
    api.get(`/consultations/${editConsult.id}`).then(({ data }) => {
      const c = data.current;
      setEdit(data);
      s.setForm({ motif: c.motif || "", note: c.note || "", diagnosis: c.diagnosis || "", icd10: c.icd10 || "" });
      setRecord((r) => ({ ...r, vitals: { ...(c.vitals || {}) } }));
      setAmount(c.payment?.total_gnf ? String(c.payment.total_gnf) : "");
    }).catch((e) => toast.error(formatApiErrorDetail(e.response?.data?.detail)));
  }, [editConsult?.id, s.loads]); // eslint-disable-line react-hooks/exhaustive-deps
  const today = new Date().toISOString().slice(0, 10);
  const appt = appts.find((a) => a.patient_id === patientId && a.date === today && OPEN.includes(a.status));
  const setF = (p) => s.setForm((f) => ({ ...f, ...(typeof p === "function" ? p(f) : p) }));
  const formOut = toOut(form);
  const reportApi = useRef(null);
  const [repPreview, setRepPreview] = useState([]);
  const setR = (p) => { setRecord((r) => ({ ...r, ...p })); if (p.vitals) setSeen((x) => ({ ...x, 2: true })); };

  useEffect(() => { setActive(initialStep || "1"); setSeen({}); setFollowUp(null); setControl(null); setReportMade(false); setReport(null); setRxN(0); setPaid(false); setRxDraft(null); setEnded(null); }, [patientId, initialStep]);
  useEffect(() => { if (ready) markBase(); }, [ready]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (ready) saveNow(); }, [active]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => onSync((_st, ev) => {
    if (ev?.type !== "synced") return;
    const c = ev.items.find((i) => i.kind === "consult" && i.patientId === patientId);
    if (!c) return;
    const rx = c.data?.prescriptions || [];
    toast.success(`Consultation enregistrée et clôturée${rx.length ? `. Ordonnance envoyée${rx.some((r) => r.status === "simulated") ? " (SMS SIMULÉ)" : ""}` : ""}`);
    s.reloadAll(); onFinished?.();
  }), [patientId]); // eslint-disable-line react-hooks/exhaustive-deps

  // Une étape est cochée si des données y sont saisies ou si le médecin l'a passée avec « Suivant ».
  const go = (n, passed = false) => {
    if (passed || active === "1") setSeen((v) => ({ ...v, [active]: true }));
    setActive(n);
    setTimeout(() => saveNow(true), 0);
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const finish = async () => {
    if (!form.motif && !form.note && !form.diagnosis) { toast.error("Renseignez au moins le motif, les notes ou le diagnostic"); return; }
    if (edit) { setReviseOpen(true); return; }
    setBusy(true);
    try {
      await enqueue("consult", user.id, { client_ref: consultRef, patient_id: patientId, appointment_id: appt?.id || null,
        record: toRecordIn(patientId, record), ...formOut, rx_client_refs: rxRefs });
      await clearDraft(user.id, patientId);
      setReady(false); setRxDraft(null);
      s.setForm(EMPTY); s.setRxRefs([]); s.setRxText([]); setConsultRef(crypto.randomUUID());
      toast.success(navigator.onLine ? "Consultation terminée. Envoi en cours." : "Hors-ligne : consultation enregistrée localement (chiffrée), envoi au retour du réseau");
      setPaid(false); setSeen({}); setSkipped({}); setFollowUp(null); setReportMade(false); setPay(EMPTY_PAY); setActive("1");
      onBack?.();
      flushSync();
    } catch { toast.error("Impossible d'enregistrer la consultation localement"); } finally { setBusy(false); }
  };

  const revise = async (kind, text) => {
    setBusy(true);
    try {
      await flushSync();
      const { data } = await api.post(`/consultations/${edit.id}/revise`, { reason_kind: kind, reason_text: text, base_version: edit.version, record: toRecordIn(patientId, record), ...formOut,
        rx_client_refs: rxRefs, amount_gnf: amount === "" ? null : Number(amount) });
      const adj = data.adjustment;
      toast.success(`Version v${data.version} enregistrée${data.emailed?.length ? ". Nouvelle ordonnance envoyée par e-mail" : ""}${adj ? `. Caisse ajustée (${adj.kind === "COMPLEMENT" ? "complément" : "remboursement"} ${formatGNF(Math.abs(adj.amount_gnf))})` : ""}`);
      setReviseOpen(false); s.setRxRefs([]); s.setRxText([]); s.setForm(EMPTY);
      onEditDone?.(data); onFinished?.(); s.reloadAll(); setActive("1");
    } catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); } finally { setBusy(false); }
  };

  const v = record?.vitals || {};
  const rxLines = (rxDraft?.lines || []).filter((l) => l.name);
  useEffect(() => { const t = setTimeout(() => { if (!closing.current) saveNow(); }, 50); return () => clearTimeout(t); }, [rxLines.length, rxRefs.length]); // eslint-disable-line react-hooks/exhaustive-deps
  const done = { 1: !!seen["1"], 2: !!seen["2"] || (baseVitals !== "" && JSON.stringify(v) !== baseVitals), 3: !!seen["3"] || !!(form.motif || form.note), 4: !!seen["4"] || !!form.diagnosis,
    5: !!seen["5"] || rxRefs.length > 0 || rxLines.length > 0, 6: !!seen["6"] || !!followUp || !!control, 7: !!seen["7"] || reportMade, 8: !!seen.v8 && (paid || appt?.payment_status === "PAID") };
  useEffect(() => { if (active === "8") setSeen((x) => (x.v8 ? x : { ...x, v8: true })); }, [active]);
  const nextAppt = followUp ? longDateTime(followUp.date, followUp.start_time) : controlText(control);
  const lastVisit = consults[0] || null;
  const name = record?.patient_name || patientName;
  const fee = Number((edit ? appts.find((a) => a.id === edit.appointment_id)?.fee_gnf : appt?.fee_gnf) || doctorFee || 0);
  const alreadyPaid = paid || appt?.payment_status === "PAID";
  const newRx = !edit;
  const back = async () => { await saveNow(true); onBack?.(); };
  const refreshSummary = () => api.get(`/records/${patientId}`).then(({ data }) => setRecord((r) => ({ ...r, ...Object.fromEntries(Object.entries(data).filter(([k]) => k !== "vitals" && k !== "vitals_history")) }))).catch(() => {});
  const sign = async (stay = false) => {
    if (!rx.lines.length) { go("6", true); return; }
    setBusy(true);
    try {
      const r = await signRx({ userId: user.id, patientId, patientName: name, rx, weight: weightKg(record) });
      if (r?.needSignature) { toast.info("Ajoutez votre signature : vous reviendrez ensuite à la consultation."); await saveNow(true); onNeedSignature?.(); return; }
      if (!r) return false;
      s.setRxRefs((x) => [...x, r.clientRef]); s.setRxText((t) => [...t, r.text]); setRxN((n) => n + rx.lines.length); setRxDraft(null);
      rxRefsLive.current = [...rxRefsLive.current, r.clientRef];
      toast.success(navigator.onLine ? "Ordonnance signée (chiffrée). Envoyée au patient à la fin." : "Hors ligne : ordonnance enregistrée localement (chiffrée)");
      if (!stay) go("6", true);
      return true;
    } catch { toast.error("Impossible d'enregistrer l'ordonnance. Réessayez."); return false; } finally { setBusy(false); }
  };
  const reportSigned = ["VALIDATED", "SENT"].includes(report?.status);
  // Un seul clic : la consultation est clôturée (serveur), le paiement enregistré, puis l'écran de fin s'affiche.
  const closing = useRef(false);
  const rxRefsLive = useRef([]);
  const [askUnsigned, setAskUnsigned] = useState(null);
  const close = async (force = false) => {
    if (closing.current) return;
    if (!form.motif && !form.note && !form.diagnosis) { toast.error("Renseignez au moins le motif, les notes ou le diagnostic"); return; }
    if (edit) { setReviseOpen(true); return; }
    const err = !alreadyPaid && payCheck(pay, fee);
    if (err) { toast.error(err); return; }
    if (!force && rx.lines.length) { setAskUnsigned("rx"); return; }
    closing.current = true;
    setBusy(true);
    let fu = followUp;
    if (control?.slot && !fu && navigator.onLine) {
      try { fu = (await api.post("/followup/book", { patient_id: patientId, slot_id: control.slot.id, fee_gnf: 0 })).data; }
      catch (e) { toast.error(`Créneau de contrôle indisponible : ${formatApiErrorDetail(e.response?.data?.detail)}. Contrôle enregistré sans rendez-vous.`); }
    }
    const ctl = control?.days ? { days: control.days, label: control.label, appointment_id: fu?.id || null, date: fu?.date || null, start_time: fu?.start_time || null } : null;
    const fuTxt = fu ? longDateTime(fu.date, fu.start_time) : control?.days ? `Contrôle conseillé dans ${control.label}, sans rendez-vous` : "";
    const body = { client_ref: consultRef, patient_id: patientId, appointment_id: appt?.id || null, record: toRecordIn(patientId, record), ...formOut, rx_client_refs: [...new Set([...rxRefs, ...rxRefsLive.current])], followup: fuTxt, control: ctl };
    let res = null;
    try {
      if (!navigator.onLine) throw Object.assign(new Error("offline"), { offline: true });
      await flushSync();
      res = (await api.post("/consultations/finish", body)).data;
      if (report?.status === "VALIDATED") await api.post(`/reports/${report.id}/send`).catch(() => {});
    } catch (e) {
      if (e.offline || isNetworkError(e)) await enqueue("consult", user.id, body);
      else { toast.error(formatApiErrorDetail(e.response?.data?.detail)); setBusy(false); closing.current = false; return; }
    }
    const p = !alreadyPaid && pay.mode !== "later" ? await payConsult({ pay, amount: fee, doctorId, userId: user.id, appt: { id: res?.appointment_id || appt?.id }, patientId, patientName: name }) : null;
    await clearDraft(user.id, patientId).catch(() => {});
    const allRx = [...new Set([...rxRefs, ...rxRefsLive.current])];
    setEnded({ pay: p, mode: alreadyPaid ? "paid" : pay.mode, rxRefs: allRx, report, followUp: fu, control: ctl, start: res?.started_at || s.draft?.started_at, end: res?.finished_at, id: res?.id, appointmentId: res?.appointment_id || appt?.id });
    setReady(false); setRxDraft(null); s.setForm(EMPTY); s.setRxRefs([]); s.setRxText([]); rxRefsLive.current = []; setConsultRef(crypto.randomUUID());
    setPaid(false); setSeen({}); setFollowUp(null); setControl(null); setReportMade(false); setReport(null); setRxN(0); setPay(EMPTY_PAY); setActive("1");
    setBusy(false);
    closing.current = false;
    onFinished?.();
    window.scrollTo({ top: 0, behavior: "smooth" });
  };
  const saveDraftNow = () => { saveNow(true); reportApi.current?.save?.(); toast.success("Brouillon enregistré"); };
  const skipFn = (n) => (["2", "6", "7"].includes(n) ? () => { setSkipped((x) => ({ ...x, [n]: true })); if (n === "6") { setControl(null); setFollowUp(null); } go(String(Number(n) + 1)); } : null);
  const signReport = async () => { setBusy(true); const ok = await reportApi.current?.validate(); setBusy(false); if (ok) { setReport((r) => (r ? { ...r, status: "VALIDATED" } : r)); setReportMade(true); go("8", true); } };
  const footer = (n) => (n === "5" && newRx && rx.lines.length ? <StepFooter active={n} onGo={go} onNext={() => sign()} busy={busy} onSave={saveDraftNow} nextLabel="Signer et continuer →" />
    : n === "7" ? <StepFooter active={n} onGo={go} onSave={edit ? null : saveDraftNow} onSkip={skipFn(n)} busy={busy} onNext={report?.status === "DRAFT" ? signReport : null} nextLabel={report?.status === "DRAFT" ? "Signer et continuer →" : undefined} />
    : n === "8" ? <><StepFooter active={n} onGo={go} onNext={() => close()} busy={busy} onSave={edit ? null : saveDraftNow} note={!rx.lines.length && !s.rxRefs.length && !edit ? <span data-testid="pay-no-rx">Aucun médicament prescrit. <button type="button" onClick={() => go("5")} className="font-semibold text-[#1F5FD1] underline" data-testid="pay-no-rx-link">Ajouter une ordonnance ?</button></span> : null} nextLabel={edit ? "Enregistrer la nouvelle version" : alreadyPaid || pay.mode === "later" ? "✓ Terminer la consultation" : "✓ Encaisser et terminer"} />
      {askUnsigned && <div className="fixed inset-0 z-50 bg-[#0B3A5C]/40 flex items-center justify-center p-4" data-testid="unsigned-dialog">
        <div className="bg-white rounded-2xl p-5 max-w-[420px] w-full text-[#0B3A5C]">
          <p className="text-base font-semibold">L&apos;ordonnance n&apos;est pas encore signée</p>
          <p className="text-sm text-[#5B6E85] mt-1">Elle contient {rx.lines.length} médicament{rx.lines.length > 1 ? "s" : ""}.</p>
          <div className="flex flex-col gap-2 mt-4">
            <button type="button" disabled={busy} onClick={async () => { setAskUnsigned(null); const r = await sign(true); if (r) close(true); }} className="min-h-[44px] rounded-xl bg-[#1F5FD1] text-white text-sm font-semibold" data-testid="unsigned-sign-finish">Signer et terminer</button>
            <button type="button" onClick={() => { setAskUnsigned(null); setRxDraft(null); close(true); }} className="min-h-[44px] rounded-xl border-[1.5px] border-[#C4D2E4] text-sm font-semibold" data-testid="unsigned-finish-without">Terminer sans l&apos;ordonnance</button>
            <button type="button" onClick={() => setAskUnsigned(null)} className="min-h-[40px] text-sm text-[#5B6E85]" data-testid="unsigned-cancel">Annuler</button>
          </div></div></div>}</>
    : <StepFooter active={n} onGo={go} onSave={edit ? null : saveDraftNow} onSkip={skipFn(n)} />);
  const step = (n, content, action) => (active === n ? <Panel key={n} n={n} action={action} footer={footer(n)}>{content}</Panel> : null);
  const today0 = new Date().toISOString().slice(0, 10);
  const nextPatient = ended && ([...appts].filter((a) => a.date === today0 && a.patient_id !== patientId && a.status === "ARRIVED").sort((a, b) => a.start_time.localeCompare(b.start_time))[0]
    || [...appts].filter((a) => a.date === today0 && a.patient_id !== patientId && ["CONFIRMED", "PENDING"].includes(a.status)).sort((a, b) => a.start_time.localeCompare(b.start_time))[0]);

  if (ended && record) return (
    <div className="pb-6 text-[#0B3A5C] flex flex-col gap-4" data-testid="consultation-screen">
      <TopBanner record={{ ...record, patient_name: name }} noStatus />
      <FinishScreen ended={ended} name={name} patientId={patientId} sex={record.sex} next={nextPatient} onStartNext={(a) => { setEnded(null); onStartNext?.(a); }}
        onView={() => onViewConsult?.(ended)} onHome={() => onHome?.()} />
    </div>
  );

  return (
    <div className="pb-28 md:pb-24 text-[#0B3A5C]" data-testid="consultation-screen">
      {!patientId && <div className="bg-white rounded-2xl border border-[#E2E8F0] p-3 sm:p-4 mb-4"><PatientSearch patients={patients} onSelect={onSelectPatient} /></div>}
      {edit && (
        <div className="flex flex-col sm:flex-row sm:flex-wrap sm:items-center gap-2 rounded-xl bg-[#FFF4DC] border border-[#F2A516] text-[#0B3A5C] text-sm p-3 mb-3" data-testid="consult-edit-banner">
          <span className="sm:flex-1">Modification de la consultation (v{edit.version} → v{edit.version + 1}) : toutes les étapes sont modifiables. L&apos;ancienne version reste archivée.</span>
          <VersionHistoryLink consultId={edit.id} />
          <button type="button" onClick={() => { s.setForm(EMPTY); s.reloadAll(); setActive("1"); onEditDone?.(null); }} className="min-h-[40px] px-3 rounded-lg border border-[#0B3A5C] text-xs font-semibold" data-testid="consult-edit-cancel">Abandonner</button>
        </div>
      )}
      <ReviseDialog open={reviseOpen} onOpenChange={setReviseOpen} onConfirm={revise} busy={busy} nextVersion={(edit?.version || 1) + 1} />
      <ConsentNotice record={record} />
      {patientId && <PatientHistoryNote patientId={patientId} />}
      {(s.noCare || record?.limited) && <AccessRequest patientId={patientId} limited={!!record?.limited} onGranted={s.reloadAll} />}
      {patientId && !record && !s.noCare && <Loader2 className="w-5 h-5 animate-spin text-[#1F5FD1]" />}
      {!patientId && <p className="text-sm text-[#5B6B7A]" data-testid="consult-no-patient">Recherchez un patient ou ouvrez un rendez-vous depuis l&apos;agenda.</p>}
      {record && (
        <div className="flex flex-col gap-4">
          <TopBanner record={{ ...record, patient_name: name }} savedAt={draftSt.at} saveFailed={draftSt.failed} onBack={onBack ? back : null} />
          <StepTabs active={active} done={done} onGo={go} skipped={skipped} />
          <div className="flex flex-wrap gap-4 items-start">
          <div className="flex-[999_1_520px] min-w-0">
            {step("1", <><div className="[&>div>div]:!shadow-none [&>div>div]:!border-0 [&>div>div]:!p-0"><MedicalSummary record={record} sex={record.sex} patientId={patientId} onSaved={refreshSummary} noVitals>
              <Line k="Dernière visite">{lastVisit ? `${shortDate(lastVisit.finished_at)}${lastVisit.motif ? `, ${lastVisit.motif}` : ""}` : "Aucune"}</Line>
            </MedicalSummary></div></>)}
            {step("2", <VitalsSection vitals={v} history={record.limited ? [] : record.vitals_history || []} onChange={(x) => setR({ vitals: x })} />,
              <StepMic compact label="Dicter les constantes" step="2" example={EX[2]} onText={(t) => { const p = parseVitals(t); if (Object.keys(p).length) setR({ vitals: { ...v, ...p } }); else toast.info("Aucune constante reconnue. Réessayez, par exemple : « tension 14 9 »"); }} />)}
            {step("3", <NotesSection form={form} set={setF} notes={record.clinical_notes} consults={consults} onEdit={edit ? null : onEditConsult} />,
              <StepMic compact step="3" example={EX[3]} onText={(t) => setF(parseMotif(t, form))} />)}
            {step("4", <DiagnosisSection form={form} set={setF} />, <StepMic compact step="4" example={EX[4]} onText={(t) => setF(parseDiagnosis(t, form))} />)}
            {step("5", newRx ? <>
              <ConsultRx rx={rx} setRx={setRx} record={record} patientId={patientId} patientName={name} />
              {rxRefs.length > 0 && <p className="text-sm text-[#1F5FD1]" data-testid="consult-rx-count">{rxRefs.length} ordonnance(s) signée(s) pour cette consultation : envoyée(s) au patient à la fin.</p>}
            </> : <>
              <PrescriptionTab embedded draft={rxDraft} onDraft={setRxDraft} patients={patients} patientId={patientId} patientName={record.patient_name || patientName} onSelectPatient={onSelectPatient} lastRx={lastRx} pendingRef={pendingRx} reviseRx={edit?.current?.prescriptions?.[0] || null}
                onQueued={(ref, txt) => { s.setRxRefs((r) => [...r, ref]); s.setRxText((t) => [...t, txt]); }} />
              {rxRefs.length > 0 && <p className="text-sm text-[#1F5FD1] mt-2" data-testid="consult-rx-count">{rxRefs.length} ordonnance(s) de cette consultation : envoyée(s) au patient à la fin.</p>}
            </>)}
            {step("6", followUp ? <p className="text-sm" data-testid="followup-booked">Contrôle réservé le {longDateTime(followUp.date, followUp.start_time)}.</p> : <>
              <ControlSection control={control} setControl={setControl} /></>)}
            {step("7", <ReportSection key={`${patientId}-${consultRef}`} patientId={patientId} consultRef={consultRef} form={{ ...formOut, note: form.note, exam: form.exam || "" }} rxRefs={rxRefs} vitals={vitalsText(v)} dictated={dictated} apiRef={reportApi} onPreview={setRepPreview} treatment={s.rxText.join(" ; ") || (edit?.current?.prescriptions || []).flatMap((rx) => rx.items.map(lineSummary)).join(" ; ")} nextAppt={nextAppt}
              autoCreate={active === "7" && !edit} onCreated={() => setReportMade(true)} onStatus={(r) => { setReport(r); if (r) setReportMade(true); }} />,
              <StepMic compact step="7" example={EX[7]} onText={(t) => setDictated((x) => ({ text: t, n: (x?.n || 0) + 1 }))} />)}
            {step("8", edit && edit.current.payment?.total_gnf ? (
              <div className="space-y-2 max-w-sm" data-testid="consult-edit-payment">
                <p className="text-sm text-[#0B3A5C]">Déjà encaissé : <strong>{formatGNF(edit.current.payment.total_gnf)}</strong></p>
                <label className="block text-sm font-medium text-[#0B3A5C]">Montant de la consultation (GNF)
                  <Input className="h-11 mt-1" inputMode="numeric" value={amount} onChange={(e) => setAmount(e.target.value.replace(/\D/g, ""))} data-testid="consult-edit-amount" /></label>
                <p className="text-xs text-[#5B6B7A]">Si le montant change, la caisse est ajustée (complément ou remboursement) sans effacer le paiement d&apos;origine.</p>
              </div>
            ) : <ConsultPay pay={pay} setPay={setPay} amount={fee} paid={alreadyPaid} doctorId={doctorId} />)}
          </div>
          <div className="flex-[1_1_280px] min-w-0 flex flex-col gap-4" data-testid="consult-side">
            {active === "5" ? <RxPreviewCard lines={rx.lines} doctor={doctor} doctorName={user.name} patientName={name} age={ageYears(record.patient_birth_date)} signedCount={rxRefs.length} />
              : ["2", "3", "4"].includes(active) ? <ConsultMarks step={active} record={record} vitals={v} form={form} lastVisit={lastVisit} onGo={go} />
              : active === "7" ? <ReportPreview sections={repPreview} doctorName={titleName(doctor?.name || user.name)} specialty={doctor?.specialty} patientName={titleName(name)} age={ageYears(record.patient_birth_date)} />
              : active === "8" && !edit ? <BeforeFinish skipped={skipped} rxSigned={rxRefs.length > 0} rxPending={rx.lines.length > 0} report={report} followUp={followUp} control={control}
                payState={alreadyPaid ? "paid" : pay.mode === "later" ? "later" : "due"} onGo={go} />
              : <KeepInMind record={record} lastVisit={lastVisit} />}
          </div>
          </div>
        </div>
      )}
    </div>
  );
};
