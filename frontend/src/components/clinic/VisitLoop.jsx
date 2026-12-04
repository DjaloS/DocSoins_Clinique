import { useState } from "react";
import { toast } from "sonner";
import api from "@/lib/api";
import { errText, fmtDateTime, fmtMinutes, fmtTime } from "@/lib/clinic";
import { Btn, Card, CHIP, Confirm, Empty, ErrorText, useBusy, useLoad, Waiting } from "@/components/clinic/ClinicUi";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";

// Départ : ce qui reste ouvert (service et statut seulement), « Parti avant la fin » avec confirmation.
export const DepartureDialog = ({ v, onClose, onDone }) => {
  const { data, err, load } = useLoad(() => api.get(`/clinic/visits/${v.id}/open-items`).then((r) => r.data), [v.id]);
  const [ask, setAsk] = useState(false);
  const [e2, setE2] = useState("");
  const [busy, run] = useBusy();
  const leave = () => run(() => api.post(`/clinic/visits/${v.id}/status`, { status: "parti" }).then(() => { toast.success("Départ enregistré"); onDone(); }).catch((e) => setE2(errText(e))));
  const early = () => run(() => api.post(`/clinic/visits/${v.id}/left-early`, { confirm: true }).then(() => { toast.success("Parti avant la fin : suivi créé, médecin et services prévenus"); onDone(); }).catch((e) => setE2(errText(e))));
  return <Dialog open onOpenChange={(o) => !o && onClose()}>
    <DialogContent className="max-w-md" data-testid="departure-dialog">
      <DialogHeader><DialogTitle className="text-[#0B3A5C]">Départ de {v.patient_name}</DialogTitle>
        <DialogDescription className="text-[#34506B]">N° {v.tracking_number} · {v.status_label}</DialogDescription></DialogHeader>
      {!data ? <Waiting data={data} err={err} load={load} rows={1} /> : <div className="space-y-3">
        {data.items.length ? <><p className="text-sm font-semibold text-[#0B3A5C]">Encore ouvert :</p>
          <ul className="space-y-1" data-testid="departure-open-items">{data.items.map((i, k) => <li key={k} className="text-sm text-[#34506B] rounded-lg bg-[#EEF3FC] px-3 py-2">{i.service_label} : <b className="text-[#0B3A5C]">{i.status_label}</b></li>)}</ul></>
          : <p className="text-sm text-[#34506B]" data-testid="departure-nothing-open">Rien ne reste ouvert pour cette visite.</p>}
        <div className="flex flex-wrap gap-2">
          {data.status === "termine" && <Btn disabled={busy} onClick={leave} data-testid="departure-leave">Confirmer le départ</Btn>}
          {!["termine", "parti", "parti_avant_la_fin"].includes(data.status) && <Btn disabled={busy} onClick={() => setAsk(true)} data-testid="departure-left-early">Parti avant la fin</Btn>}
          <Btn kind="ghost" onClick={onClose} data-testid="departure-close">Fermer</Btn>
        </div>
        <ErrorText>{e2}</ErrorText>
      </div>}
      <Confirm open={ask} onClose={() => setAsk(false)} onOk={() => { setAsk(false); early(); }} testId="departure-left-early-confirm" ok="Confirmer le départ anticipé" title="Le patient part avant la fin ?"
        text="La visite passe à « Parti avant la fin ». Ce qui reste ouvert est enregistré « À suivre après départ », le médecin et les services concernés sont prévenus." />
    </DialogContent>
  </Dialog>;
};

// Parcours d'une visite : chaque étape, son heure et son visa (aucun contenu médical).
export const JourneyDialog = ({ visitId, onClose }) => {
  const { data, err, load } = useLoad(() => api.get(`/clinic/visits/${visitId}/journey`).then((r) => r.data), [visitId]);
  return <Dialog open onOpenChange={(o) => !o && onClose()}>
    <DialogContent className="max-w-lg max-h-[85vh] overflow-y-auto" data-testid="journey-dialog">
      <DialogHeader><DialogTitle className="text-[#0B3A5C]">Parcours de la visite</DialogTitle>
        <DialogDescription className="text-[#34506B]">{data ? `${data.patient_name} · n° ${data.tracking_number} · ${data.status_label}` : "Chargement"}</DialogDescription></DialogHeader>
      {!data ? <Waiting data={data} err={err} load={load} rows={2} /> : <ol className="space-y-1.5">{data.events.map((e, i) => <li key={i} className="flex gap-3 text-sm border-b border-[#EEF2F6] pb-1.5">
        <span className="w-[64px] shrink-0 font-semibold text-[#0B3A5C]">{fmtTime(e.at)}</span><span className="flex-1 text-[#34506B]"><b className="text-[#0B3A5C]">{e.label}</b> · {e.by_name}{e.role && ` (${e.role})`}</span></li>)}
        {!data.events.length && <p className="text-sm text-[#34506B]">Aucune étape enregistrée.</p>}</ol>}
    </DialogContent>
  </Dialog>;
};

// Récapitulatif pour la facturation : prestations exécutées, sans aucun montant.
export const BillingView = () => {
  const [day, setDay] = useState("");
  const { data, err, load } = useLoad(() => api.get("/clinic/billing", { params: day ? { date: day } : {} }).then((r) => r.data), [day]);
  const [busy, run] = useBusy();
  const set = (v, status) => run(() => api.post(`/clinic/billing/${v.visit_id}`, { status }).then(({ data: r }) => { toast.success(`N° ${v.tracking_number} : ${r.status_label}`); load(); }).catch((e) => toast.error(errText(e))));
  return <div className="space-y-4" data-testid="billing-view">
    <div className="flex flex-wrap items-center gap-3"><label className="text-sm text-[#34506B] flex items-center gap-2">Jour :
      <input type="date" value={day || data?.date || ""} onChange={(e) => setDay(e.target.value)} className="min-h-[44px] rounded-xl border border-[#C4D2E4] px-3 text-sm text-[#0B3A5C]" data-testid="billing-date" /></label>
      <p className="text-[13px] text-[#34506B]">Aucun montant : la facture se fait dans le logiciel de la clinique.</p></div>
    {!data ? <Waiting data={data} err={err} load={load} /> : <>
      {err && <ErrorText>{err}</ErrorText>}
      {!data.items.length && <Empty title="Aucune visite ce jour-là." hint="Les visites arrivées apparaîtront ici avec ce qui a été réellement fait." />}
      {data.items.map((v) => <Card key={v.visit_id} testId={`billing-${v.visit_id}`} className="space-y-2">
        <div className="flex flex-wrap items-center gap-2"><p className="flex-1 min-w-[180px] font-semibold text-[#0B3A5C]">{v.tracking_number} · {v.patient_name} <span className="font-normal text-[13px] text-[#34506B]">({v.visit_status})</span></p>
          <span className={`rounded-full px-2.5 py-1 text-[12.5px] font-semibold ${v.status === "a_verifier" ? "bg-[#0B3A5C] text-white" : "bg-[#E8EEF9] text-[#1A52B8]"}`} data-testid={`billing-status-${v.visit_id}`}>{v.status_label}</span></div>
        <p className="text-sm text-[#34506B]" data-testid={`billing-summary-${v.visit_id}`}>{v.summary.length ? v.summary.join(" · ") : "Aucune prestation enregistrée"}</p>
        {v.to_check.length > 0 && <p className="text-[13px] font-semibold text-[#1F5FD1]">À vérifier : {v.to_check.join(", ")}</p>}
        {v.by_name && <p className="text-[12.5px] text-[#34506B]">{v.by_name}, {fmtDateTime(v.at)}</p>}
        <div className="flex flex-wrap gap-2">{Object.entries(data.labels).map(([k, l]) => <button key={k} type="button" aria-pressed={v.status === k} disabled={busy} onClick={() => set(v, k)} className={`${CHIP} ${v.status === k ? "!bg-[#0B3A5C] !border-[#0B3A5C] !text-white" : ""}`} data-testid={`billing-set-${k}-${v.visit_id}`}>{l}</button>)}</div>
      </Card>)}
    </>}
  </div>;
};

const TILES = [["visits", "Visites"], ["requests", "Demandes envoyées"], ["results_ready", "Résultats prêts"], ["delivered", "Ordonnances délivrées"], ["late", "Demandes en retard"]];

// Tableau de bord du directeur et de l'administratrice : activité, durées, coordination, dernières actions.
export const Dashboard = () => {
  const { data: d, err, load } = useLoad(() => api.get("/clinic/dashboard").then((r) => r.data), [], 30000);
  const [journey, setJourney] = useState(null);
  if (!d) return <Waiting data={d} err={err} load={load} />;
  return <div className="space-y-5" data-testid="clinic-dashboard">
    {err && <ErrorText>{err}</ErrorText>}
    <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">{TILES.map(([k, l]) => <Card key={k} testId={`dash-${k}`}><p className="text-[13px] text-[#34506B]">{l}</p><p className="font-heading text-3xl font-bold text-[#0B3A5C] mt-1">{d.tiles[k]}</p></Card>)}</div>
    <Card testId="dash-coordination"><h2 className="font-heading text-lg font-bold text-[#0B3A5C] mb-2">Où en est chaque patient</h2>
      {!d.patients.length && <p className="text-sm text-[#34506B]">Aucun patient en cours. Les patients arrivés apparaîtront ici avec leur étape.</p>}
      {d.patients.map((x) => <div key={x.visit_id} className="flex flex-wrap items-center gap-3 py-2.5 border-b border-[#EEF2F6] last:border-0">
        <span className="font-heading font-bold text-[#0B3A5C] w-[100px]">{x.tracking_number}</span>
        <div className="flex-1 min-w-[160px]"><p className="text-sm font-semibold text-[#0B3A5C]">{x.patient_name}</p><p className="text-[13px] text-[#34506B]">{x.status_label} depuis {fmtMinutes(x.minutes)}{x.doctor_name && ` · ${x.doctor_name}`}</p>
          {x.blocks.length > 0 && <p className="text-[13px] font-semibold text-[#1F5FD1]">Blocage : {x.blocks.join(", ")}</p>}</div>
        <Btn kind="ghost" onClick={() => setJourney(x.visit_id)} data-testid={`dash-journey-${x.visit_id}`}>Parcours</Btn></div>)}</Card>
    {d.after_departure?.length > 0 && <Card testId="dash-after-departure"><h2 className="font-heading text-lg font-bold text-[#0B3A5C] mb-2">Résultats attendus après départ ({d.after_departure.length})</h2>
      {d.after_departure.map((x) => <div key={x.visit_id} className="flex flex-wrap items-center gap-3 py-2.5 border-b border-[#EEF2F6] last:border-0" data-testid={`dash-after-${x.visit_id}`}>
        <span className="font-heading font-bold text-[#0B3A5C] w-[100px]">{x.tracking_number}</span>
        <p className="flex-1 min-w-[160px] text-sm text-[#34506B]"><b className="text-[#0B3A5C]">{x.patient_name}</b> · parti depuis {fmtMinutes(x.minutes)}</p>
        {x.late && <span className="rounded-full px-2.5 py-1 text-[12.5px] font-semibold bg-[#0B3A5C] text-white" data-testid={`dash-after-late-${x.visit_id}`}>En retard</span>}
        <Btn kind="ghost" onClick={() => setJourney(x.visit_id)} data-testid={`dash-after-journey-${x.visit_id}`}>Parcours</Btn></div>)}</Card>}
    <div className="grid lg:grid-cols-2 gap-4">
      <Card testId="dash-durations"><h2 className="font-heading text-lg font-bold text-[#0B3A5C] mb-2">Durée moyenne par étape</h2>
        {!d.durations.length && <p className="text-sm text-[#34506B]">Pas encore assez d&apos;étapes aujourd&apos;hui.</p>}
        {d.durations.map((x) => <p key={x.step} className="flex justify-between text-sm py-1 border-b border-[#EEF2F6] last:border-0"><span className="text-[#34506B]">{x.step}</span><b className="text-[#0B3A5C]">{fmtMinutes(x.minutes)}</b></p>)}</Card>
      <Card testId="dash-last-actions"><h2 className="font-heading text-lg font-bold text-[#0B3A5C] mb-2">Dernières actions</h2>
        {d.last_actions.map((a, i) => <p key={i} className="text-sm py-1 border-b border-[#EEF2F6] last:border-0 text-[#34506B]"><b className="text-[#0B3A5C]">{fmtTime(a.at)}</b> · {a.action} · {a.user_name}</p>)}</Card>
    </div>
    {journey && <JourneyDialog visitId={journey} onClose={() => setJourney(null)} />}
  </div>;
};
