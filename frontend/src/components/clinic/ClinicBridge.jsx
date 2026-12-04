import { useEffect, useState } from "react";
import { toast } from "sonner";
import api from "@/lib/api";
import { errText, useClinicMe } from "@/lib/clinic";
import { titleName } from "@/lib/format";
import { CoverageFields, EMPTY_COVERAGE, coverageText } from "@/components/clinic/CoverageFields";
import { DepartureDialog } from "@/components/clinic/VisitLoop";
import { printTicket } from "@/components/clinic/VisitsView";
import { CSTATES, stateLabel, visitKey } from "@/lib/clinicStates";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";

const btn = "inline-flex items-center justify-center gap-1.5 min-h-[36px] px-2.5 rounded-lg border-[1.5px] border-[#0E9F6E] text-[#0E6B47] bg-white text-[12.5px] font-semibold whitespace-nowrap hover:bg-[#EAF7F0] transition-colors";
const btnFull = "inline-flex items-center justify-center gap-1.5 min-h-[38px] px-3 rounded-lg bg-[#0E6B47] text-white text-[12.5px] font-semibold hover:bg-[#0B5A3B] transition-colors";
const btnLine = "inline-flex items-center justify-center gap-1.5 min-h-[38px] px-3 rounded-lg border-[1.5px] border-[#0E6B47] text-[#0E6B47] bg-white text-[12.5px] font-semibold hover:bg-[#EAF7F0] transition-colors";

export const Tags = ({ v }) => <>
  {v?.direct_to_doctor && <span className="inline-flex rounded-full px-2 py-0.5 text-[11.5px] font-semibold bg-[#EEF2F6] text-[#4E6178]" data-testid={`tag-direct-${v.id}`}>Sans infirmier</span>}
  {v?.kind === "sans_rdv" && <span className="inline-flex rounded-full px-2 py-0.5 text-[11.5px] font-semibold bg-[#EEF2F6] text-[#4E6178]" data-testid={`tag-walkin-${v.id}`}>Sans rendez-vous</span>}
</>;

export const ToDoctorButton = ({ v, onDone, full }) => {
  const [busy, setBusy] = useState(false);
  const go = () => { setBusy(true); api.post(`/clinic/visits/${v.id}/to-doctor`).then(({ data }) => { toast.success(`Envoyé directement au médecin : n° ${data.tracking_number}`); onDone?.(); }).catch((e) => toast.error(errText(e))).finally(() => setBusy(false)); };
  return <button type="button" disabled={busy} onClick={go} className={`${btnLine} ${full ? "w-full" : ""}`} data-testid={`sec-send-doctor-${v.id}`}>Envoyer au médecin</button>;
};

// Patient « À l'accueil » : infirmier (choix principal) ou directement le médecin.
export const SendChoice = ({ v, onDone, full }) => (
  <div className={`flex flex-col sm:flex-row gap-2 ${full ? "w-full" : ""}`} data-testid={`sec-send-choice-${v.id}`}>
    <SendNurseButton visitId={v.id} visit={v} onDone={onDone} primary full={full} />
    <ToDoctorButton v={v} onDone={onDone} full={full} />
  </div>
);
const ghost = "min-h-[36px] px-3 rounded-lg border border-[#DCE4EE] bg-white text-[12.5px] font-semibold text-[#0B3A5C]";

// Secrétariat du cabinet relié à une clinique : visites du jour et suivis (sans contenu médical).
export const useClinicBridge = () => {
  const [me] = useClinicMe();
  const on = !!me?.menus?.some((m) => m.key === "visites") && !!me?.roles?.includes("secretaire");
  const [d, setD] = useState({ visits: [], follow: [], doctors: [] });
  const reload = () => Promise.all([api.get("/clinic/visits"), api.get("/clinic/followups")]).then(([a, b]) => setD({ visits: a.data.items, follow: b.data.items, doctors: a.data.doctors || [] })).catch(() => {});
  useEffect(() => { if (on) reload(); }, [on]); // eslint-disable-line react-hooks/exhaustive-deps
  const byAppt = Object.fromEntries(d.visits.filter((v) => v.appointment_id).map((v) => [v.appointment_id, v]));
  const byPat = Object.fromEntries(d.visits.filter((v) => v.active !== false).map((v) => [v.patient_id, v]));
  return { on, nursing: me?.modules?.nursing !== false, ...d, byAppt, byPat, reload };
};

// En clinique : la visite liée au rendez-vous (ou « regroupée » avec celle du même patient).
export const visitOf = (bridge, a) => {
  if (!bridge.on) return null;
  if (a.clinicVisit) return { v: a.clinicVisit, key: visitKey(a.clinicVisit, bridge.nursing) };
  const own = bridge.byAppt[a.id];
  if (own) return { v: own, key: visitKey(own, bridge.nursing) };
  const other = bridge.byPat[a.patient_id];
  return other ? { v: other, key: "regroupe" } : null;
};

export const ClinicChip = ({ c, testId }) => (
  <span className={`inline-flex rounded-full px-2.5 py-1 text-[12px] font-semibold ${CSTATES[c.key][1]}`} data-testid={testId}>{c.key === "regroupe" ? `Regroupé (${(c.v.time || "").replace(/^0/, "").replace(":", " h ")})` : stateLabel(c.key, c.v.sent_to_nurse_at)}</span>
);

export const ArriveButton = ({ v, onDone, full }) => {
  const [busy, setBusy] = useState(false);
  const go = () => { setBusy(true); api.post(`/clinic/visits/${v.id}/arrive`).then(({ data }) => { toast.success(`${titleName(v.patient_name)} est à l'accueil : n° ${data.tracking_number}`); onDone?.(); }).catch((e) => toast.error(errText(e))).finally(() => setBusy(false)); };
  return <button type="button" disabled={busy} onClick={go} className={`${btn} ${full ? "w-full" : ""}`} data-testid={`clinic-arrive-${v.id}`}>Marquer arrivé</button>;
};

export const SendNurseButton = ({ appointmentId, patientId, doctorId, visit, visitId, onDone, full = true, primary }) => {
  const [open, setOpen] = useState(false);
  const [c, setC] = useState(EMPTY_COVERAGE);
  const [key] = useState(() => `nurse-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`);
  const [busy, setBusy] = useState(false);
  if (visit?.sent_to_nurse_at) return <p className="rounded-lg bg-[#EAF7F0] px-3 py-2 text-[13px] font-semibold text-[#0E5A3C]" data-testid={`sec-nurse-sent-${visitId || appointmentId || patientId}`}>Envoyé à l&apos;infirmier · n° {visit.tracking_number}</p>;
  const send = async () => {
    setBusy(true);
    try {
      const { data } = await api.post("/clinic/visits/send-to-nurse", visitId ? { visit_id: visitId, coverage: c, idempotency_key: key } : { appointment_id: appointmentId || null, patient_id: appointmentId ? null : patientId, doctor_id: doctorId || null, coverage: c, idempotency_key: key });
      toast.success(`Envoyé à l'infirmier : n° ${data.tracking_number}`); setOpen(false); onDone?.();
    } catch (e) { toast.error(errText(e)); } finally { setBusy(false); }
  };
  return <>
    <button type="button" onClick={() => setOpen(true)} className={`${primary ? btnFull : btn} ${full ? "w-full" : ""}`} data-testid={`sec-send-nurse-${visitId || appointmentId || patientId}`}>Envoyer à l&apos;infirmier</button>
    {open && <Dialog open onOpenChange={(o) => !o && setOpen(false)}><DialogContent className="max-w-lg" data-testid="send-nurse-dialog">
      <DialogHeader><DialogTitle className="text-[#0B3A5C]">Envoyer à l&apos;infirmier</DialogTitle>
        <DialogDescription>Le patient reçoit son numéro de suivi et entre dans la file « Patients à préparer ». L&apos;infirmerie est prévenue.</DialogDescription></DialogHeader>
      <CoverageFields c={c} setC={setC} />
      <button type="button" disabled={busy} onClick={send} className="w-full min-h-[44px] rounded-xl bg-[#0E6B47] text-white text-sm font-semibold" data-testid="send-nurse-submit">{busy ? "Envoi…" : "Envoyer à l'infirmier"}</button>
    </DialogContent></Dialog>}
  </>;
};

// « Aujourd'hui » : parcours clinique du jour (numéro, étape, ticket, départ) et suivis après départ.
export const ClinicTodayCard = ({ bridge }) => {
  const [dep, setDep] = useState(null);
  const vs = bridge.visits.filter((v) => v.tracking_number);
  if (!vs.length && !bridge.follow.length) return null;
  const ticket = (v) => api.get(`/clinic/visits/${v.id}/ticket`).then(({ data }) => printTicket(data)).catch((e) => toast.error(errText(e)));
  const done = (f) => api.post(`/clinic/followups/${f.id}/done`).then(() => { toast.success("Suivi terminé"); bridge.reload(); }).catch((e) => toast.error(errText(e)));
  return (
    <section className="bg-white rounded-2xl border border-[#E3E9F0] px-3.5 md:px-5 py-4 space-y-2" data-testid="sec-clinic-today">
      <h2 className="text-[17px] font-semibold">Parcours clinique du jour</h2>
      {vs.map((v) => <div key={v.id} className="flex flex-wrap items-center gap-2 py-2 border-b border-[#EEF2F6] last:border-0 text-[13.5px]" data-testid={`sec-clinic-visit-${v.id}`}>
        <b className="w-[90px]">{v.tracking_number}</b><span className="flex-1 min-w-[160px]">{v.yesterday && <span className="mr-1.5 rounded-full bg-[#FFF4DC] text-[#6E5110] px-2 py-0.5 text-[11.5px] font-semibold" data-testid={`sec-clinic-yesterday-${v.id}`}>Hier</span>}{titleName(v.patient_name)} · {stateLabel(visitKey(v, bridge.nursing), v.sent_to_nurse_at)} <Tags v={v} />{v.coverage && <span className="block text-[12px] text-[#5B6E85]">{coverageText(v.coverage)}</span>}</span>
        {!v.appointment_id && visitKey(v, bridge.nursing) === "accueil" && <SendChoice v={v} onDone={bridge.reload} />}
        <button type="button" onClick={() => ticket(v)} className={ghost} data-testid={`sec-clinic-ticket-${v.id}`}>Ticket</button>
        {!["parti", "parti_avant_la_fin"].includes(v.status) && <button type="button" onClick={() => setDep(v)} className={ghost} data-testid={`sec-clinic-depart-${v.id}`}>{v.status === "termine" ? "Départ" : "Parti avant la fin"}</button>}
      </div>)}
      {bridge.follow.length > 0 && <><p className="font-semibold pt-2">À suivre après départ ({bridge.follow.length})</p>
        {bridge.follow.map((f) => <div key={f.id} className="flex flex-wrap items-center gap-2 py-1.5 text-[13.5px]" data-testid={`sec-followup-${f.id}`}>
          <span className="flex-1 min-w-[200px]"><b>{f.tracking_number}</b> · {titleName(f.patient_name)} · {f.kind === "resultat_attendu" ? (f.result_ready ? "résultat arrivé : à remettre, rappeler le patient" : "résultat attendu pour ce patient") : "parti avant la fin"}{f.phone && ` · ${f.phone}`}</span>
          <button type="button" onClick={() => done(f)} className={ghost} data-testid={`sec-followup-done-${f.id}`}>Suivi fait</button></div>)}</>}
      {dep && <DepartureDialog v={dep} onClose={() => setDep(null)} onDone={() => { setDep(null); bridge.reload(); }} />}
    </section>
  );
};
