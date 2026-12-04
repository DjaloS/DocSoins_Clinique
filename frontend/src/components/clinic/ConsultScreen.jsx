import { useRef, useState } from "react";
import { toast } from "sonner";
import { Check } from "lucide-react";
import api from "@/lib/api";
import { errText, fmtTime } from "@/lib/clinic";
import { ClinicConsultReadOnly, ConsultGone } from "@/components/clinic/ClinicConsultReadOnly";
import { MoreActions } from "@/components/clinic/MoreActions";
import { Btn, Card, Confirm, Empty, ErrorText, useBusy, useLoad, Waiting } from "@/components/clinic/ClinicUi";
import { Prescribe } from "@/components/clinic/Prescribe";
import { SERVICE_LABEL, ServiceReturns } from "@/components/clinic/ServiceReturns";
import { ControlTab, ReportTab } from "@/components/clinic/VisitTabs";
import { PendingResults } from "@/components/clinic/PendingResults";
import { AllergyChip, ClinicMarks, hasReturn, isOpenReq, VitalsReminder } from "@/components/clinic/ClinicMarks";
import { btnGhost, card, StepFooter, StepTabs } from "@/components/consult/ConsultLayout";
import { FieldMic, StepMic } from "@/components/consult/StepMic";
import { CSTATES, stateLabel, visitKey } from "@/lib/clinicStates";
import { Tags } from "@/components/clinic/ClinicBridge";


export { isOpenReq };
const ALL = [["motif", "Motif et examen"], ["diag", "Diagnostic"], ["rx", "Prescriptions"], ["returns", "Retours des services"], ["control", "Contrôle"], ["report", "Compte rendu"]];
const AREA = "w-full min-h-[96px] rounded-xl border-[1.5px] border-[#C4D2E4] bg-white p-3 pr-11 text-sm text-[#0B3A5C] placeholder:text-[#9AA9BA] focus:outline-none focus:border-[#1F5FD1]";
const BAR = "fixed z-30 inset-x-0 bottom-[calc(56px+env(safe-area-inset-bottom))] md:bottom-0 bg-white border-t border-[#E3E9F0] px-3 py-2 md:px-6 md:py-3 shadow-[0_-4px_14px_rgba(11,58,92,.05)]";

// Motif, anamnèse et examen restent dans le même champ « motif_exam », une rubrique par ligne.
const LBL = { Motif: "motif", "Anamnèse": "anamnese", "Examen clinique": "examen" };
const splitMotif = (t, fallback) => {
  const o = { motif: "", anamnese: "", examen: "" };
  let k = null;
  (t || "").split("\n").forEach((line) => {
    const m = /^(Motif|Anamnèse|Examen clinique) : (.*)$/.exec(line);
    if (m) { k = LBL[m[1]]; o[k] = m[2]; } else if (k) o[k] += `\n${line}`; else if (line) o.examen = o.examen ? `${o.examen}\n${line}` : line;
  });
  if (!o.motif) o.motif = fallback || "";
  return o;
};
const joinMotif = (p) => [p.motif && `Motif : ${p.motif}`, p.anamnese && `Anamnèse : ${p.anamnese}`, p.examen && `Examen clinique : ${p.examen}`].filter(Boolean).join("\n");

const initials = (n) => (n || "P").split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join("");
const Header = ({ d, savedAt }) => (
  <div className="flex flex-wrap items-center gap-3" data-testid="consult-banner">
    <span className="w-[46px] h-[46px] shrink-0 rounded-full bg-[#E8EEF9] text-[#1F5FD1] text-[15px] font-semibold flex items-center justify-center" data-testid="consult-initials">{initials(d.patient.name)}</span>
    <div className="flex-[1_1_220px] min-w-0">
      <p className="text-lg font-semibold text-[#0B3A5C]" data-testid="consult-patient-name">{d.patient.name}</p>
      <p className="text-[13.5px] text-[#5B6E85] flex flex-wrap items-center gap-x-1.5 gap-y-1">{[d.patient.age != null && `${d.patient.age} ans`, d.patient.ds_code, `Suivi ${d.visit.tracking_number}`].filter(Boolean).join(" · ")}<AllergyChip d={d} testId="consult-allergy" /></p>
    </div>
    {savedAt && <span className="inline-flex items-center gap-1 rounded-full text-[12.5px] font-semibold px-2.5 py-1 bg-[#E8EEF9] text-[#1A52B8]" data-testid="consult-saved-at"><Check className="w-3.5 h-3.5" strokeWidth={3} />Enregistré à {fmtTime(savedAt.toISOString())}</span>}
  </div>
);

const Area = ({ label, opt, value, onChange, ph, testId, onFocus }) => (
  <label className="block"><span className="block text-[13px] font-semibold text-[#0B3A5C] mb-1.5">{label}{opt && <span className="font-normal text-[#5B6E85]"> (facultatif)</span>}</span>
    <span className="relative block"><textarea className={AREA} value={value} placeholder={ph} onFocus={onFocus} onChange={(e) => onChange(e.target.value)} data-testid={testId} />
      <FieldMic pos="top" testId={`${testId}-mic`} onText={(t) => onChange(`${value} ${t}`.trim())} /></span></label>
);
const Main = ({ title, sub, mic, children, testId }) => (
  <div className={`${card} px-5 py-[18px] space-y-4 min-w-0`} data-testid={testId}>
    <div className="flex flex-wrap items-start gap-3"><div className="flex-1 min-w-[200px]"><p className="text-base font-semibold text-[#0B3A5C]">{title}</p>{sub && <p className="text-[13.5px] text-[#5B6E85]">{sub}</p>}</div>{mic}</div>
    {children}
  </div>
);

const EndScreen = ({ d, reqs, nextId, onView, onExit, onNext }) => (
  <Card testId="consult-end" className="space-y-3">
    <h2 className="font-heading text-2xl font-bold text-[#0B3A5C]">Consultation terminée. {d.visit.kind === "sans_rdv" ? "Retour à l'accueil pour le départ" : "Le patient retourne à l'accueil pour la Caisse"}</h2>
    <p className="text-sm text-[#34506B]">{d.patient.name} · n° {d.visit.tracking_number}</p>
    {reqs.length > 0 && <ul className="text-sm text-[#34506B] space-y-1" data-testid="consult-end-recap">{reqs.map((r) => <li key={r.id}>{SERVICE_LABEL[r.service]} : {r.lines.length} ligne{r.lines.length > 1 ? "s" : ""} envoyée{r.lines.length > 1 ? "s" : ""} · {r.status_label}
      {(r.doses || []).some((x) => x.status === "non_fait") && <b className="text-[#B42318]"> · Soin non réalisé, signalé à la Caisse (non facturé)</b>}</li>)}</ul>}
    {!reqs.length && <p className="text-sm text-[#34506B]">Aucune demande envoyée aux services.</p>}
    <div className="flex flex-wrap gap-2"><Btn kind="ghost" onClick={onView} data-testid="consult-end-view">Voir la consultation</Btn>
      <Btn kind="ghost" onClick={onExit} data-testid="consult-end-home">Retour à l&apos;accueil</Btn>
      {nextId && <Btn onClick={onNext} data-testid="consult-end-next">Démarrer la consultation</Btn>}</div>
  </Card>
);

export const ConsultScreen = ({ visitId, initialStep, onExit, onNext, left = "md:left-64" }) => {
  const [form, setForm] = useState({ motif_exam: "", diagnosis: "", control: "", report: "" });
  const [parts, setParts] = useState({ motif: "", anamnese: "", examen: "" });
  const saved = useRef("");
  const focus = useRef("anamnese");
  const { data: d, err, load } = useLoad(() => api.get(`/clinic/visits/${visitId}/consult`).then(({ data }) => {
    const c = { ...form, ...data.consult };
    setForm(c); setParts(splitMotif(c.motif_exam, data.visit.motif)); saved.current = JSON.stringify(c);
    return data;
  }), [visitId]);
  const { data: reqs, load: loadReqs } = useLoad(() => api.get(`/clinic/visits/${visitId}/requests`).then((r) => r.data.items), [visitId], 15000);
  const rq = reqs || [];
  const back = rq.filter(hasReturn);
  const steps = ALL.filter(([k]) => k !== "returns" || back.length);
  const [step, setStep] = useState(null);
  const [savedAt, setSavedAt] = useState(null);
  const [e2, setE2] = useState("");
  const [ask, setAsk] = useState(false);
  const [ended, setEnded] = useState(null);
  const [busy, run] = useBusy();
  const [edit, setEdit] = useState(false);
  if (!d && /introuvable|not found/i.test(String(err || ""))) return <ConsultGone />;
  if (!d) return <Waiting data={d} err={err} load={load} />;
  if (["termine", "parti", "parti_avant_la_fin"].includes(d.visit.status) && !edit && !ended) return <ClinicConsultReadOnly d={d} parts={parts} form={form} onEdit={() => setEdit(true)} onExit={onExit} />;
  const wantReturns = d.visit.status === "retour_medecin" || initialStep === "results";
  const first = wantReturns && back.length ? "returns" : "motif";
  const cur = steps.some(([k]) => k === step) ? step : first;
  const open = rq.filter(isOpenReq).length;
  const body = () => ({ ...form, motif_exam: joinMotif(parts) });
  const persist = async () => { const b = body(); await api.put(`/clinic/visits/${visitId}/consult`, b); saved.current = JSON.stringify(b); setSavedAt(new Date()); };
  const save = () => run(() => persist().then(() => { toast.success("Consultation enregistrée"); setE2(""); }).catch((e) => setE2(errText(e))));
  const go = (k) => { if (JSON.stringify(body()) !== saved.current) persist().catch((e) => setE2(errText(e))); setStep(k); window.scrollTo({ top: 0, behavior: "smooth" }); };
  const finish = (action) => run(async () => {
    setE2(""); setAsk(false);
    try {
      await persist();
      const { data } = await api.post(`/clinic/visits/${visitId}/finish`, { action });
      if (action === "wait") { toast.success("Patient en attente des services. Vous pouvez prendre le patient suivant."); onExit(); return; }
      await loadReqs(); setEnded({ next: data.next_visit_id });
    } catch (e) { setE2(errText(e)); }
  });
  const startNext = () => run(() => api.post(`/clinic/visits/${ended.next}/start`).then(() => onNext(ended.next)).catch((e) => setE2(errText(e))));
  const setPart = (k) => (v) => setParts({ ...parts, [k]: v });
  const setF = (k) => (v) => setForm({ ...form, [k]: v });
  const idx = steps.findIndex(([k]) => k === cur);
  const done = Object.fromEntries(steps.map(([k], i) => [k, i < idx]));
  const endActs = <>
    <Btn kind="ghost" disabled={busy || !open} onClick={() => finish("wait")} data-testid="consult-wait">Attendre les services</Btn>
    <Btn kind="ghost" disabled={busy} onClick={() => (open ? setAsk(true) : finish("next"))} data-testid="consult-finish">Terminer</Btn></>;

  const actions = <>
    <Btn kind="ghost" disabled={busy} onClick={save} data-testid="consult-save">Enregistrer</Btn>
    {endActs}</>;
  const prev = steps[idx - 1];
  const marks = <ClinicMarks d={d} reqs={rq} onReload={load} onGo={go} mode={cur === "returns" ? "returns" : undefined} />;
  const dictInto = (k0, v) => { const k = k0 === "@focus" ? focus.current : k0; return k === "diagnosis" || k === "control" ? setF(k)(`${form[k]} ${v}`.trim()) : setPart(k)(`${parts[k]} ${v}`.trim()); };
  const mic = (k, ex) => <StepMic compact step={cur} example={ex} onText={(v) => dictInto(k, v)} />;
  return (
    <div className="space-y-4 pb-40 md:pb-28 text-[#0B3A5C]" data-testid="consult-screen">
      <button type="button" onClick={onExit} className="min-h-[36px] text-sm font-semibold text-[#1F5FD1]" data-testid="consult-back">← Retour à la salle d&apos;attente</button>
      <Header d={d} savedAt={savedAt} />
      {ended ? <EndScreen d={d} reqs={rq} nextId={ended.next} onView={() => setEnded(null)} onExit={onExit} onNext={startNext} /> : <>
      <StepTabs steps={steps} active={cur} done={done} onGo={go} badges={{ returns: back.length || 0 }} />
      {cur === "rx" ? <>
        <VitalsReminder d={d} />
        <Prescribe data={d} reqs={rq} left={left} onPrev={() => go("diag")} onSent={() => { load(); loadReqs(); }} onReturns={() => go("returns")} />
      </> : <div className="grid lg:grid-cols-[minmax(0,1fr)_360px] gap-4 items-start">
        <div className="min-w-0 space-y-4">
          {cur === "motif" && <Main testId="consult-step-motif" title="Motif et examen" sub="Saisissez une seule fois : c'est repris dans le compte rendu." mic={mic("@focus", "toux depuis trois jours, pas de fièvre")}>
            <Area label="Motif de consultation" value={parts.motif} onChange={setPart("motif")} onFocus={() => { focus.current = "motif"; }} ph="ex. Contrôle de la tension, fatigue" testId="consult-motif" />
            <Area label="Anamnèse" opt value={parts.anamnese} onChange={setPart("anamnese")} onFocus={() => { focus.current = "anamnese"; }} ph="ex. Histoire de la maladie, symptômes, traitements déjà pris" testId="consult-anamnese" />
            <Area label="Examen clinique" opt value={parts.examen} onChange={setPart("examen")} onFocus={() => { focus.current = "examen"; }} ph="ex. Abdomen souple, pas d'œdème" testId="consult-examen" />
          </Main>}
          {cur === "diag" && <Main testId="consult-step-diag" title="Diagnostic" mic={mic("diagnosis", "paludisme simple")}>
            <Area label="Diagnostic" value={form.diagnosis} onChange={setF("diagnosis")} ph="ex. Paludisme simple" testId="consult-diagnosis" /></Main>}
          {cur === "returns" && <ServiceReturns visitId={visitId} />}
          {cur === "control" && <><ControlTab visitId={visitId} />
            <Main testId="consult-step-control" title="Consignes pour le contrôle" mic={mic("control", "revenir à jeun")}>
              <Area label="Consignes" opt value={form.control} onChange={setF("control")} ph="ex. Revenir à jeun avec les résultats" testId="consult-control" /></Main></>}
          {cur === "report" && <ReportTab visitId={visitId} footer={(acts) => <div className={`${BAR} ${left}`} data-testid="consult-report-bar">
            <div className="flex flex-wrap items-center gap-2 lg:gap-1.5 [&_button]:whitespace-nowrap lg:[&_button]:px-3 lg:[&_button]:text-[13px] min-w-0">{prev && <button type="button" onClick={() => go(prev[0])} className={btnGhost} data-testid="consult-prev-btn">← {prev[1]}</button>}
              <span className="flex-1" /><MoreActions>{acts}<Btn kind="ghost" disabled={busy} onClick={save} data-testid="consult-save">Enregistrer</Btn></MoreActions>{endActs}</div></div>} />}
        </div>
        {marks}
      </div>}
      {cur !== "rx" && cur !== "report" && <>
        <div className="flex flex-wrap gap-2 lg:hidden" data-testid="consult-actions-mobile">{actions}</div>
        <StepFooter steps={steps} active={cur} onGo={go} busy={busy} left={left}><span className="hidden lg:inline-flex gap-2" data-testid="consult-actions">{actions}</span></StepFooter>
      </>}
      </>}
      <ErrorText testId="consult-error">{e2}</ErrorText>
      <Confirm open={ask} title="Terminer la consultation ?" ok="Terminer" onOk={() => finish("next")} onClose={() => setAsk(false)} testId="consult-finish-confirm"
        text={`${open} demande${open > 1 ? "s" : ""} en cours. Le patient retourne à l'accueil quand même ?`} />
    </div>
  );
};

const Row = ({ v, busy, start }) => (
  <div className="flex flex-wrap items-center gap-3 py-3 border-b border-[#EEF2F6] last:border-0" data-testid={`queue-row-${v.id}`}>
    <span className="font-heading font-bold text-[#0B3A5C] w-[110px]">{v.tracking_number}</span>
    <div className="flex-1 min-w-[180px]"><p className="font-semibold text-[#0B3A5C]">{v.patient_name}</p>
      <p className="text-[13px] text-[#34506B]">{v.motif || v.kind_label}{v.arrived_at && ` · arrivé à ${fmtTime(v.arrived_at)}`}{v.other_doctor && ` · suivi par ${v.doctor_name}`}</p>
      {v.requests?.length > 0 && <p className="text-[13px] text-[#34506B]" data-testid={`queue-requests-${v.id}`}>{v.requests.map((r) => `${r.service} : ${r.status_label}`).join(" · ")}</p>}</div>
    <span className="inline-flex flex-wrap gap-1"><span className={`rounded-full px-2.5 py-1 text-[12.5px] font-semibold ${CSTATES[visitKey(v)][1]}`} data-testid={`queue-state-${v.id}`}>{stateLabel(visitKey(v), v.sent_to_nurse_at)}</span><Tags v={v} /></span>
    {v.status !== "services_en_cours" && <Btn disabled={busy} onClick={() => start(v)} data-testid={`queue-start-${v.id}`}>{v.status === "en_consultation" ? "Reprendre" : v.status === "retour_medecin" ? (v.other_doctor ? "Reprendre ce patient" : "Lire les résultats") : "Démarrer la consultation"}</Btn>}
  </div>
);

const SECTIONS = [["Salle d'attente", (v) => ["arrive", "prepare", "en_consultation"].includes(v.status), "Aucun patient en salle d'attente. Les patients arrivés s'afficheront ici par numéro."],
  ["Retour des résultats", (v) => v.status === "retour_medecin", "Aucun patient revenu avec ses résultats."],
  ["Services en cours", (v) => v.status === "services_en_cours", "Aucun patient aux services."]];

export const DoctorQueue = ({ onOpen, hideEmpty, skip }) => {
  const { data: raw, err, load } = useLoad(() => api.get("/clinic/doctor/queue").then((r) => r.data.items), [], 30000);
  const data = raw && skip ? raw.filter((v) => !skip.has(v.id)) : raw;
  const [busy, run] = useBusy();
  const [e2, setE2] = useState("");
  if (!data) return <Waiting data={data} err={err} load={load} />;
  const start = (v) => run(() => (v.status === "en_consultation" ? Promise.resolve() : api.post(`/clinic/visits/${v.id}/start`)).then(() => onOpen(v.id, v.status === "retour_medecin")).catch((e) => setE2(errText(e))));
  if (!data.length) return <div className="space-y-4"><PendingResults />{!hideEmpty && <Empty testId="doctor-queue" title="Aucun patient pour le moment." hint="Les patients marqués arrivés par l'accueil apparaîtront ici." />}</div>;
  return (
    <div className="space-y-4" data-testid="doctor-queue">
      <PendingResults />
      <ErrorText testId="queue-error">{e2 || err}</ErrorText>
      {SECTIONS.map(([title, keep, empty]) => { const rows = data.filter(keep); return (
        <Card key={title} testId={`queue-section-${title.split(" ")[0].toLowerCase()}`}><h2 className="font-heading text-lg font-bold text-[#0B3A5C] mb-1">{title} ({rows.length})</h2>
          {!rows.length && <p className="text-sm text-[#34506B]">{empty}</p>}
          {rows.map((v) => <Row key={v.id} v={v} busy={busy} start={start} />)}
        </Card>); })}
    </div>
  );
};
