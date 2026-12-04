import { useCallback, useEffect, useRef, useState } from "react";
import { Sparkles, PenLine, ShieldCheck, Send, FileDown, Loader2, Settings2 } from "lucide-react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import { useAiStatus, refreshAiStatus, AI_TERMS } from "@/lib/aiStatus";
import { downloadReportPDF } from "@/lib/reportPdf";
import { Textarea } from "@/components/ui/textarea";
import { Input } from "@/components/ui/input";
import { Dialog, DialogContent, DialogTitle } from "@/components/ui/dialog";
import { DocSoinsLogo } from "@/components/DocSoinsLogo";
import { ChevronDown } from "lucide-react";

const btn = "inline-flex items-center gap-1.5 px-3 min-h-[44px] rounded-xl text-sm";
const STATUS = { DRAFT: "Brouillon", VALIDATED: "Validé", SENT: "Envoyé au patient" };

const TemplateEditor = ({ tpl, onSaved }) => {
  const [picked, setPicked] = useState(tpl.sections.filter((s) => (tpl.catalog || []).includes(s)));
  const [instr, setInstr] = useState(tpl.instructions || "");
  const toggle = (t) => setPicked((p) => (p.includes(t) ? p.filter((x) => x !== t) : [...p, t]));
  const save = async () => { const { data } = await api.put(`/reports/templates/${tpl.kind}`, { sections: picked, instructions: instr }); onSaved(data.items); toast.success("Modèle enregistré"); };
  const reset = async () => { const { data } = await api.delete(`/reports/templates/${tpl.kind}`); onSaved(data.items); toast.success("Modèle par défaut rétabli"); };
  return (
    <div className="rounded-xl bg-[#F4F6F8] p-3 space-y-2 mb-3" data-testid="report-template-editor">
      <p className="text-xs text-[#5B6B7A]">Sections affichées pour « {tpl.label} » (les titres viennent du modèle).</p>
      <div className="flex flex-wrap gap-2">{(tpl.catalog || []).map((t) => (
        <label key={t} className={`inline-flex items-center gap-1.5 min-h-[40px] px-3 rounded-lg border text-sm cursor-pointer ${picked.includes(t) ? "border-[#1F5FD1] bg-[#E8EEF9]" : "border-[#E2E8F0] bg-white"}`}>
          <input type="checkbox" checked={picked.includes(t)} onChange={() => toggle(t)} data-testid={`report-template-sec-${t}`} />{t}</label>))}</div>
      <Input className="h-11" value={instr} onChange={(e) => setInstr(e.target.value)} placeholder="Consignes (ex. style très bref)" data-testid="report-template-instructions" />
      <div className="flex gap-2"><button type="button" onClick={save} disabled={!picked.length} className={`${btn} bg-[#1F5FD1] text-white disabled:opacity-50`} data-testid="report-template-save">Enregistrer</button>
        {tpl.custom && <button type="button" onClick={reset} className={`${btn} border border-[#E2E8F0]`} data-testid="report-template-reset">Modèle par défaut</button>}</div>
    </div>
  );
};

const HELP = { anamn: "Histoire de la maladie racontée par le patient : début, symptômes, traitements déjà pris." };
const helpFor = (t) => Object.entries(HELP).find(([k]) => t.toLowerCase().includes(k))?.[1];
const isRx = (t) => /traitement|prescri|ordonnance/i.test(t);
const addText = (prev, t) => (prev && !prev.includes("[À compléter]") ? `${prev.trimEnd()} ${t}` : t);

const todo = (c) => !(c || "").trim() || c.includes("[À compléter]");
const TAG = { sun: "bg-[#FFF4DC] text-[#6E5110]", light: "bg-[#FFF8E8] text-[#6E5110]", blue: "bg-[#E8EEF9] text-[#1A52B8]" };
const tagOf = (s) => (todo(s.content) ? ["À compléter", "sun"] : isRx(s.title) ? ["Repris de l'ordonnance", "blue"] : /suivi|contr[ôo]le|rendez-vous|prochain/i.test(s.title) ? ["Repris du contrôle", "blue"]
  : /motif|anamn|histoire/i.test(s.title) ? ["Repris, à relire", "light"] : ["Repris", "blue"]);
const shown = (c) => (c || "").replace("[À compléter]", "").trim();

// Aperçu A5 du compte rendu (même en-tête que l'ordonnance), agrandissable.
export const ReportPreview = ({ sections = [], doctorName, specialty, patientName, age }) => {
  const [big, setBig] = useState(false);
  const date = new Date().toLocaleDateString("fr-FR");
  const sheet = (lg) => (
    <div className={`bg-white rounded-lg border border-[#E3E9F0] shadow-[0_4px_16px_rgba(11,58,92,.10)] aspect-[148/210] overflow-hidden flex flex-col text-[#0B3A5C] ${lg ? "p-8 text-[13px]" : "p-3.5 text-[9.5px]"}`} data-testid={lg ? "report-preview-big" : "report-preview-sheet"}>
      <div className="flex items-start justify-between gap-2"><div><p className={`font-bold ${lg ? "text-[17px]" : "text-[11.5px]"}`}>{doctorName}</p><p className="text-[#1F5FD1] font-semibold">{specialty}</p></div>
        <span className={lg ? "text-[15px]" : "text-[10px]"}><DocSoinsLogo size="1em" /></span></div>
      <div className="flex h-[3px] mt-2"><span className="flex-1 bg-[#1F5FD1]" /><span className="flex-1 bg-[#F2A516]" /><span className="flex-1 bg-[#0B3A5C]" /></div>
      <div className="mt-2 rounded bg-[#F4F6F9] px-2 py-1.5 flex justify-between gap-2"><b>{patientName}{age !== null && age !== undefined ? `, ${age} an${age > 1 ? "s" : ""}` : ""}</b><span>{date}</span></div>
      <p className="text-center font-bold tracking-[3px] mt-3">COMPTE RENDU</p>
      {sections.map((s, i) => <div key={i} className="mt-1.5"><b className="block">{s.title}</b><p className={`text-[#34506B] whitespace-pre-wrap ${lg ? "" : "line-clamp-2"}`}>{shown(s.content) || "…"}</p></div>)}
      <p className="mt-auto pt-2 text-right text-[#9AA9BA]">Signature apposée à la validation</p>
    </div>
  );
  return (
    <div className="bg-white border border-[#E3E9F0] rounded-2xl px-5 py-[18px]" data-testid="report-preview">
      <div className="flex items-center justify-between gap-2 mb-3"><p className="text-base font-semibold">Aperçu du compte rendu</p>
        <button type="button" onClick={() => setBig(true)} className="text-sm font-semibold text-[#1F5FD1] min-h-[36px]" data-testid="report-preview-zoom">Agrandir</button></div>
      {sheet(false)}
      <Dialog open={big} onOpenChange={setBig}><DialogContent className="max-w-[560px] max-h-[92vh] overflow-y-auto"><DialogTitle className="text-[#0B3A5C]">Aperçu du compte rendu</DialogTitle>{sheet(true)}</DialogContent></Dialog>
    </div>
  );
};

const Draft = ({ doc, onChange, treatment = "", dictated, apiRef, onPreview }) => {
  const withRx = (ss) => (doc.status === "DRAFT" && treatment ? ss.map((s) => (isRx(s.title) && (!s.content.trim() || s.content.includes("[À compléter]") || s.content === treatment) ? { ...s, content: treatment, auto: true } : s)) : ss);
  const [sections, setSections] = useState(() => withRx(doc.sections));
  const [open, setOpen] = useState(() => doc.sections.map((s, i) => i < 2 || todo(s.content)));
  useEffect(() => { onPreview?.(sections); }, [sections]); // eslint-disable-line react-hooks/exhaustive-deps
  const [busy, setBusy] = useState("");
  const [focus, setFocus] = useState(null);
  // Dictée de l'étape : dans la rubrique sélectionnée, sinon la première « À compléter ».
  useEffect(() => {
    if (!dictated?.text || doc.status !== "DRAFT") return;
    setSections((ss) => { const i = focus ?? Math.max(0, ss.findIndex((s) => todo(s.content))); return ss.map((x, j) => (j === i ? { ...x, content: addText(x.content, dictated.text), auto: false } : x)); });
  }, [dictated?.n]); // eslint-disable-line react-hooks/exhaustive-deps
  const draft = doc.status === "DRAFT";
  const clean = (ss) => ss.map(({ auto: _a, ...s }) => s);
  // Section « Traitement » : reprise automatique de l'ordonnance signée, enregistrée aussitôt sur le serveur.
  useEffect(() => {
    const next = withRx(doc.sections);
    setSections(next);
    if (draft && next.some((s, i) => s.content !== doc.sections[i]?.content)) api.put(`/reports/${doc.id}`, { sections: clean(next) }).catch(() => {});
  }, [doc, treatment]); // eslint-disable-line react-hooks/exhaustive-deps
  const act = async (k, fn) => { setBusy(k); try { await fn(); } catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); } finally { setBusy(""); } };
  const saveEdits = () => act("save", async () => { const { data } = await api.put(`/reports/${doc.id}`, { sections: clean(sections) }); onChange(data); toast.success(draft ? "Brouillon enregistré" : "Nouvelle version en brouillon"); });
  const validate = async () => {
    const left = sections.filter((s) => todo(s.content)).length;
    if (left && !window.confirm(`${left} rubrique(s) restent à compléter. Signer quand même ?`)) return false;
    setBusy("val");
    try { const { data: saved } = await api.put(`/reports/${doc.id}`, { sections: clean(sections) }); const { data } = await api.post(`/reports/${saved.id}/validate`); onChange(data); toast.success("Compte rendu signé et versé au dossier"); return true; }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); return false; } finally { setBusy(""); }
  };
  if (apiRef) apiRef.current = draft ? { validate, save: () => api.put(`/reports/${doc.id}`, { sections: clean(sections) }).catch(() => {}) } : null;
  useEffect(() => () => { if (apiRef) apiRef.current = null; }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const send = () => act("send", async () => { const { data } = await api.post(`/reports/${doc.id}/send`); onChange({ ...doc, status: "SENT" }); toast.success(data.status === "simulated" ? "Patient prévenu (SMS SIMULÉ)" : "Document envoyé au patient"); });
  const pdf = () => act("pdf", async () => { const { data } = await api.get(`/reports/${doc.id}/document`); downloadReportPDF(data); });
  return (
    <div className="space-y-2" data-testid={`report-${doc.id}`}>
      {!draft && <div className="flex flex-wrap items-center gap-2 text-sm">
        <b>{doc.label}</b><span className="text-xs text-[#5B6E85]">v{doc.version} · {STATUS[doc.status]}</span>
      </div>}
      {draft && doc.ai_generated && <p className="text-xs font-semibold text-[#8A5A00] bg-[#FFF4DB] rounded-lg p-2" data-testid="report-ai-warning">BROUILLON automatique, à vérifier par le médecin. Rien n&apos;est envoyé, imprimé ni versé au dossier avant la signature.</p>}
      {sections.map((s, i) => { const [tl, tc] = tagOf(s); return (
        <div key={i} className={`rounded-xl border ${todo(s.content) ? "border-[#F2C86A] bg-[#FFFCF5]" : "border-[#E3E9F0] bg-[#FAFBFD]"}`} data-testid={`report-rubric-${i}`}>
          <button type="button" onClick={() => setOpen((o) => o.map((x, j) => (j === i ? !x : x)))} className="w-full flex items-center justify-between gap-2 px-4 min-h-[48px] text-left" aria-expanded={!!open[i]} data-testid={`report-toggle-${i}`}>
            <span className="text-sm font-semibold text-[#0B3A5C]">{s.title}</span>
            <span className="flex items-center gap-2"><span className={`rounded-full text-[12px] font-semibold px-2.5 py-0.5 whitespace-nowrap ${TAG[tc]}`} data-testid={todo(s.content) ? `report-todo-${i}` : `report-reused-${i}`}>{tl}</span>
              <ChevronDown className={`w-4 h-4 text-[#8A9AAE] transition-transform ${open[i] ? "rotate-180" : ""}`} /></span></button>
          {open[i] && <div className="px-4 pb-3">
            {helpFor(s.title) && <p className="text-xs text-[#8A94A3] mb-1" data-testid={`report-help-${i}`}>{helpFor(s.title)}</p>}
            <Textarea rows={Math.min(6, Math.max(2, Math.ceil((s.content || "").length / 60)))} value={s.content.includes("[À compléter]") && !s.content.replace("[À compléter]", "").trim() ? "" : s.content} aria-label={s.title} readOnly={!draft}
              placeholder="À compléter (saisie ou dictée)" className={`bg-white ${focus === i ? "border-[#1F5FD1]" : ""}`} onFocus={() => setFocus(i)}
              onChange={(e) => setSections(sections.map((x, j) => (j === i ? { ...x, content: e.target.value, auto: false } : x)))} data-testid={`report-section-${i}`} /></div>}
        </div>
      ); })}
      {draft && <p className="text-[12.5px] text-[#5B6E85] rounded-xl bg-[#F4F8FF] px-4 py-2.5" data-testid="report-editable-hint">Chaque partie reste modifiable jusqu&apos;à la signature.</p>}
      {!draft && <div className="flex flex-wrap gap-2">
        <button type="button" onClick={saveEdits} disabled={!!busy} className={`${btn} border border-[#E2E8F0]`} data-testid="report-save">{busy === "save" ? <Loader2 className="w-4 h-4 animate-spin" /> : <PenLine className="w-4 h-4" />}Modifier (nouvelle version)</button>
        <button type="button" onClick={send} disabled={!!busy} className={`${btn} border border-[#1F5FD1] text-[#1F5FD1]`} data-testid="report-send"><Send className="w-4 h-4" />Envoyer au patient</button>
        <button type="button" onClick={pdf} disabled={!!busy} className={`${btn} border border-[#E2E8F0]`} data-testid="report-pdf"><FileDown className="w-4 h-4" />Imprimer / PDF</button>
      </div>}
      {doc.versions?.length > 0 && <p className="text-[11px] text-[#5B6E85]" data-testid="report-versions">Versions validées : {doc.versions.map((v) => `v${v.version} (${new Date(v.validated_at).toLocaleString("fr-FR")})`).join(" · ")}</p>}
    </div>
  );
};

const AiCounter = ({ ai }) => ai?.available ? (
  <p className={`text-xs ${ai.warning || ai.paused ? "text-[#8A5A00]" : "text-[#5B6E85]"}`} data-testid="report-ai-counter">
    {ai.paused ? "Quota mensuel atteint. Contactez l'administrateur pour l'augmenter." : `${ai.used} / ${ai.quota} brouillons automatiques ce mois-ci${ai.warning ? ". Bientôt atteint" : ""}`}
  </p>) : <p className="text-xs text-[#5B6E85]" data-testid="report-ai-off">Assistant de rédaction non activé pour votre compte : rédigez vous-même.</p>;

// Étape 6 : documents de la consultation (IA en brouillon ou rédaction manuelle), validation obligatoire.
export const ReportSection = ({ patientId, consultRef, form, rxRefs, nextAppt, treatment = "", vitals = "", autoCreate = false, onCreated, onStatus, dictated, apiRef, onPreview }) => {
  const ai = useAiStatus();
  const [tpls, setTpls] = useState([]);
  const [kind, setKind] = useState("compte_rendu");
  const [recipient, setRecipient] = useState("");
  const [docs, setDocs] = useState(null);
  const [busy, setBusy] = useState(false);
  const [edit, setEdit] = useState(false);
  const [terms, setTerms] = useState(false);
  const req = useRef(0);
  const load = useCallback(() => { const n = ++req.current; return api.get(`/reports/patient/${patientId}`).then(({ data }) => { if (n === req.current) setDocs(data.items.filter((d) => d.mine && (!consultRef || d.consult_ref === consultRef))); }).catch(() => {}); }, [patientId, consultRef]);
  useEffect(() => { load(); api.get("/reports/templates").then(({ data }) => setTpls(data.items)).catch(() => {}); }, [load]);
  const tpl = tpls.find((t) => t.kind === kind);
  useEffect(() => { if (docs) onStatus?.(docs[0] ? { id: docs[0].id, status: docs[0].status } : null); }, [docs]); // eslint-disable-line react-hooks/exhaustive-deps
  const canAi = ai?.available && !ai.paused;

  const create = async (useAi) => {
    if (busy || (docs || []).length) return;
    if (useAi && !ai.terms_accepted) { setTerms(true); return; }
    if (useAi && !navigator.onLine) { toast.error("L'assistant de rédaction nécessite du réseau"); return; }
    setBusy(true);
    try {
      const { data } = await api.post("/reports/draft", { patient_id: patientId, kind, use_ai: useAi, ...form, rx_client_refs: rxRefs, recipient, next_appointment: nextAppt || "", treatment, vitals, consult_ref: consultRef || null });
      req.current += 1;
      setDocs((d) => [data, ...(d || []).filter((x) => x.id !== data.id)]); onCreated?.(); toast.success(useAi ? "Brouillon automatique prêt : relisez puis validez" : "Compte rendu pré-rempli : relisez, modifiez puis validez");
    } catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); } finally { setBusy(false); if (useAi) refreshAiStatus(); }
  };
  const accept = async () => { await api.post("/ai/accept-terms"); await refreshAiStatus(); setTerms(false); toast.success("Conditions acceptées"); };
  // Pré-remplissage automatique à l'ouverture de l'étape (motif, notes, diagnostic, traitement, prochain RDV).
  const autoDone = useRef(false);
  useEffect(() => {
    if (!autoCreate || autoDone.current || docs === null || !tpls.length) return;
    autoDone.current = true;
    if (docs.length) { onCreated?.(); return; }
    if (form.motif || form.note || form.diagnosis || treatment) create(false);
  }, [autoCreate, docs, tpls]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div className="space-y-3" data-testid="report-section">
      {!(docs || []).length && <div className="flex flex-wrap gap-2 items-center">
        <select value={kind} onChange={(e) => setKind(e.target.value)} className="h-11 rounded-xl border border-[#E2E8F0] px-3 text-sm bg-white flex-1 min-w-[200px]" data-testid="report-kind">
          {tpls.map((t) => <option key={t.kind} value={t.kind}>{t.label}{t.custom ? " (personnalisé)" : ""}</option>)}
        </select>
        <button type="button" onClick={() => setEdit(!edit)} aria-label="Personnaliser le modèle" className="w-11 h-11 rounded-xl border border-[#E2E8F0] flex items-center justify-center" data-testid="report-template-toggle"><Settings2 className="w-4 h-4" /></button>
      </div>}
      {edit && tpl && <TemplateEditor key={kind + tpl.sections.join()} tpl={tpl} onSaved={setTpls} />}
      {kind === "lettre_orientation" && <Input className="h-11" value={recipient} onChange={(e) => setRecipient(e.target.value)} placeholder="Confrère destinataire (nom, spécialité)" data-testid="report-recipient" />}
      {!(docs || []).length && <div className="flex flex-wrap gap-2">
        {canAi && <button type="button" onClick={() => create(true)} disabled={busy} className={`${btn} bg-[#1F5FD1] text-white`} data-testid="report-generate-ai">{busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4" />}Générer le brouillon automatique</button>}
        <button type="button" onClick={() => create(false)} disabled={busy} className={`${btn} border border-[#E2E8F0]`} data-testid="report-manual"><PenLine className="w-4 h-4" />Rédiger moi-même</button>
      </div>}
      {!(docs || []).length && <AiCounter ai={ai} />}
      {!nextAppt && !(docs || []).length && <p className="text-[11px] text-[#5B6E85]" data-testid="report-followup-hint">Astuce : choisissez le contrôle (étape 6) avant le compte rendu pour qu&apos;il y figure.</p>}
      {terms && (
        <div className="rounded-xl border border-[#C9D9F5] bg-[#F4F8FF] p-3 text-xs space-y-2" data-testid="ai-terms">
          <p>{AI_TERMS} Pour les documents : seules les données nécessaires de la consultation sont envoyées, sans nom ni téléphone.</p>
          <button type="button" onClick={accept} className={`${btn} bg-[#1F5FD1] text-white`} data-testid="ai-terms-accept">J&apos;accepte</button>
        </div>
      )}
      {(docs || []).slice(0, 1).map((d) => <Draft key={d.id} doc={d} treatment={treatment} dictated={dictated} apiRef={apiRef} onPreview={onPreview} onChange={(n) => setDocs((all) => all.map((x) => (x.id === n.id ? n : x)))} />)}
    </div>
  );
};
