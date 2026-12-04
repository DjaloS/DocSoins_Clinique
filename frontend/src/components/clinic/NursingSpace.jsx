import { useState } from "react";
import { toast } from "sonner";
import api from "@/lib/api";
import { errText, fmtTime } from "@/lib/clinic";
import { Card, CHIP, Empty, ErrorText, useBusy, useLoad, Waiting } from "@/components/clinic/ClinicUi";
import { RequestCard } from "@/components/clinic/ServiceReturns";
import { VitalsCard } from "@/components/clinic/VitalsCard";

export const VITAL_LABEL = { ta: "Tension", temp: "Température", pouls: "Pouls", spo2: "Saturation", poids: "Poids", taille: "Taille", imc: "IMC", glyc: "Glycémie" };

const Doses = ({ r, reasons, onDone }) => {
  const [why, setWhy] = useState(null);
  const [busy, run] = useBusy();
  const mark = (line, time, status, reason) => run(() => api.post(`/clinic/nursing/requests/${r.id}/doses`, { line_id: line.id, time, status, reason })
    .then(() => { setWhy(null); toast.success(status === "fait" ? "Prise visée" : "Soin noté non fait, médecin prévenu"); onDone(); }).catch((e) => toast.error(errText(e))));
  return <div className="space-y-2">{r.lines.map((l) => <div key={l.id} className="border border-[#E3E9F0] rounded-xl p-2.5" data-testid={`care-sheet-${l.id}`}>
    <p className="font-semibold text-[#0B3A5C] text-sm">{l.name}</p>
    <p className="text-[13px] text-[#34506B]">{[l.product, l.dose, l.route, l.duration].filter(Boolean).join(" · ")}{l.instructions && ` · ${l.instructions}`}</p>
    <div className="flex flex-wrap gap-2 mt-1.5">{(l.times?.length ? l.times : ["unique"]).map((t) => { const d = r.doses.find((x) => x.line_id === l.id && x.time === t); return <div key={t} className="border border-[#E3E9F0] rounded-lg px-2 py-1.5 text-[13px]">
      <b className="text-[#0B3A5C]">{t === "unique" ? "Prise unique" : `${parseInt(t, 10)} h ${t.slice(3)}`}</b>{" "}
      {d ? <span className="text-[#34506B]">{d.status === "fait" ? "Fait" : `Non fait (${d.reason})`} · {d.by_name}, {fmtTime(d.at)}</span>
        : <span className="inline-flex gap-2 ml-1"><button type="button" disabled={busy} onClick={() => mark(l, t, "fait")} className={CHIP} data-testid={`dose-done-${l.id}-${t}`}>Fait</button>
          <button type="button" disabled={busy} onClick={() => setWhy({ l, t })} className={CHIP} data-testid={`dose-undone-${l.id}-${t}`}>Non fait</button></span>}
      {why?.l.id === l.id && why.t === t && <div className="flex flex-wrap gap-1.5 mt-1.5"><span className="w-full text-[12.5px] text-[#34506B]">Motif obligatoire :</span>{reasons.map((m, i) => <button key={m} type="button" disabled={busy} onClick={() => mark(l, t, "non_fait", m)} className={CHIP} data-testid={`dose-reason-${l.id}-${t}-${i}`}>{m}</button>)}</div>}
    </div>; })}</div></div>)}</div>;
};

export const NursingSpace = () => {
  const { data, err, load } = useLoad(() => Promise.all([api.get("/clinic/nursing/patients"), api.get("/clinic/nursing/requests"), api.get("/clinic/nursing/thresholds")])
    .then(([a, b, c]) => ({ pts: a.data.items, reqs: b.data, th: c.data.thresholds })), [], 20000);
  if (!data) return <Waiting data={data} err={err} load={load} />;
  const { pts, reqs, th } = data;
  return (
    <div className="space-y-5" data-testid="nursing-space">
      {err && <ErrorText>{err}</ErrorText>}
      <div data-testid="nursing-patients" className="space-y-3"><h2 className="font-heading text-lg font-bold text-[#0B3A5C]">Patients à préparer ({pts.length})</h2>
        {!pts.length && <Card><p className="text-sm text-[#34506B]">Aucun patient à préparer. Les patients envoyés par l&apos;accueil (« Envoyer à l&apos;infirmier ») apparaîtront ici, les plus anciens en premier.</p></Card>}
        {pts.map((v) => <VitalsCard key={v.id} v={v} th={th} onDone={load} />)}</div>
      <h2 className="font-heading text-lg font-bold text-[#0B3A5C]">Soins à faire</h2>
      {!reqs.items.length && <Empty title="Aucun soin demandé." hint="Les soins prescrits par les médecins apparaîtront ici avec leurs heures de prise." />}
      {reqs.items.map((r) => <div key={r.id} className="space-y-1">
        <p className="font-heading font-bold text-[#0B3A5C]" data-testid={`care-patient-${r.id}`}>{r.patient_name} · n° {r.tracking_number}</p>
        {r.vitals && <p className="text-[13px] text-[#34506B]">Constantes : {Object.entries(r.vitals.values).map(([k, x]) => `${VITAL_LABEL[k] || k} ${x}`).join(" · ")}</p>}
        <RequestCard r={{ ...r, service: "soins" }} testId={`care-req-${r.id}`} onChange={load} actions={<Doses r={r} reasons={reqs.undone_reasons} onDone={load} />} />
      </div>)}
    </div>
  );
};
