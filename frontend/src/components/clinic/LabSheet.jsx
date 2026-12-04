import { useState } from "react";
import { toast } from "sonner";
import api from "@/lib/api";
import { errText, fmtDateTime, fmtTime } from "@/lib/clinic";
import { printLabResult } from "@/lib/clinicPrint";
import { Btn, ConfirmBtn, ErrorText, INPUT, useBusy, useLoad, Waiting } from "@/components/clinic/ClinicUi";
import { CatalogSearch } from "@/components/clinic/CatalogSearch";
import { LabPhotos } from "@/components/clinic/LabPhoto";
import { RequestCard } from "@/components/clinic/ServiceReturns";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";

const QUICK = ["Hémolyse, à reprélever", "Analyse extérieure, 48 h", "Patient non à jeun", "Tube insuffisant"];
const UNDONE = ["Échantillon insuffisant", "Échantillon hémolysé", "Réactif indisponible", "Patient parti avant le prélèvement"];
const num = (v) => { const n = parseFloat(String(v ?? "").replace(",", ".")); return Number.isNaN(n) ? null : n; };
export const indicator = (x) => {
  const v = num(x.value); const lo = num(x.ref_low); const hi = num(x.ref_high);
  if (v === null || (lo === null && hi === null)) return null;
  return lo !== null && v < lo ? "bas" : hi !== null && v > hi ? "haut" : "normal";
};
export const refText = (x) => (x.ref_low && x.ref_high ? `${x.ref_low} – ${x.ref_high}` : x.ref_high ? `< ${x.ref_high}` : x.ref_low ? `> ${x.ref_low}` : "—");
const SEX = { M: "H", F: "F", H: "H" };
const GROUPS = [["nn", "N.-né (0–28 j)"], ["enfant", "Enfant (28 j–13 ans)"], ["homme", "Homme"], ["femme", "Femme"]];
const GLABEL = { nn: "Nouveau-né", enfant: "Enfant", homme: "Homme", femme: "Femme" };
// Colonne de référence de l'hémogramme : nouveau-né 0 à 28 jours, enfant jusqu'à 13 ans, puis homme ou femme.
export const ageGroup = (pt) => {
  if (!pt) return null;
  if (pt.age_days != null && pt.age_days <= 28) return "nn";
  if (pt.age != null && pt.age < 14) return "enfant";
  if (pt.age == null || !pt.sex) return null;
  return /^f/i.test(pt.sex) ? "femme" : "homme";
};
const rr = (x) => (x ? `${x[0]} – ${x[1]}` : "—");
export const who = (r) => [SEX[r.patient?.sex] || "", r.patient?.age != null && `${r.patient.age} ans`, r.patient?.ds_code].filter(Boolean).join(" · ");

const Ind = ({ x }) => { const k = indicator(x); if (!k) return <span className="text-[#9AA9BA]">—</span>;
  return <span className={`rounded-full px-2.5 py-0.5 text-[12.5px] font-semibold whitespace-nowrap ${k === "normal" ? "bg-[#E6F6EC] text-[#166534]" : "bg-[#FDE8E8] text-[#B42318]"}`}>{k === "haut" ? "↑ élevé" : k === "bas" ? "↓ bas" : "normal"}</span>; };

const initRows = (r) => {
  const sheetOf = (lid) => r.sheets[lid]?.sheet || "Autres";
  const g = ageGroup(r.patient);
  const withRefs = (pa) => (pa?.refs ? { refs: pa.refs, ref_low: pa.refs[g]?.[0] || "", ref_high: pa.refs[g]?.[1] || "" } : {});
  const paramOf = (lid, name) => (r.sheets[lid]?.params || []).find((pa) => pa.name === name);
  if (r.results.length) return r.results.map((x) => ({ ...x, sheet: x.sheet || sheetOf(x.line_id), ...(paramOf(x.line_id, x.analyte)?.refs ? { refs: paramOf(x.line_id, x.analyte).refs } : {}) }));
  return r.lines.flatMap((l) => (r.sheets[l.id]?.params || [{ name: l.name }]).map((pa) => ({ line_id: l.id, analyte: pa.name, value: "", unit: pa.unit || "", ref_low: pa.ref_low || "", ref_high: pa.ref_high || "", sheet: sheetOf(l.id), ...withRefs(pa) })));
};

const NotDone = ({ r, onDone }) => {
  const [open, setOpen] = useState(false);
  const [why, setWhy] = useState("");
  const [busy, run] = useBusy();
  const [err, setErr] = useState("");
  const send = () => run(() => api.post(`/clinic/lab/requests/${r.id}/not-done`, { reason: why }).then(() => { toast.success("Analyse non réalisée : le médecin est informé"); setOpen(false); onDone(); }).catch((e) => setErr(errText(e))));
  return <>
    <Btn kind="ghost" onClick={() => setOpen(true)} data-testid="lab-not-done">Analyse non réalisée…</Btn>
    <Dialog open={open} onOpenChange={setOpen}><DialogContent className="max-w-md" data-testid="lab-not-done-dialog">
      <DialogHeader><DialogTitle className="font-heading text-[#0B3A5C]">Analyse non réalisée</DialogTitle>
        <DialogDescription className="text-sm text-[#34506B]">Le motif est obligatoire. Le médecin est informé et l&apos;analyse n&apos;est pas facturée à la Caisse.</DialogDescription></DialogHeader>
      <div className="flex flex-wrap gap-1.5">{UNDONE.map((q) => <button key={q} type="button" onClick={() => setWhy(q)} className="rounded-full border border-[#C4D2E4] px-3 py-1.5 text-[13px] text-[#0B3A5C]" data-testid={`lab-not-done-quick-${q}`}>{q}</button>)}</div>
      <textarea className={`${INPUT} min-h-[80px] py-2`} placeholder="ex. échantillon insuffisant" value={why} onChange={(e) => setWhy(e.target.value)} data-testid="lab-not-done-reason" />
      <ErrorText>{err}</ErrorText>
      <Btn disabled={busy || why.trim().length < 3} onClick={send} data-testid="lab-not-done-confirm">Confirmer : analyse non réalisée</Btn>
    </DialogContent></Dialog></>;
};

// Écran 2 : saisie des résultats. Seules les analyses demandées, en onglets par fiche ; validation réservée au responsable (contrôlée par le serveur).
export const LabSheet = ({ rid, onBack }) => {
  const { data: r, err, load } = useLoad(() => api.get(`/clinic/lab/requests/${rid}`).then((x) => x.data), [rid]);
  return r ? <Sheet key={`${r.status}-${r.result_versions.length}`} r={r} onBack={onBack} reload={load} /> : <Waiting data={r} err={err} load={load} />;
};

const Sheet = ({ r, onBack, reload }) => {
  const [rows, setRows] = useState(() => initRows(r));
  const [comment, setComment] = useState(r.comment);
  const [fix, setFix] = useState(false);
  const [imp, setImp] = useState(false);
  const [crit, setCrit] = useState(null);
  const [err, setErr] = useState("");
  const [busy, run] = useBusy();
  const sheets = [...new Set(rows.map((x) => x.sheet))];
  const [tab, setTab] = useState(sheets[0]);
  const done = r.status === "prete" || r.status === "non_faite";
  const ro = done && !fix;
  const clean = rows.map(({ line_id, analyte, value, unit, ref_low, ref_high }) => ({ line_id, analyte, value, unit, ref_low, ref_high }));
  const missing = [...new Set(rows.filter((x) => !String(x.value ?? "").trim()).map((x) => x.analyte))];
  const set = (i, v) => setRows(rows.map((x, j) => (j === i ? { ...x, value: v } : x)));
  const call = (fn, ok) => run(async () => { setErr(""); try { await fn(); toast.success(ok); setCrit(null); setFix(false); reload(); } catch (e) { const d = e.response?.data?.detail; if (d?.code === "CRITICAL") setCrit(d); else setErr(errText(e)); } });
  const save = (draft) => call(() => api.put(`/clinic/lab/requests/${r.id}/results`, { rows: clean, comment, draft }), draft ? "Brouillon enregistré" : "Envoyé à validation");
  const validate = (reason) => call(() => api.post(`/clinic/lab/requests/${r.id}/${fix ? "correct" : "validate"}`, { rows: clean, comment, critical_reason: reason }), fix ? "Version corrigée envoyée au médecin" : "Validé et envoyé au médecin");
  const addRow = (it) => { const s = tab || "Autres"; setRows([...rows, { line_id: r.lines[0].id, analyte: it.name, value: "", unit: "", ref_low: "", ref_high: "", sheet: s }]); };
  const collect = () => call(() => api.post(`/clinic/requests/${r.id}/status`, { status: "en_cours" }), "Échantillon reçu");
  const editable = ["en_cours", "a_valider", "partielle"].includes(r.status) || fix;
  const last = r.result_versions[r.result_versions.length - 1];
  return (
    <div className="space-y-4 text-[#0B3A5C] pb-6" data-testid="lab-sheet">
      <button type="button" onClick={onBack} className="min-h-[36px] text-sm font-semibold text-[#1F5FD1]" data-testid="lab-sheet-back">← Retour aux analyses</button>
      <div className="bg-white border border-[#E3E9F0] rounded-2xl p-4 md:p-5 space-y-4">
        <div className="flex flex-wrap items-start gap-3">
          <div className="flex-[1_1_260px] min-w-0">
            <p className="text-lg font-semibold" data-testid="lab-sheet-patient">{r.patient_name} <span className="text-[14px] font-normal text-[#5B6E85]">{who(r)} · N° d&apos;examen {r.exam_number || "—"}</span>
              {r.priority === "urgente" && <span className="ml-2 rounded-full px-2.5 py-0.5 text-[12.5px] font-semibold bg-[#FDE8E8] text-[#B42318]" data-testid="lab-sheet-urgent">Urgent</span>}</p>
            <p className="text-[13.5px] text-[#5B6E85]">Demandé par {r.doctor_name || r.by_name} à {fmtTime(r.created_at)}{r.clinical_info && ` · Renseignement : ${r.clinical_info}`}{r.note && ` · Consigne : ${r.note}`}</p>
            {r.sample && <p className="text-[13px] text-[#5B6E85]" data-testid="lab-sheet-sample">Échantillon reçu par {r.sample.by_name} à {fmtTime(r.sample.at)}</p>}
          </div>
          {editable && !fix && <Btn kind="ghost" onClick={() => setImp(!imp)} data-testid="lab-sheet-import">Importer photo ou PDF</Btn>}
        </div>
        {r.status === "recue" && <div className="flex flex-wrap items-center gap-3 rounded-xl bg-[#FFF4DC] px-4 py-3"><p className="flex-1 text-sm font-semibold text-[#5C4510]">Échantillon pas encore reçu : la saisie s&apos;ouvre après réception.</p>
          <Btn disabled={busy} onClick={collect} data-testid="lab-sheet-collect">Échantillon reçu</Btn><NotDone r={r} onDone={reload} /></div>}
        {r.status === "non_faite" && <p className="rounded-xl bg-[#FDE8E8] px-4 py-3 text-sm font-semibold text-[#B42318]" data-testid="lab-sheet-undone">Analyse non réalisée : {r.undone_reason}</p>}
        {(imp || r.photos.length > 0) && <LabPhotos r={r} onDone={reload} />}
        {r.status !== "recue" && r.status !== "non_faite" && <>
          {sheets.length > 1 && <div className="flex flex-wrap gap-2" role="tablist" data-testid="lab-sheet-tabs">{sheets.map((s) => <button key={s} type="button" role="tab" aria-selected={tab === s} onClick={() => setTab(s)}
            className={`min-h-[40px] px-4 rounded-full text-sm font-semibold border ${tab === s ? "bg-[#0B3A5C] text-white border-[#0B3A5C]" : "bg-white border-[#C4D2E4]"}`} data-testid={`lab-sheet-tab-${s}`}>{s}</button>)}</div>}
          {(() => { const shown = rows.map((x, i) => [x, i]).filter(([x]) => x.sheet === tab || sheets.length < 2); const byAge = shown.some(([x]) => x.refs); const g = ageGroup(r.patient); return <>
          {byAge && <p className="text-[13px] text-[#5B6E85]" data-testid="lab-sheet-age-group">{g ? `${who(r)} → colonne « ${GLABEL[g]} ». Les autres colonnes restent grises et non modifiables.` : "Âge ou sexe du patient inconnu : aucune colonne choisie, indicateur non calculé."}</p>}
          <div className="overflow-x-auto"><table className={`w-full text-sm ${byAge ? "min-w-[860px]" : "min-w-[520px]"}`} data-testid="lab-sheet-table">
            <thead><tr className="text-left text-[12.5px] text-[#5B6E85] bg-[#F4F8FF]"><th className="py-2 px-2 font-semibold">{byAge ? "Paramètre" : "Analyse"}</th><th className="font-semibold">Résultat</th><th className="font-semibold">Unité</th>
              {byAge ? GROUPS.map(([k, l]) => <th key={k} className={`font-semibold px-1 ${k === g ? "bg-[#E3ECFB] text-[#0B3A5C]" : ""}`} data-testid={`lab-col-${k}`}>{l}</th>) : <th className="font-semibold">Référence</th>}<th className="font-semibold px-1">Indicateur</th></tr></thead>
            <tbody>{shown.map(([x, i]) => <tr key={i} className="border-t border-[#EEF2F6]" data-testid={`lab-row-${i}`}>
              <td className="py-2 px-2">{x.analyte}</td>
              <td className="pr-2">{ro || !editable ? <b>{x.value || "—"}</b> : <input aria-label={`Résultat ${x.analyte}`} inputMode="decimal" className="w-[90px] min-h-[38px] rounded-lg border-[1.5px] border-[#C4D2E4] px-2 text-center font-semibold" value={x.value} onChange={(e) => set(i, e.target.value)} data-testid={`lab-row-value-${i}`} />}</td>
              <td className="pr-2 text-[#5B6E85]">{x.unit || "—"}</td>
              {byAge ? GROUPS.map(([k]) => <td key={k} className={`px-1 ${k === g ? "bg-[#EEF3FC] font-bold text-[#0B3A5C]" : "text-[#9AA9BA]"}`}>{rr(x.refs?.[k])}</td>) : <td className="pr-2 text-[#5B6E85]">{refText(x)}</td>}<td className="px-1"><Ind x={x} /></td></tr>)}</tbody></table></div></>; })()}
          {editable && <div className="max-w-md"><CatalogSearch kind="lab" suggest={false} placeholder="Ajouter une analyse (catalogue)" onPick={addRow} testId="lab-sheet-add" /></div>}
          <label className="block text-[13px] font-semibold">Commentaire <span className="font-normal text-[#5B6E85]">(facultatif)</span>
            <textarea readOnly={!editable} className={`${INPUT} mt-1 min-h-[64px] py-2 font-normal`} placeholder="ex. échantillon légèrement hémolysé" value={comment} onChange={(e) => setComment(e.target.value)} data-testid="lab-sheet-comment" /></label>
          <p className="text-[12.5px] text-[#5B6E85]">L&apos;indicateur se calcule seul. Les références viennent du catalogue du laboratoire de la clinique.</p>
        </>}
        <ErrorText testId="lab-sheet-error">{err}</ErrorText>
        <div className="flex flex-wrap items-center gap-2 pt-1 border-t border-[#EEF2F6]">
          {!done && r.status !== "recue" && <NotDone r={r} onDone={reload} />}
          <span className="flex-1" />
          {editable && !fix && <><Btn kind="ghost" disabled={busy} onClick={() => save(true)} data-testid="lab-sheet-draft">Enregistrer le brouillon</Btn>
            {!r.can_validate && <Btn kind="ghost" disabled={busy} onClick={() => save(false)} data-testid="lab-sheet-submit">Envoyer à validation</Btn>}</>}
          {editable && r.can_validate && <ConfirmBtn disabled={busy} onConfirm={() => validate()} data-testid="lab-sheet-validate" title={fix ? "Envoyer la version corrigée ?" : "Valider et envoyer au médecin ?"} ok={fix ? "Créer la version « Corrigé »" : "Valider avec mon visa"}
            text={`${missing.length ? `Attention : ${missing.length} analyse${missing.length > 1 ? "s" : ""} sans résultat (${missing.join(", ")}). ` : ""}${fix ? "Une nouvelle version « Corrigé » est créée avec votre visa ; la précédente reste consultable et le médecin est prévenu." : "Votre nom et l'heure sont enregistrés, puis le médecin reçoit le résultat. Le résultat passe ensuite en lecture seule."}`}>{fix ? "Envoyer la correction" : "Valider et envoyer au médecin"}</ConfirmBtn>}
          {r.status === "prete" && r.can_validate && !fix && <Btn kind="ghost" onClick={() => setFix(true)} data-testid="lab-sheet-correct">Corriger (nouvelle version)</Btn>}
          {fix && <Btn kind="ghost" onClick={() => { setFix(false); setRows(initRows(r)); }} data-testid="lab-sheet-correct-cancel">Annuler la correction</Btn>}
          {last && !fix && <Btn kind="ghost" disabled={busy} onClick={() => run(() => api.get(`/clinic/lab/requests/${r.id}/print`).then(({ data }) => { if (!printLabResult(data)) toast.error("Autorisez les fenêtres pour imprimer."); }).catch((e) => setErr(errText(e))))} data-testid="lab-sheet-print">Imprimer (version {r.result_versions.length})</Btn>}
        </div>
        {last && <ul className="text-[13px] text-[#34506B] space-y-0.5" data-testid="lab-sheet-versions">{r.result_versions.map((v) => <li key={v.version}>Version {v.version}{v.corrected ? " · Corrigé" : ""} : validée par {v.visa_name}, {fmtDateTime(v.visa_at)}</li>)}</ul>}
      </div>
      <RequestCard r={{ ...r, service: "labo" }} examLabel testId={`lab-req-${r.id}`} onChange={reload} quickTexts={QUICK} />
      {crit && <Dialog open onOpenChange={(o) => !o && setCrit(null)}><DialogContent className="max-w-md" data-testid="lab-critical-dialog">
        <DialogHeader><DialogTitle className="font-heading text-[#0B3A5C]">Valeur critique</DialogTitle>
          <DialogDescription className="text-sm text-[#0B3A5C] border border-[#7FA6F0] bg-[#EEF3FC] rounded-xl px-3 py-2">{crit.message} Choisissez le motif pour valider.</DialogDescription></DialogHeader>
        {r.critical_reasons.map((m, i) => <Btn key={m} kind="ghost" disabled={busy} onClick={() => validate(m)} data-testid={`lab-critical-reason-${i}`}>{m}</Btn>)}
      </DialogContent></Dialog>}
    </div>
  );
};
