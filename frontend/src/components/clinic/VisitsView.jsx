import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import api from "@/lib/api";
import { errText } from "@/lib/clinic";
import { printHtml, esc } from "@/lib/clinicPrint";
import { Btn, Card, ErrorText, Waiting } from "@/components/clinic/ClinicUi";
import { NewVisitDialog } from "@/components/clinic/NewVisitDialog";
import { DepartureDialog, JourneyDialog } from "@/components/clinic/VisitLoop";
import { ArriveDialog, coverageText } from "@/components/clinic/CoverageFields";
import { SendChoice, Tags } from "@/components/clinic/ClinicBridge";
import { CSTATES, stateLabel, visitKey } from "@/lib/clinicStates";

const FILTERS = ["a_venir", "arrive", "prepare", "en_consultation", "services_en_cours", "retour_medecin", "termine", "parti", "parti_avant_la_fin"];
const ACTIVE = ["arrive", "prepare", "en_consultation", "services_en_cours", "retour_medecin"];

export const printTicket = (t) => {
  if (!printHtml(`Ticket ${t.tracking_number}`, `<div style="text-align:center;padding:12px"><h1>${esc(t.clinic_name)}</h1><p>Numéro de suivi</p><div style="font-size:40px;font-weight:700;letter-spacing:1px;margin:10px 0">${esc(t.tracking_number)}</div><p>${esc(t.date)} · ${esc(t.time)}</p><p style="margin-top:16px;font-size:12px">Gardez ce ticket jusqu'à votre départ.</p></div>`)) toast.error("Autorisez les fenêtres pour imprimer le ticket.");
};

const Row = ({ v, busy, act, rw, load, nursing }) => (
  <div className="flex flex-wrap items-center gap-3 py-3 border-b border-[#EEF2F6] last:border-0" data-testid={`visit-row-${v.id}`}>
    <span className="w-[64px] text-sm text-[#34506B]">{v.time ? v.time.replace(/^0/, "").replace(":", " h ") : ""}</span>
    <div className="flex-1 min-w-[200px]">
      <p className="font-semibold text-[#0B3A5C]">{v.patient_name} <span className="text-[13px] font-normal text-[#5F7085]">· {v.ds_code}</span></p>
      <p className="text-[13px] text-[#5F7085]">{v.kind_label}{v.doctor_name && ` · ${v.doctor_name}`}</p>
      {v.coverage && <p className="text-[13px] text-[#34506B]" data-testid={`visit-coverage-${v.id}`}>{coverageText(v.coverage)}</p>}
    </div>
    {v.tracking_number && <span className="font-heading font-bold text-[#0B3A5C] tracking-wide" data-testid={`visit-number-${v.id}`}>{v.tracking_number}</span>}
    <span className={`inline-flex rounded-full px-2.5 py-1 text-[12.5px] font-semibold ${CSTATES[visitKey(v, nursing)][1]}`} data-testid={`visit-status-${v.id}`}>{stateLabel(visitKey(v, nursing), v.sent_to_nurse_at)}</span>
    <Tags v={v} />
    {rw && <div className="flex flex-wrap gap-2">
      {v.status === "a_venir" && <Btn disabled={busy} onClick={() => act(v, "arrive")} data-testid={`visit-arrive-${v.id}`}>Marquer arrivé</Btn>}
      {nursing && v.status === "arrive" && !v.sent_to_nurse_at && v.kind !== "labo_externe" && <SendChoice v={v} onDone={load} />}
      {v.tracking_number && <Btn kind="ghost" onClick={() => act(v, "ticket")} data-testid={`visit-ticket-${v.id}`}>Ticket</Btn>}
      {v.tracking_number && <Btn kind="ghost" onClick={() => act(v, "journey")} data-testid={`visit-journey-${v.id}`}>Parcours</Btn>}
      {(v.status === "termine" || ACTIVE.includes(v.status)) && <Btn kind="ghost" disabled={busy} onClick={() => act(v, "depart")} data-testid={`visit-leave-${v.id}`}>Départ</Btn>}
    </div>}
  </div>
);

export const VisitsView = () => {
  const [d, setD] = useState(null);
  const [filter, setFilter] = useState("");
  const [dialog, setDialog] = useState(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [follow, setFollow] = useState([]);
  const [pop, setPop] = useState(null);
  const lock = useRef(false);
  const load = () => Promise.all([api.get("/clinic/visits"), api.get("/clinic/followups")]).then(([a, b]) => { setD(a.data); setFollow(b.data.items); setErr(""); }).catch((e) => setErr(errText(e)));
  useEffect(() => { load(); const t = setInterval(load, 30000); return () => clearInterval(t); }, []);
  const act = async (v, what) => {
    if (what === "ticket") { api.get(`/clinic/visits/${v.id}/ticket`).then(({ data }) => printTicket(data)).catch((e) => toast.error(errText(e))); return; }
    if (what === "depart" || what === "journey" || what === "arrive") { setPop({ v, what }); return; }
    if (lock.current) return;
    lock.current = true; setBusy(true); setErr("");
    try {
      const { data } = what === "arrive" ? await api.post(`/clinic/visits/${v.id}/arrive`) : await api.post(`/clinic/visits/${v.id}/status`, { status: what });
      toast.success(what === "arrive" ? `Arrivé : n° ${data.tracking_number}` : "Statut mis à jour");
      await load();
    } catch (e) { setErr(errText(e)); } finally { lock.current = false; setBusy(false); }
  };
  if (!d) return <Waiting data={d} err={err} load={load} />;
  const items = d.items.filter((v) => !filter || v.status === filter);
  const chip = (k, label, n) => (
    <button key={k || "all"} type="button" onClick={() => setFilter(k)} className={`shrink-0 min-h-[38px] px-3.5 rounded-full text-[13px] font-semibold border-[1.5px] transition-colors ${filter === k ? "bg-[#0B3A5C] border-[#0B3A5C] text-white" : "bg-white border-[#C4D2E4] text-[#34506B]"}`} data-testid={`visit-filter-${k || "all"}`}>
      {label} <span className={filter === k ? "text-[#7FA6F0]" : "text-[#5F7085]"}>({n})</span></button>);
  return (
    <div className="space-y-4" data-testid="clinic-visits">
      {d.can_write && <div className="flex flex-wrap gap-2 justify-end">
        <Btn kind="ghost" onClick={() => setDialog("labo_externe")} data-testid="visit-new-lab">Labo seul (ordonnance externe)</Btn>
        <Btn onClick={() => setDialog("sans_rdv")} data-testid="visit-new-walkin">+ Patient sans rendez-vous</Btn>
      </div>}
      <div className="flex gap-2 overflow-x-auto pb-1" data-testid="visit-filters">{chip("", "Toutes", d.total)}{FILTERS.map((k) => chip(k, d.labels[k], d.counts[k]))}</div>
      <ErrorText testId="visit-error">{err}</ErrorText>
      {follow.length > 0 && <Card testId="visit-followups" className="space-y-1.5"><p className="font-semibold text-[#0B3A5C]">À suivre après départ ({follow.length})</p>
        {follow.map((f) => <div key={f.id} className="flex flex-wrap items-center gap-2 text-sm text-[#34506B]"><span className="flex-1 min-w-[200px]" data-testid={`followup-${f.id}`}><b className="text-[#0B3A5C]">{f.tracking_number}</b> · {f.patient_name} · {f.kind === "resultat_attendu" ? <>{f.result_ready ? "résultat arrivé : rappeler le patient" : "résultat attendu pour ce patient"}{f.phone && ` · ${f.phone}`}</> : f.items.map((i) => `${i.service_label} : ${i.status_label}`).join(", ") || "rien d'ouvert"}</span>
          <Btn kind="ghost" onClick={() => api.post(`/clinic/followups/${f.id}/done`).then(() => { toast.success("Suivi terminé"); load(); }).catch((e) => toast.error(errText(e)))} data-testid={`followup-done-${f.id}`}>Suivi fait</Btn></div>)}</Card>}
      <Card testId="visit-list">
        {items.map((v) => <Row key={v.id} v={v} busy={busy} act={act} rw={d.can_write} load={load} nursing={!!d.nursing} />)}
        {!items.length && <p className="text-sm text-[#5F7085]" data-testid="visit-empty">Aucune visite pour ce filtre aujourd&apos;hui.</p>}
      </Card>
      {dialog && <NewVisitDialog kind={dialog} doctors={d.doctors} onClose={() => setDialog(null)} onDone={() => { setDialog(null); load(); }} />}
      {pop?.what === "depart" && <DepartureDialog v={pop.v} onClose={() => setPop(null)} onDone={() => { setPop(null); load(); }} />}
      {pop?.what === "arrive" && <ArriveDialog v={pop.v} onClose={() => setPop(null)} onDone={() => { setPop(null); load(); }} />}
      {pop?.what === "journey" && <JourneyDialog visitId={pop.v.id} onClose={() => setPop(null)} />}
    </div>
  );
};
