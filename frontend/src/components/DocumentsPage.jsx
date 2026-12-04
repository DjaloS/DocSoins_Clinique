import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { titleName, formatGNF, METHOD_LABELS } from "@/lib/format";
import { downloadReportPDF } from "@/lib/reportPdf";
import { downloadPrescriptionPDF } from "@/lib/prescriptionPdf";
import { receiptPdf } from "@/components/PatientReceipts";
import { setPdfSink } from "@/lib/pdfSink";
import { AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle } from "@/components/ui/alert-dialog";
import { Dialog, DialogContent, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { SidePanel } from "@/components/staff/SidePanel";
import { SendToPatientButton } from "@/components/SendToPatient";
import * as pdfjs from "pdfjs-dist/legacy/build/pdf";

pdfjs.GlobalWorkerOptions.workerSrc = `${process.env.PUBLIC_URL || ""}/pdf.worker.min.js`;

const makePdf = async (d) => {
  if (d.type === "rec") receiptPdf(d.receipt);
  else if (d.type === "cr") await downloadReportPDF((await api.get(d.clinic_visit_id ? `/clinic/reports/${d.id}/print` : `/reports/${d.id}/document`)).data);
  else await downloadPrescriptionPDF((await api.get(`/prescriptions/${d.id}/document`)).data);
};
const docTitle = (d) => (d.type === "rec" ? `Reçu, ${formatGNF(d.receipt?.amount_gnf).replace(/[\u202f\u00a0]/g, " ")}` : d.type === "ord" ? "Ordonnance" : "Compte rendu");

// Aperçu d'un document : chaque page du PDF dessinée en image avec pdf.js (ordinateur, Android, iPhone).
export const PdfPreview = ({ doc, onClose }) => {
  const [url, setUrl] = useState(null);
  const [pages, setPages] = useState([]);
  const [err, setErr] = useState(false);
  useEffect(() => {
    let u = null;
    let off = false;
    const render = async (blob) => {
      const pdf = await pdfjs.getDocument({ data: new Uint8Array(await blob.arrayBuffer()) }).promise;
      const width = Math.min(900, window.innerWidth * 0.95) - 32;
      const out = [];
      for (let i = 1; i <= pdf.numPages; i += 1) {
        const page = await pdf.getPage(i);
        const base = page.getViewport({ scale: 1 });
        const vp = page.getViewport({ scale: (width / base.width) * Math.min(window.devicePixelRatio || 1, 2) });
        const c = document.createElement("canvas");
        c.width = vp.width; c.height = vp.height;
        await page.render({ canvasContext: c.getContext("2d"), viewport: vp }).promise;
        out.push(c.toDataURL("image/png"));
      }
      if (!off) setPages(out);
    };
    const noBlob = () => { if (!blobP) throw new Error("no pdf"); return blobP; };
    let blobP;
    setPdfSink((_n, blob) => { u = URL.createObjectURL(blob); setUrl(u); blobP = render(blob); });
    makePdf(doc).then(noBlob).catch(() => !off && setErr(true)).finally(() => setPdfSink(null));
    return () => { off = true; if (u) URL.revokeObjectURL(u); };
  }, [doc]);
  const name = `${docTitle(doc).replace(/[^\wÀ-ÿ ]+/g, "")}.pdf`;
  const dl = url ? <a href={url} download={name} className="min-h-[38px] px-3.5 inline-flex items-center rounded-xl border-[1.5px] border-[#C4D2E4] bg-white text-[13px] font-semibold" data-testid="doc-preview-download">Télécharger</a> : null;
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-[900px] sm:max-w-[900px] w-full sm:w-[95vw] h-[100dvh] max-h-[100dvh] sm:h-[92vh] sm:max-h-[92vh] p-0 pt-0 pb-0 sm:pt-0 sm:pb-0 gap-0 flex flex-col overflow-hidden rounded-none sm:rounded-2xl bg-white text-[#0B3A5C] [&>button]:hidden" data-testid="doc-preview">
        <div className="flex items-center gap-3 px-5 py-3.5 border-b border-[#E3E9F0] shrink-0">
          <div className="min-w-0 flex-1"><DialogTitle className="text-base truncate">{docTitle(doc)}</DialogTitle><DialogDescription className="text-[12.5px] text-[#5B6E85] truncate">{titleName(doc.patient_name)}</DialogDescription></div>
          {dl}
          <button type="button" onClick={onClose} className="text-[13.5px] font-semibold text-[#5B6E85] min-h-[38px]" data-testid="doc-preview-close">Fermer</button></div>
        <div className="flex-1 overflow-y-auto bg-[#EEF2F6] p-4 space-y-4" data-testid="doc-preview-body">
          {pages.map((src, i) => <img key={i} src={src} alt={`Page ${i + 1}`} className="block mx-auto w-full max-w-[868px] bg-white shadow-[0_2px_10px_rgba(11,58,92,0.12)]" data-testid={`doc-preview-page-${i + 1}`} />)}
          {!pages.length && !err && <p className="pt-10 text-center text-sm text-[#5B6E85]" data-testid="doc-preview-loading">Chargement du document…</p>}
          {err && <div className="pt-10 text-center space-y-3" data-testid="doc-preview-error"><p className="text-sm font-semibold">Impossible d&apos;afficher l&apos;aperçu.</p>
            <button type="button" onClick={() => makePdf(doc).catch(() => {})} className="min-h-[42px] px-4 rounded-xl bg-[#1F5FD1] text-white text-[13.5px] font-semibold" data-testid="doc-preview-fallback">Télécharger le document</button></div>}
        </div>
      </DialogContent>
    </Dialog>
  );
};

const sub = (d) => { const day = d.date ? new Date(d.date).toLocaleDateString("fr-FR", { day: "numeric", month: "short", year: "numeric" }) : "";
  return d.type === "rec" ? `${METHOD_LABELS[d.receipt?.method] || "Paiement"} · ${day}` : d.state === "draft" ? `À signer · ${day}` : `${d.type === "ord" ? (d.sent ? "Signée et envoyée" : "Signée") : "Signé"} le ${day}`; };

// Panneau des documents d'une consultation passée, avec « Envoyer au patient ».
export const ApptDocsPanel = ({ appt, patientName, onClose }) => {
  const [items, setItems] = useState(null);
  const [preview, setPreview] = useState(null);
  useEffect(() => { api.get("/documents").then(({ data }) => setItems(data.items.filter((d) => d.appointment_id === appt.id))).catch(() => setItems([])); }, [appt.id]);
  const order = { ord: 0, cr: 1, rec: 2 };
  return (
    <SidePanel title="Documents de la consultation" sub={`${titleName(patientName)} · ${appt.date.slice(8, 10)}/${appt.date.slice(5, 7)}/${appt.date.slice(0, 4)} à ${appt.start_time.slice(0, 2).replace(/^0/, "")} h ${appt.start_time.slice(3, 5)}`} onClose={onClose} testId="appt-docs-panel"
      footer={<><button type="button" onClick={onClose} className="flex-1 min-h-[46px] rounded-xl border border-[#DCE4EE] bg-white font-semibold" data-testid="appt-docs-close">Fermer</button>
        <SendToPatientButton appointmentId={appt.id} label="Envoyer au patient" primary className="flex-1 !min-h-[46px]" testId="appt-docs-send" /></>}>
      {items === null && <p className="text-sm text-[#5B6E85]">Chargement…</p>}
      {items?.length === 0 && <p className="rounded-xl border border-dashed border-[#C4D2E4] px-4 py-5 text-center text-sm text-[#5B6E85]" data-testid="appt-docs-empty">Aucun document pour cette consultation</p>}
      {items?.length > 0 && <div className="divide-y divide-[#EEF2F6]">{[...items].sort((x, y) => order[x.type] - order[y.type]).map((d) => (
        <div key={`${d.type}-${d.id}`} className="flex items-center gap-3 py-3" data-testid={`appt-doc-${d.id}`}>
          <span className={`w-9 h-9 rounded-[10px] flex items-center justify-center text-[11.5px] font-bold shrink-0 ${ICON[d.type]}`}>{ABBR[d.type]}</span>
          <div className="flex-1 min-w-0"><b className="block text-sm truncate">{docTitle(d)}</b><p className="text-[12.5px] text-[#5B6E85] truncate">{sub(d)}</p></div>
          <button type="button" onClick={() => setPreview(d)} className="shrink-0 min-h-[36px] px-3.5 rounded-xl border-[1.5px] border-[#C4D2E4] bg-white text-[13px] font-semibold hover:border-[#1F5FD1]" data-testid={`appt-doc-view-${d.id}`}>Voir</button>
        </div>))}</div>}
      {preview && <PdfPreview doc={preview} onClose={() => setPreview(null)} />}
    </SidePanel>
  );
};

const TABS = [["all", "Tous les documents"], ["todo", "À finaliser"], ["done", "Signés"]];
const TYPES = [["all", "Tous les types"], ["ord", "Ordonnances"], ["cr", "Comptes rendus"], ["rec", "Reçus"]];
const ABBR = { cr: "CR", ord: "Rx", rec: "R" };
const pill = (on) => `min-h-[36px] px-[15px] rounded-full text-[13.5px] font-semibold transition-colors ${on ? "bg-[#0B3A5C] text-white" : "bg-white text-[#0B3A5C]"}`;
const dateFr = (d) => (d ? new Date(d).toLocaleDateString("fr-FR", { day: "numeric", month: "short", year: "numeric" }) : "");

const Row = ({ d, onSign, onView, onDownload, onConsult }) => {
  const draft = d.state === "draft";
  return (
    <div className="flex flex-wrap md:flex-nowrap items-center gap-x-3 gap-y-2 px-3.5 md:px-5 py-3 border-b border-[#EEF2F6] last:border-b-0" data-testid={`doc-row-${d.id}`}>
      <div className="flex-[1_1_100%] md:flex-1 flex items-center gap-3 min-w-0">
        <span className={`w-[38px] h-[38px] rounded-[10px] flex items-center justify-center text-xs font-bold shrink-0 ${d.type === "rec" ? "bg-[#FFF4DC] text-[#6E5110]" : "bg-[#E8EEF9] text-[#1F5FD1]"}`}>{ABBR[d.type]}</span>
        <div className="min-w-0"><b className="font-semibold text-sm block truncate">{d.title}</b><p className="text-[12.5px] text-[#5B6E85] truncate">{titleName(d.patient_name)}, {d.ref}</p></div>
      </div>
      <span className="text-sm md:w-[120px]">{dateFr(d.date)}</span>
      <span className="text-sm text-[#5B6E85] md:w-[70px]">{d.version || "–"}</span>
      <span className="md:w-[150px]"><span className={`inline-flex rounded-full px-2.5 py-1 text-[12.5px] font-semibold whitespace-nowrap ${draft ? "bg-[#FFF4DC] text-[#6E5110]" : "bg-[#E8EEF9] text-[#1A52B8]"}`} data-testid={`doc-state-${d.id}`}>{draft ? "Brouillon, à signer" : d.type === "cr" && d.clinic_visit_id && !d.sent ? "Signé" : "Signé et envoyé"}</span></span>
      <span className="ml-auto md:w-[300px] flex justify-end gap-2">
        {draft ? <button type="button" onClick={() => onSign(d)} className="min-h-[38px] px-3.5 rounded-xl bg-[#1F5FD1] text-white text-[13px] font-semibold shadow-[0_6px_14px_rgba(31,95,209,.25)] hover:bg-[#1A52B8] transition-colors" data-testid={`doc-sign-${d.id}`}>Signer</button>
          : <button type="button" onClick={() => onView(d)} className="min-h-[38px] px-3.5 rounded-xl border-[1.5px] border-[#C4D2E4] bg-white text-[13px] font-semibold hover:border-[#1F5FD1] transition-colors" data-testid={`doc-view-${d.id}`}>Voir</button>}
        {!draft && d.clinic_visit_id && <a href={`/clinique?v=mes_patients&visit=${d.clinic_visit_id}`} className="min-h-[38px] inline-flex items-center px-2 text-[13px] font-semibold text-[#1F5FD1] whitespace-nowrap" data-testid={`doc-consult-${d.id}`}>Voir la consultation</a>}
        {!draft && !d.clinic_visit_id && onConsult && d.appointment_id && <button type="button" onClick={() => onConsult(d)} className="min-h-[38px] px-2 text-[13px] font-semibold text-[#1F5FD1] whitespace-nowrap" data-testid={`doc-consult-${d.id}`}>Voir la consultation</button>}
        {!draft && !onConsult && <button type="button" onClick={() => onDownload(d)} className="min-h-[38px] px-3.5 rounded-xl border-[1.5px] border-[#C4D2E4] bg-white text-[13px] font-semibold hover:border-[#1F5FD1] transition-colors" data-testid={`doc-download-${d.id}`}>Télécharger</button>}
      </span>
    </div>
  );
};

// Page Documents : ordonnances, comptes rendus et reçus (secrétaire : reçus seulement, fournis par le serveur).
// Synthèse de la fiche patient : 5 documents les plus récents, sans tableau ni filtre.
const docMeta = (d) => (d.type === "rec" ? (METHOD_LABELS[d.receipt?.method] || "").toLowerCase().replace("orange money", "Orange Money").replace("mtn mobile money", "MTN Mobile Money") : d.type === "ord" ? "signée" : "signé");
const ICON = { ord: "bg-[#E8EEF9] text-[#1F5FD1]", cr: "bg-[#E6ECF3] text-[#34506B]", rec: "bg-[#FFF4DC] text-[#6E5110]" };
const Compact = ({ rows, total, onView, onSign, onAll }) => (
  <section className="bg-white rounded-2xl border border-[#E3E9F0] px-5 py-[18px] min-w-0" data-testid="my-docs">
    <div className="flex items-center mb-2"><h3 className="text-base font-semibold">Derniers documents</h3><span className="ml-auto text-[12.5px] text-[#5B6E85]" data-testid="my-docs-count">{rows.length} sur {total}</span></div>
    {!rows.length && <p className="text-sm text-[#5B6E85] py-2">Aucun document pour l&apos;instant.</p>}
    {rows.map((d) => { const draft = d.state === "draft"; return (
      <div key={`${d.type}-${d.id}`} className="flex items-center gap-3 py-2.5 border-b border-[#EEF2F6] last:border-b-0 min-w-0" data-testid={`syn-doc-${d.id}`}>
        <span className={`w-9 h-9 rounded-[10px] flex items-center justify-center text-[11.5px] font-bold shrink-0 ${ICON[d.type]}`}>{ABBR[d.type]}</span>
        <div className="flex-1 min-w-0"><b className="block text-sm truncate">{d.type === "rec" ? `Reçu, ${formatGNF(d.receipt?.amount_gnf).replace(/[\u202f\u00a0]/g, " ")}` : d.type === "ord" ? "Ordonnance" : "Compte rendu"}</b>
          <p className="text-[12.5px] text-[#5B6E85] truncate">{dateFr(d.date)} · {draft ? <span className="font-semibold text-[#1F5FD1]">à signer</span> : docMeta(d)}</p></div>
        {draft ? <button type="button" onClick={() => onSign(d)} className="shrink-0 min-h-[36px] px-3.5 rounded-xl bg-[#1F5FD1] text-white text-[13px] font-semibold" data-testid={`syn-doc-sign-${d.id}`}>Signer</button>
          : <button type="button" onClick={() => onView(d)} className="shrink-0 min-h-[36px] px-3.5 rounded-xl border-[1.5px] border-[#C4D2E4] bg-white text-[13px] font-semibold hover:border-[#1F5FD1]" data-testid={`syn-doc-view-${d.id}`}>Voir</button>}
      </div>); })}
    {total > 0 && <button type="button" onClick={onAll} className="mt-2 text-[13.5px] font-semibold text-[#1F5FD1] min-h-[36px] text-left" data-testid="syn-docs-all">Voir les {total} documents dans l&apos;onglet Documents</button>}
  </section>
);

export default function DocumentsPage({ patientId = null, onConsult = null, compact = false, onAll = null, onCount = null, clinic = false }) {
  const { user } = useAuth();
  const sec = user?.role === "secretary";
  const [items, setItems] = useState(null);
  const [params, setParams] = useSearchParams();
  const [tab, setTabRaw] = useState(() => (!patientId && params.get("f") === "todo" ? "todo" : "all"));
  const [type, setType] = useState("all");
  const [only, setOnly] = useState(() => (!patientId ? params.get("doc") : null));
  const [toSign, setToSign] = useState(null);
  const [preview, setPreview] = useState(null);
  const setTab = (k) => { setTabRaw(k); setOnly(null); if (k === "todo") setType("all"); if (!patientId && (params.get("f") || params.get("doc"))) { params.delete("f"); params.delete("doc"); setParams(params, { replace: true }); } };
  useEffect(() => { if (patientId) return; const f = params.get("f"); const d = params.get("doc"); if (f === "todo") { setTabRaw("todo"); setType("all"); } if (d) setOnly(d); }, [params, patientId]);
  const load = useCallback(() => api.get("/documents").then(({ data }) => setItems(data.items)).catch(() => setItems([])), []);
  useEffect(() => { load(); }, [load]);
  const mine = (items || []).filter((d) => (!patientId || d.patient_id === patientId) && !(clinic && d.type === "rec"));
  useEffect(() => { if (items && onCount) onCount(mine.length); }, [items]); // eslint-disable-line react-hooks/exhaustive-deps
  const todoN = mine.filter((d) => d.state === "draft").length;
  const doneN = mine.filter((d) => d.state === "signed").length;
  const rows = only ? mine.filter((d) => d.id === only) : mine.filter((d) => (tab === "all" || (tab === "todo" ? d.state === "draft" : d.state === "signed")) && (type === "all" || d.type === type));
  const sign = async () => {
    const d = toSign;
    setToSign(null);
    try {
      if (d.clinic_visit_id) {
        await api.post(`/clinic/reports/${d.id}/sign`);
        toast.success(`${d.title} signé. Remise au patient depuis la consultation.`);
      } else {
        await api.post(`/reports/${d.id}/validate`);
        await api.post(`/reports/${d.id}/send`);
        toast.success(`${d.title} signé et envoyé dans l'espace de ${titleName(d.patient_name)}`);
      }
      window.dispatchEvent(new Event("docsoins:docs-changed"));
      setOnly(null);
      load();
    } catch (e) {
      const msg = formatApiErrorDetail(e.response?.data?.detail);
      if (!String(msg).startsWith("Ajoutez votre n° d'Ordre")) toast.error(msg);
    }
  };
  const make = makePdf;
  const fail = (e) => toast.error(formatApiErrorDetail(e.response?.data?.detail) || "PDF indisponible");
  const download = (d) => make(d).catch(fail);
  const view = (d) => setPreview(d);
  return (
    <div className="flex flex-col gap-4 text-[#0B3A5C]" data-testid="documents-page">
      {compact && <Compact rows={[...mine].sort((x, y) => String(y.date).localeCompare(String(x.date))).slice(0, 5)} total={mine.length} onView={view} onSign={setToSign} onAll={onAll} />}
      {!compact && <>
      {!patientId && <div><h1 className="text-2xl md:text-[28px] font-semibold">{sec ? "Reçus" : "Documents"}</h1>
        <p className="text-sm text-[#5B6E85]" data-testid="docs-intro">{sec ? "Les reçus de paiement du cabinet. Les ordonnances et comptes rendus restent réservés au médecin." : clinic ? "Ordonnances et comptes rendus de la clinique. Les brouillons attendent votre signature." : "Ordonnances, comptes rendus et reçus de votre cabinet. Les brouillons attendent votre signature."}</p></div>}
      <div className="flex flex-wrap items-center gap-2.5">
        {!sec && <div className="flex gap-1 bg-[#E8EEF9] p-1 rounded-xl overflow-x-auto max-w-full" data-testid="doc-tabs">
          {TABS.map(([k, l]) => <button key={k} type="button" onClick={() => setTab(k)} className={`${pill(tab === k && !only)} whitespace-nowrap`} data-testid={`doc-tab-${k}`}>{k === "todo" ? `${l} (${todoN})` : k === "done" ? `${l} (${doneN})` : l}</button>)}
        </div>}
        {!sec && <label className="flex items-center gap-2 text-[13px] text-[#5B6E85]" data-testid="doc-types">Type :
          <select value={type} onChange={(e) => { setType(e.target.value); setOnly(null); }} className="min-h-[40px] rounded-xl border-[1.5px] border-[#C4D2E4] bg-white px-3 text-[13.5px] font-semibold text-[#0B3A5C] focus:outline-none focus:border-[#1F5FD1]" data-testid="doc-type-select">
            {TYPES.filter(([k]) => !(clinic && k === "rec")).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></label>}
        {only && <button type="button" onClick={() => setTab("all")} className="text-[13.5px] font-semibold text-[#1F5FD1] min-h-[36px]" data-testid="doc-show-all">Voir tous les documents</button>}
        <span className="ml-auto text-[13.5px] text-[#5B6E85]" data-testid="doc-count">{rows.length} document{rows.length > 1 ? "s" : ""}</span>
      </div>
      <div className="bg-white border border-[#E3E9F0] rounded-2xl shadow-[0_1px_2px_rgba(11,58,92,.04),0_6px_18px_rgba(11,58,92,.04)] overflow-hidden">
        <div className="hidden md:flex gap-3 px-5 py-2.5 text-[12.5px] text-[#5B6E85] bg-[#F8FAFC] border-b border-[#EEF2F6]">
          <span className="flex-1">Document et patient</span><span className="w-[120px]">Date</span><span className="w-[70px]">Version</span><span className="w-[150px]">État</span><span className="w-[300px] text-right">Action</span>
        </div>
        {items === null && <p className="p-6 text-sm text-[#5B6E85]">Chargement…</p>}
        {rows.map((d) => <Row key={`${d.type}-${d.id}`} d={d} onSign={setToSign} onView={view} onDownload={download} onConsult={onConsult} />)}
        {items !== null && rows.length === 0 && <div className="px-5 py-7 text-center" data-testid="doc-empty">
          <b>{tab === "todo" && !todoN ? "Aucun document à finaliser" : patientId && !mine.length ? "Aucun document pour l'instant." : "Aucun document dans cette liste"}</b>
          <p className="text-[13.5px] text-[#5B6E85]">{tab === "todo" && !todoN && mine.length ? "Tous vos documents sont signés et envoyés." : !mine.length ? "Les documents apparaîtront ici dès leur création." : "Changez de filtre pour voir les autres documents."}</p></div>}
      </div>
      </>}
      <AlertDialog open={!!toSign} onOpenChange={(o) => !o && setToSign(null)}>
        <AlertDialogContent data-testid="doc-sign-confirm">
          <AlertDialogHeader>
            <AlertDialogTitle>Signer ce document ?</AlertDialogTitle>
            <AlertDialogDescription>{toSign && (toSign.clinic_visit_id ? `${toSign.title} (${toSign.version}) : votre signature est apposée. Un document signé ne se modifie plus ; la remise au patient se fait depuis la consultation.` : `${toSign.title} (${toSign.version}) : votre signature est apposée, puis le document est envoyé dans l'espace de ${titleName(toSign.patient_name)}.`)}</AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel data-testid="doc-sign-cancel">Annuler</AlertDialogCancel>
            <AlertDialogAction className="bg-[#1F5FD1] hover:bg-[#1A52B8]" onClick={sign} data-testid="doc-sign-ok">Signer et envoyer</AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
      {preview && <PdfPreview doc={preview} onClose={() => setPreview(null)} />}
    </div>
  );
}
