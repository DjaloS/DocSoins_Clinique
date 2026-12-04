import { useState } from "react";
import { toast } from "sonner";
import api from "@/lib/api";
import { errText, fmtDateTime, fmtDay } from "@/lib/clinic";
import { downloadReportPDF } from "@/lib/reportPdf";
import { FieldMic } from "@/components/consult/StepMic";
import { Btn, Card, ConfirmBtn, Empty, ErrorText, Field, INPUT, useBusy, useLoad, Waiting } from "@/components/clinic/ClinicUi";
import { PhotoList } from "@/components/clinic/LabPhoto";

const FLAG = { haut: "Haut", bas: "Bas" };

const Version = ({ v, last }) => (
  <div className="overflow-x-auto" data-testid={`results-version-${v.version}`}>
    <p className="text-[13px] text-[#34506B] mb-1.5">Version {v.version}{v.corrected ? " (corrigée)" : ""}{last ? "" : " · ancienne version"} · visa {v.visa_name}, {fmtDateTime(v.visa_at)}{v.critical_reason && ` · valeur critique confirmée : ${v.critical_reason}`}</p>
    {v.rows.length > 0 && <table className="w-full text-sm min-w-[480px]"><thead><tr className="text-left text-[12.5px] text-[#34506B]"><th className="py-1.5">Analyse</th><th>Valeur</th><th>Unité</th><th>Plage</th><th>Repère</th></tr></thead>
      <tbody>{v.rows.map((x, i) => <tr key={i} className={`border-t border-[#EEF2F6] ${x.critical ? "bg-[#EEF3FC] font-semibold" : ""}`} data-testid={`results-row-${v.version}-${i}`}>
        <td className="py-1.5 text-[#0B3A5C]">{x.analyte}</td><td className="text-[#0B3A5C]">{x.value}</td><td>{x.unit}</td><td>{[x.ref_low, x.ref_high].filter(Boolean).join(" à ")}</td>
        <td>{x.critical ? <b className="text-[#1F5FD1]">Valeur critique</b> : FLAG[x.flag] || ""}</td></tr>)}</tbody></table>}
  </div>
);

// Onglet « Résultats » : tableau des valeurs, version corrigée en tête, anciennes versions consultables.
export const ResultsTab = ({ visitId }) => {
  const { data, err, load } = useLoad(() => api.get(`/clinic/visits/${visitId}/results`).then((r) => r.data.items), [visitId], 30000);
  const [old, setOld] = useState({});
  if (!data) return <Waiting data={data} err={err} load={load} />;
  if (!data.length) return <Empty title="Aucune analyse pour cette visite." hint="Les résultats validés par le laboratoire s'afficheront ici." />;
  return <div className="space-y-4" data-testid="results-tab">{data.map((r) => {
    const last = r.versions[r.versions.length - 1];
    return <Card key={r.id} className="space-y-2" testId={`results-${r.id}`}>
      <p className="font-heading font-bold text-[#0B3A5C]">{r.lines.join(", ")} <span className="ml-2 rounded-full px-2.5 py-0.5 text-[12.5px] bg-[#E8EEF9] text-[#1A52B8]">{r.status_label}</span></p>
      {last ? <Version v={last} last /> : <p className="text-sm text-[#34506B]">Résultats pas encore validés par le laboratoire.</p>}
      <PhotoList rid={r.id} photos={r.photos} />
      {r.versions.length > 1 && <button type="button" onClick={() => setOld({ ...old, [r.id]: !old[r.id] })} className="min-h-[44px] text-[13px] font-semibold text-[#1F5FD1]" data-testid={`results-old-${r.id}`}>{old[r.id] ? "Masquer les anciennes versions" : "Voir les anciennes versions"}</button>}
      {old[r.id] && r.versions.slice(0, -1).reverse().map((v) => <Version key={v.version} v={v} />)}
    </Card>; })}</div>;
};

// Onglet « Contrôle » : rendez-vous de suivi créé dans l'agenda, secrétariat prévenu.
export const ControlTab = ({ visitId }) => {
  const { data, err, load } = useLoad(() => api.get(`/clinic/visits/${visitId}/control`).then((r) => r.data), [visitId]);
  const [f, setF] = useState({ mode: "days", days: "7", date: "", time: "09:00", doctor_user_id: "", motif: "Contrôle" });
  const [e2, setE2] = useState("");
  const [busy, run] = useBusy();
  if (!data) return <Waiting data={data} err={err} load={load} rows={1} />;
  const save = () => run(() => api.post(`/clinic/visits/${visitId}/control`, { ...(f.mode === "days" ? { days: Number(f.days) } : { date: f.date }), time: f.time, motif: f.motif, doctor_user_id: f.doctor_user_id || null })
    .then(({ data: r }) => { toast.success(`Rendez-vous de contrôle le ${fmtDay(r.appointment.date)} enregistré, secrétariat prévenu`); setE2(""); load(); }).catch((e) => setE2(errText(e))));
  const a = data.appointment;
  return <Card testId="control-tab" className="space-y-3">
    {a && <p className="rounded-xl bg-[#EEF3FC] px-3 py-2 text-sm text-[#0B3A5C]" data-testid="control-current">Rendez-vous prévu le <b>{fmtDay(a.date)}</b> à {a.start_time.replace(":", " h ")} avec {a.doctor_name} · {a.reason}</p>}
    <div className="flex gap-2" role="radiogroup" aria-label="Délai">{[["days", "Dans un délai"], ["date", "À une date"]].map(([k, l]) => <Btn key={k} kind={f.mode === k ? "primary" : "ghost"} aria-checked={f.mode === k} role="radio" onClick={() => setF({ ...f, mode: k })} data-testid={`control-mode-${k}`}>{l}</Btn>)}</div>
    <div className="grid sm:grid-cols-2 gap-3">
      {f.mode === "days" ? <Field label="Délai en jours"><input type="number" min="1" className={INPUT} value={f.days} onChange={(e) => setF({ ...f, days: e.target.value })} data-testid="control-days" /></Field>
        : <Field label="Date"><input type="date" className={INPUT} value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} data-testid="control-date" /></Field>}
      <Field label="Heure"><input type="time" className={INPUT} value={f.time} onChange={(e) => setF({ ...f, time: e.target.value })} data-testid="control-time" /></Field>
      <Field label="Médecin"><select className={INPUT} value={f.doctor_user_id} onChange={(e) => setF({ ...f, doctor_user_id: e.target.value })} data-testid="control-doctor">
        <option value="">Moi</option>{data.doctors.map((m) => <option key={m.user_id} value={m.user_id}>{m.name}</option>)}</select></Field>
      <Field label="Motif court"><input className={INPUT} maxLength={120} value={f.motif} onChange={(e) => setF({ ...f, motif: e.target.value })} data-testid="control-motif" /></Field>
    </div>
    <Btn disabled={busy || (f.mode === "date" ? !f.date : !Number(f.days)) || f.motif.trim().length < 2} onClick={save} data-testid="control-save">{busy ? "Envoi…" : a ? "Modifier le rendez-vous" : "Créer le rendez-vous de contrôle"}</Btn>
    <ErrorText>{e2}</ErrorText>
  </Card>;
};

const AREA = "w-full min-h-[110px] rounded-xl border border-[#C4D2E4] p-3 pr-11 text-sm text-[#0B3A5C] focus:outline-none focus:border-[#1F5FD1]";

// Onglet « Compte rendu » : brouillon IA ou manuel, dictée, versions, signature, impression et remise après signature seulement.
export const ReportTab = ({ visitId, footer }) => {
  const { data, err, load } = useLoad(() => api.get(`/clinic/visits/${visitId}/report`).then((r) => r.data), [visitId]);
  const [secs, setSecs] = useState(null);
  const [openI, setOpenI] = useState(0);
  const [e2, setE2] = useState("");
  const [busy, run] = useBusy();
  if (!data) return <Waiting data={data} err={err} load={load} />;
  const rep = data.report;
  const cur = secs || rep?.sections || [];
  const call = (fn, ok) => run(async () => { setE2(""); try { const r = await fn(); if (ok) toast.success(ok); setSecs(null); await load(); return r; } catch (e) { setE2(errText(e)); return null; } });
  const draft = (use_ai) => call(() => api.post(`/clinic/visits/${visitId}/report`, { use_ai }), use_ai ? "Brouillon préparé : relisez chaque section" : "Brouillon prérempli");
  const save = () => call(() => api.put(`/clinic/reports/${rep.id}`, { sections: cur }), "Version enregistrée");
  const sign = () => call(async () => { if (secs) await api.put(`/clinic/reports/${rep.id}`, { sections: cur }); return api.post(`/clinic/reports/${rep.id}/sign`); }, "Compte rendu signé");
  const print = () => run(() => api.get(`/clinic/reports/${rep.id}/print`).then(({ data: d }) => downloadReportPDF(d)).catch((e) => setE2(errText(e))));
  const share = () => call(() => api.post(`/clinic/reports/${rep.id}/share`), "Compte rendu remis dans l'espace du patient");
  const again = () => call(() => api.post(`/clinic/reports/${rep.id}/new-version`), "Nouvelle version ouverte");
  if (!rep) return <><Card testId="report-empty" className="space-y-3">
    <p className="text-sm text-[#34506B]">Aucun compte rendu. L&apos;assistant prépare un brouillon à partir du motif, de l&apos;examen, du diagnostic, des prescriptions et des résultats. Il n&apos;invente rien et signale ce qui manque.</p>
    <div className="flex flex-wrap gap-2"><Btn disabled={busy} onClick={() => draft(true)} data-testid="report-ai">{busy ? "Préparation…" : "Préparer le brouillon avec l'assistant"}</Btn>
      <Btn kind="ghost" disabled={busy} onClick={() => draft(false)} data-testid="report-manual">Rédiger moi-même</Btn></div>
    <ErrorText>{e2}</ErrorText></Card>{footer && footer(null)}</>;
  const editable = rep.status === "DRAFT";
  const actions = <>
      {editable && <><Btn kind="ghost" disabled={busy || !secs} onClick={save} data-testid="report-save">Enregistrer la version</Btn>
        <Btn kind="ghost" disabled={busy} onClick={() => draft(true)} data-testid="report-redo">Refaire le brouillon</Btn>
        <ConfirmBtn disabled={busy} onConfirm={sign} data-testid="report-sign" title="Signer ce compte rendu ?" ok="Signer"
          text="Votre signature est apposée. Un compte rendu signé ne se modifie plus : seule une nouvelle version sera possible.">Signer</ConfirmBtn></>}
      {rep.signed && <><Btn kind="ghost" disabled={busy} onClick={print} data-testid="report-print">Imprimer (dernière version signée)</Btn>
        <ConfirmBtn kind="ghost" disabled={busy} onConfirm={share} data-testid="report-share" title="Remettre dans l'espace du patient ?" ok="Remettre"
          text="La dernière version signée devient visible dans l'espace DocSoins du patient. Aucun SMS, WhatsApp ni e-mail n'est envoyé.">Remettre dans l&apos;espace patient</ConfirmBtn></>}
      {!editable && <Btn kind="ghost" disabled={busy} onClick={again} data-testid="report-new-version">Nouvelle version</Btn>}</>;
  const TODO = "[À compléter]";
  const shown = (c) => c.replaceAll(TODO, "").trim();
  return <><Card testId="report-tab" className="space-y-3">
    <div className="flex flex-wrap items-center gap-2"><span className={`rounded-full px-2.5 py-1 text-[12.5px] font-semibold ${editable ? "bg-[#0B3A5C] text-white" : "bg-[#E8EEF9] text-[#1A52B8]"}`} data-testid="report-status">{rep.status_label}</span>
      <span className="text-[13px] text-[#34506B]">Version {rep.version}{rep.signed_versions.length > 0 && ` · signée : ${rep.signed_versions.map((v) => `v${v.version} (${fmtDateTime(v.validated_at)})`).join(", ")}`}</span></div>
    {editable && <p className="text-[13px] text-[#34506B]">Brouillon : rien n&apos;est imprimé ni remis au patient avant votre signature. Les rubriques vides sont à compléter.</p>}
    <div className="rounded-xl border border-[#E3E9F0] divide-y divide-[#EEF2F6]" data-testid="report-sections">{cur.map((s, i) => { const on = openI === i; const val = shown(s.content); return <div key={s.title}>
      <button type="button" onClick={() => setOpenI(on ? -1 : i)} aria-expanded={on} className="w-full flex items-center gap-3 px-4 min-h-[48px] text-left" data-testid={`report-toggle-${i}`}>
        <span className="font-semibold text-sm text-[#0B3A5C] shrink-0">{s.title}</span>
        {!on && <span className={`flex-1 min-w-0 truncate text-[13px] ${val ? "text-[#5B6E85]" : "text-[#9AA9BA]"}`}>{val || TODO}</span>}
        <span className="ml-auto text-[#1F5FD1] text-sm">{on ? "−" : "+"}</span></button>
      {on && <div className="relative px-4 pb-4">
        <textarea readOnly={!editable} placeholder={TODO} className={`${AREA} ${!editable ? "bg-[#F4F6F8]" : ""} placeholder:text-[#9AA9BA]`} value={val}
          onChange={(e) => setSecs(cur.map((x, j) => (j === i ? { ...x, content: e.target.value } : x)))} data-testid={`report-section-${i}`} />
        {editable && <div className="absolute right-4 top-0"><FieldMic pos="top" testId={`report-mic-${i}`} onText={(t) => setSecs(cur.map((x, j) => (j === i ? { ...x, content: `${shown(x.content)} ${t}`.trim() } : x)))} /></div>}</div>}
    </div>; })}</div>
    {!footer && <div className="flex flex-wrap gap-2">{actions}</div>}
    <ErrorText>{e2}</ErrorText>
  </Card>{footer && footer(actions)}</>;
};
