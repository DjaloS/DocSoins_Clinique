import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { Loader2 } from "lucide-react";
import api from "@/lib/api";
import { errText, fmtDateTime } from "@/lib/clinic";
import { buildPrescriptionPDF } from "@/lib/prescriptionPdf";
import * as pdfjs from "pdfjs-dist/legacy/build/pdf";
import { Btn, ConfirmBtn, ErrorText, INPUT, useBusy, useLoad, Waiting } from "@/components/clinic/ClinicUi";
import { RequestCard } from "@/components/clinic/ServiceReturns";
import { who } from "@/components/clinic/LabSheet";
import { PharmaTicket } from "@/components/clinic/PharmaTicket";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";

const STATE = { delivre: ["Délivré", "bg-[#E6F6EC] text-[#166534]"], partiel: ["En partie", "bg-[#FFF4DC] text-[#6E5110]"], indisponible: ["Non délivré", "bg-[#FDE8E8] text-[#B42318]"],
  substitue: ["Substitué", "bg-[#E8EEF9] text-[#1A52B8]"], a_traiter: ["À délivrer", "bg-[#EEF2F6] text-[#4E6178]"] };
const day = (iso) => (iso ? new Date(iso).toLocaleDateString("fr-FR") : "");
const calc = (v, q) => (v === "" ? "a_traiter" : Number(v) >= q ? "delivre" : Number(v) > 0 ? "partiel" : "indisponible");
const ORANGE = "bg-[#FFF4DC] text-[#6E5110]";

// Règle unique d'état (liste, détail, patients) : calculée par le serveur.
export const rxTag = (r) => ({
  todo: ["À délivrer", ORANGE], partial: ["Délivrée en partie", ORANGE], missing: [`Délivrée · ${r.missing} non délivré${r.missing > 1 ? "s" : ""}`, ORANGE],
  none: ["Non délivrée", "bg-[#FDE8E8] text-[#B42318]"], delivered: ["Délivrée", "bg-[#E6F6EC] text-[#166534]"] }[r.state] || ["À délivrer", ORANGE]);
export const RxTag = ({ r, testId }) => { const [l, c] = rxTag(r); return <span className={`rounded-full px-2 py-0.5 text-[12px] font-semibold whitespace-nowrap ${c}`} data-testid={testId}>{l}</span>; };
const SMALL = "min-h-[36px] px-3 rounded-lg border text-[13px] font-semibold bg-white";

pdfjs.GlobalWorkerOptions.workerSrc = `${process.env.PUBLIC_URL || ""}/pdf.worker.min.js`;
// Une page rendue presque blanche n'est pas une ordonnance affichée.
const inked = (c) => { const d = c.getContext("2d").getImageData(0, 0, c.width, c.height).data; let n = 0;
  for (let i = 0; i < d.length; i += 64) { if (d[i] < 220 || d[i + 1] < 220 || d[i + 2] < 220) n += 1; } return n > 150; };

const renderRx = async (rx) => {
  const d = await buildPrescriptionPDF(rx, "a4");
  const buf = d.output("arraybuffer");
  const pdf = await pdfjs.getDocument({ data: new Uint8Array(buf.slice(0)) }).promise;
  const pages = [];
  for (let i = 1; i <= pdf.numPages; i += 1) {
    const pg = await pdf.getPage(i); const vp = pg.getViewport({ scale: 1.6 });
    const c = document.createElement("canvas"); c.width = Math.floor(vp.width); c.height = Math.floor(vp.height);
    const ctx = c.getContext("2d"); ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, c.width, c.height);
    await pg.render({ canvasContext: ctx, viewport: vp }).promise;
    if (i === 1 && !inked(c)) throw new Error("page rendue vide");
    pages.push(c.toDataURL("image/png"));
  }
  return { url: URL.createObjectURL(new Blob([buf], { type: "application/pdf" })), pages };
};

// Ordonnance signée du médecin : le PDF A4 existant (en couleur) en images ; l'impression utilise le même PDF. Jamais de cadre blanc.
const RxDoc = ({ rx }) => {
  const [doc, setDoc] = useState(null);
  const [n, setN] = useState(0);
  const frame = useRef(null);
  useEffect(() => {
    let live = true;
    let got = null;
    setDoc(null);
    const t = setTimeout(() => { if (live && !got) setDoc({ err: "délai dépassé" }); }, 20000);
    renderRx(rx).then((x) => { got = x; if (live) setDoc(x); else URL.revokeObjectURL(x.url); })
      .catch((e) => { console.error("[Pharmacie] Ordonnance indisponible :", e); if (live) setDoc({ err: String(e?.message || e) }); });
    return () => { live = false; clearTimeout(t); if (got) URL.revokeObjectURL(got.url); };
  }, [rx, n]);
  const print = () => { try { frame.current.contentWindow.focus(); frame.current.contentWindow.print(); } catch { window.open(doc.url, "_blank"); } };
  const fail = (e) => { console.error("[Pharmacie] Image de l'ordonnance non affichée", e); setDoc({ err: "image" }); };
  return <div className="space-y-2 min-w-0" data-testid="pharma-rx-doc">
    {!doc && <div className="flex items-center justify-center gap-2 aspect-[210/297] max-h-[70vh] rounded-xl border border-[#E3E9F0] bg-white text-sm text-[#5B6E85]" data-testid="pharma-rx-loading"><Loader2 className="w-5 h-5 animate-spin" />Chargement de l&apos;ordonnance…</div>}
    {doc?.err && <div className="flex flex-col items-center justify-center gap-3 py-10 rounded-xl border border-[#F4C7C7] bg-[#FDF0F0] text-center" data-testid="pharma-rx-error">
      <p className="font-semibold text-[#B42318]">Ordonnance indisponible</p><Btn kind="ghost" onClick={() => setN((x) => x + 1)} data-testid="pharma-rx-retry">Réessayer</Btn></div>}
    {doc?.pages?.map((src, i) => <img key={i} src={src} onError={fail} alt={`Ordonnance signée, page ${i + 1}`} className="w-full rounded-xl border border-[#E3E9F0] bg-white shadow-sm" data-testid={`pharma-rx-page-${i}`} />)}
    {doc?.url && <><iframe ref={frame} title="Impression de l'ordonnance" src={doc.url} className="hidden" /><Btn kind="ghost" onClick={print} data-testid="pharma-rx-print">Imprimer l&apos;ordonnance</Btn></>}
  </div>;
};

const Ask = ({ ask, onClose, onOk }) => {
  const [t, setT] = useState("");
  const [qty, setQty] = useState("");
  const [eq, setEq] = useState("");
  if (!ask) return null;
  const sub = ask.kind === "substitute";
  const ok = t.trim().length >= 3 && (!sub || (eq.trim().length >= 2 && Number(qty) >= 1 && Number(qty) <= ask.q));
  return <Dialog open onOpenChange={(o) => !o && onClose()}><DialogContent className="max-w-md" data-testid="pharma-ask-dialog">
    <DialogHeader><DialogTitle className="font-heading text-[#0B3A5C]">{ask.title}</DialogTitle><DialogDescription className="text-sm text-[#34506B]">{ask.text}</DialogDescription></DialogHeader>
    {sub && <><input className={INPUT} placeholder="Médicament remis, ex. Paracétamol 1 g" value={eq} onChange={(e) => setEq(e.target.value)} data-testid="pharma-sub-name" />
      <input className={INPUT} type="number" min="1" max={ask.q} placeholder={`Quantité en boîtes, ex. 1 (max ${ask.q})`} value={qty} onChange={(e) => setQty(e.target.value)} data-testid="pharma-sub-qty" /></>}
    <textarea className={`${INPUT} min-h-[70px] py-2`} placeholder={ask.ph} value={t} onChange={(e) => setT(e.target.value)} data-testid="pharma-ask-reason" />
    <Btn disabled={!ok} onClick={() => onOk({ reason: t.trim(), equivalent: eq.trim(), quantity: Number(qty) })} data-testid="pharma-ask-ok">Confirmer</Btn>
  </DialogContent></Dialog>;
};

export const PharmaSheet = ({ rid, onBack }) => {
  const { data: r, err, load } = useLoad(() => api.get(`/clinic/pharmacy/requests/${rid}`).then((x) => x.data), [rid]);
  return r ? <Sheet key={r.history?.length + JSON.stringify(r.lines.map((l) => l.state))} r={r} onBack={onBack} reload={load} /> : <Waiting data={r} err={err} load={load} />;
};

// Une ligne : grille sur grand écran (Médicament · Prescrit · Délivré · État), carte sur mobile ; boutons et motif toujours dessous.
const Line = ({ l, fixed, val, onVal, onSub, onNo }) => {
  const st = fixed ? l.state : calc(val, l.prescribed);
  const [lbl, cls] = STATE[st];
  return <div className="grid grid-cols-[minmax(0,1fr)_auto] md:grid-cols-[minmax(0,2.2fr)_minmax(0,1fr)_minmax(0,1.3fr)_minmax(0,1fr)] gap-x-3 gap-y-2 items-center rounded-xl border border-[#E3E9F0] p-3 md:rounded-none md:border-0 md:border-t md:border-[#EEF2F6] md:px-2 md:py-3" data-testid={`pharma-line-${l.id}`}>
    <p className="order-1 font-semibold text-[15px] break-words">{l.name}</p>
    <span className={`order-2 md:order-4 justify-self-end md:justify-self-start rounded-full px-2.5 py-0.5 text-[12.5px] font-semibold whitespace-nowrap ${cls}`} data-testid={`pharma-state-${l.id}`}>{lbl}</span>
    <p className="order-3 md:order-2 col-span-2 md:col-span-1 text-sm text-[#34506B]"><span className="md:hidden">Prescrit : </span>{l.quantity || `${l.prescribed} boîte${l.prescribed > 1 ? "s" : ""}`}</p>
    <div className="order-4 md:order-3 col-span-2 md:col-span-1 flex items-center gap-1.5 text-sm"><span className="md:hidden text-[#34506B]">Délivré</span>
      {fixed ? <b>{l.delivered}</b> : <input aria-label={`Délivré ${l.name}`} type="number" min="0" max={l.prescribed} className="w-[64px] min-h-[38px] rounded-lg border-[1.5px] border-[#C4D2E4] px-2 text-center font-semibold" value={val}
        onChange={(e) => onVal(e.target.value === "" ? "" : String(Math.min(l.prescribed, Math.max(0, Number(e.target.value)))))} data-testid={`pharma-qty-${l.id}`} />}
      <span className="text-[#5B6E85] whitespace-nowrap">sur {l.prescribed}</span></div>
    {l.reason && <p className="order-5 col-span-2 md:col-span-4 text-[13px] text-[#B42318] break-words" data-testid={`pharma-reason-${l.id}`}>{l.equivalent ? `Remis : ${l.equivalent} · ` : ""}motif : {l.reason}</p>}
    {!fixed && <div className="order-6 col-span-2 md:col-span-4 flex flex-wrap gap-2">
      <button type="button" onClick={onSub} className={`${SMALL} border-[#1F5FD1] text-[#1F5FD1]`} data-testid={`pharma-sub-${l.id}`}>Substituer</button>
      <button type="button" onClick={onNo} className={`${SMALL} border-[#1F5FD1] text-[#1F5FD1]`} data-testid={`pharma-unavailable-${l.id}`}>Non délivré</button></div>}
  </div>;
};

const Sheet = ({ r, onBack, reload }) => {
  const closed = ["delivree", "non_faite", "annulee"].includes(r.status);
  const [vals, setVals] = useState(() => Object.fromEntries(r.lines.map((l) => [l.id, l.state === "a_traiter" ? String(l.prescribed) : String(l.delivered)])));
  const [ask, setAsk] = useState(null);
  const [e2, setE2] = useState("");
  const [busy, run] = useBusy();
  const post = (l, body, extra = {}) => api.post(`/clinic/pharmacy/requests/${r.id}/lines/${l.id}`, { ...body, seen_at: l.at || null, expired_ok: r.expired, ...extra });
  const retry = (l, body, e) => { const d = e.response?.data?.detail;
    if (d?.code === "ALLERGY") return new Promise((res, rej) => setAsk({ title: "Allergie du patient", text: d.message, ph: "Motif pour continuer, ex. avis du médecin obtenu", q: 0, onOk: (a) => post(l, body, { allergy_reason: a.reason }).then(res, rej) }));
    throw e; };
  const send = (l, body) => post(l, body).catch((e) => retry(l, body, e));
  const changed = r.lines.filter((l) => !["indisponible", "substitue"].includes(l.state) && vals[l.id] !== "" && Number(vals[l.id]) !== l.delivered && Number(vals[l.id]) > 0);
  const saveAll = async () => { for (const l of changed) await send(l, { action: "deliver", quantity: Number(vals[l.id]) }); };
  const save = () => run(() => saveAll().then(() => { toast.success("Enregistré"); setE2(""); reload(); }).catch((e) => { setE2(errText(e)); reload(); }));
  const confirm = () => run(() => saveAll().then(() => api.post(`/clinic/pharmacy/requests/${r.id}/close`)).then(() => { toast.success("Délivrance confirmée, le médecin est notifié"); onBack(); })
    .catch((e) => { setE2(errText(e)); reload(); }));
  const line = (l, kind) => setAsk(kind === "substitute" ? { kind, title: `Substituer ${l.name}`, text: "Le médecin est informé avec le motif.", ph: "Motif, ex. rupture de stock", q: l.prescribed,
    onOk: (a) => run(() => send(l, { action: "substitute", equivalent: a.equivalent, quantity: a.quantity, reason: a.reason }).then(() => { setAsk(null); reload(); }).catch((e) => { setAsk(null); setE2(errText(e)); reload(); })) }
    : { kind, title: `Non délivré : ${l.name}`, text: "Motif obligatoire. Le médecin est informé ; la ligne n'est pas facturée.", ph: "Motif, ex. rupture", q: 0,
      onOk: (a) => run(() => send(l, { action: "unavailable", quantity: 0, reason: a.reason }).then(() => { setAsk(null); reload(); }).catch((e) => { setAsk(null); setE2(errText(e)); reload(); })) });
  const okAsk = ask && { ...ask, onOk: (a) => { const f = ask.onOk(a); if (!ask.kind) { setAsk(null); } return f; } };
  return (
    <div className={`space-y-4 text-[#0B3A5C] w-full min-w-0 ${closed ? "" : "max-md:pb-20"}`} data-testid="pharma-sheet">
      <button type="button" onClick={onBack} className="min-h-[36px] text-sm font-semibold text-[#1F5FD1]" data-testid="pharma-sheet-back">← Retour aux ordonnances</button>
      <div className="flex flex-wrap items-center gap-2"><p className="text-lg font-semibold break-words" data-testid="pharma-sheet-patient">{r.patient_name} <span className="text-[14px] font-normal text-[#5B6E85]">{who(r)} · {r.prescription_code || "—"}</span></p>
        <RxTag r={r} testId="pharma-sheet-state" />
        {r.valid_until && <span className={`rounded-full px-2.5 py-1 text-[12.5px] font-semibold ${r.expired ? "bg-[#FDE8E8] text-[#B42318]" : "bg-[#E6F6EC] text-[#166534]"}`} data-testid="pharma-valid-until">Valable jusqu&apos;au {day(r.valid_until)}</span>}
        <span className="rounded-full px-2.5 py-1 text-[12.5px] font-semibold bg-[#E8EEF9] text-[#1A52B8]" data-testid="pharma-renewals">Renouvelable {r.renewals || 0} fois · délivrée {r.times_dispensed} fois</span></div>
      {r.expired && <p className="rounded-xl bg-[#FDE8E8] px-4 py-3 text-sm font-semibold text-[#B42318]" data-testid="pharma-expired">Ordonnance expirée : la délivrance demande votre confirmation.</p>}
      {r.allergies.length > 0 && <p className="rounded-xl bg-[#FDE8E8] px-4 py-3 text-sm font-semibold text-[#B42318]" data-testid="pharma-allergy-banner">Allergie du patient : {r.allergies.join(", ")}</p>}
      <div className="grid xl:grid-cols-[36%_minmax(0,1fr)] gap-4 items-start">
        {r.rx ? <div className="w-full max-w-[640px] xl:max-w-none mx-auto xl:mx-0 min-w-0"><RxDoc rx={r.rx} /></div> : <p className="text-sm text-[#5B6E85]">Ordonnance signée non jointe à cette demande.</p>}
        <div className="bg-white border border-[#E3E9F0] rounded-2xl p-3 md:p-4 space-y-3 min-w-0" data-testid="pharma-lines">
          <div className="hidden md:grid grid-cols-[minmax(0,2.2fr)_minmax(0,1fr)_minmax(0,1.3fr)_minmax(0,1fr)] gap-x-3 rounded-lg bg-[#F4F8FF] px-2 py-2 text-[12.5px] font-semibold text-[#5B6E85]">
            <span>Médicament</span><span>Prescrit</span><span>Délivré</span><span>État</span></div>
          <div className="space-y-2 md:space-y-0">{r.lines.map((l) => <Line key={l.id} l={l} fixed={closed || ["indisponible", "substitue"].includes(l.state)} val={vals[l.id]}
            onVal={(v) => setVals({ ...vals, [l.id]: v })} onSub={() => line(l, "substitute")} onNo={() => line(l, "unavailable")} />)}</div>
          <ErrorText testId="pharma-error">{e2}</ErrorText>
          {!closed && <div className="max-md:fixed max-md:inset-x-0 max-md:bottom-0 max-md:shadow-[0_-4px_12px_rgba(11,58,92,0.08)] md:sticky md:bottom-0 z-20 md:-mx-4 px-3 md:px-4 py-2 bg-white/95 backdrop-blur border-t border-[#EEF2F6] flex flex-wrap justify-end gap-2" data-testid="pharma-actions">
            <Btn kind="ghost" disabled={busy} onClick={save} data-testid="pharma-save">Enregistrer</Btn>
            <ConfirmBtn disabled={busy} onConfirm={confirm} data-testid="pharma-confirm" title={r.expired ? "Ordonnance expirée : délivrer quand même ?" : "Confirmer la délivrance ?"} ok="Confirmer"
              text={`Votre nom et l'heure sont enregistrés. ${r.expired ? "La date de validité est dépassée. " : ""}${r.lines.every((l) => Number(vals[l.id] || 0) === 0) ? "Aucune quantité délivrée : l'ordonnance sera « Non délivrée »." : r.lines.some((l) => Number(vals[l.id] || 0) < l.prescribed) ? "Une quantité inférieure au prescrit laisse l'ordonnance « Délivrée en partie »." : ""}`}>{r.status === "partielle" ? "Confirmer le complément" : "Confirmer la délivrance"}</ConfirmBtn></div>}
          <div className="flex flex-wrap gap-2"><PharmaTicket r={r} /></div>
          {(r.log.length > 0 || r.visa_name) && <ul className="text-[13px] text-[#34506B] space-y-0.5 border-t border-[#EEF2F6] pt-2 break-words" data-testid="pharma-history">{r.log.map((x, i) => <li key={i}>Historique : {x.name} · {STATE[x.state][0]} · {x.by_name} · {fmtDateTime(x.at)}</li>)}
            {r.visa_name && <li>Délivrance confirmée par {r.visa_name} · {fmtDateTime(r.visa_at)}</li>}</ul>}
        </div>
      </div>
      <RequestCard r={{ ...r, service: "pharmacie", lines: [] }} testId={`pharma-req-${r.id}`} onChange={reload} />
      <Ask key={ask?.title} ask={okAsk} onClose={() => setAsk(null)} onOk={(a) => okAsk.onOk(a)} />
    </div>
  );
};
