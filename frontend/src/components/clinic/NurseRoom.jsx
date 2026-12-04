import { useState } from "react";
import { toast } from "sonner";
import api from "@/lib/api";
import { errText, dayHm } from "@/lib/clinic";
import { titleName } from "@/lib/format";
import { Card, useBusy, useLoad } from "@/components/clinic/ClinicUi";
import { VitalsCard } from "@/components/clinic/VitalsCard";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { BTN_BLUE, BTN_LINE, BTN_RED, DaySelect, days, H1, hh, ini, KIND_TAG, sx, Tag } from "@/components/clinic/NurseKit";
import { isUseful, ShowMore, Useful, usefulTabs, usePagedList } from "@/components/common/ShowWhenUseful";

const Stat = ({ n, label, orange, testId }) => <div className={`rounded-2xl border p-4 text-center ${!n ? "border-[#E3E9F0] bg-[#F4F6F8]" : orange ? "border-[#F2A516] bg-[#FFF9EC]" : "border-[#E3E9F0] bg-white"}`} data-testid={testId}>
  <p className={`font-heading text-3xl font-bold ${n ? "text-[#0B3A5C]" : "text-[#8A99AB]"}`}>{n}</p><p className={`text-sm ${n ? "text-[#34506B]" : "text-[#8A99AB]"}`}>{label}</p></div>;

const STATE = { a_realiser: ["orange", "À réaliser"], planifie: ["grey", "Planifié"] };

const Row = ({ x, reasons, onVitals, onProtocol, onDone }) => {
  const [why, setWhy] = useState(false);
  const [busy, run] = useBusy();
  const meta = [sx(x.sex), x.age !== null && x.age !== undefined && `${x.age} ans`, x.doctor_name, x.kind === "prep" && x.arrived && `arrivée ${x.arrived}`, x.tracking_number && `n° ${x.tracking_number}`].filter(Boolean).join(" · ");
  const detail = x.kind === "prep" ? x.motif && `Motif : ${x.motif}` : [x.name, x.protocol.product, x.time === "unique" ? "dès que possible" : `prévu ${hh(x.time)}`].filter(Boolean).join(" · ");
  const mark = (status, reason) => run(() => api.post(`/clinic/nursing/requests/${x.request_id}/doses`, { line_id: x.line_id, time: x.time, status, reason })
    .then(() => { toast.success(status === "fait" ? "Soin réalisé, médecin prévenu" : "Soin non réalisé, médecin prévenu"); setWhy(false); onDone(); }).catch((e) => toast.error(errText(e))));
  const [tc, tl] = x.kind === "prep" ? ["blue", "À préparer"] : STATE[x.state];
  return (
    <div className="flex flex-wrap items-center gap-3 py-4 border-b border-[#EEF2F6] last:border-0" data-testid={`room-row-${x.key}`}>
      <span className="w-11 h-11 rounded-full bg-[#EEF3FC] text-[#1A52B8] text-sm font-bold flex items-center justify-center shrink-0">{ini(x.patient_name)}</span>
      <div className="flex-1 min-w-[220px] space-y-0.5">
        <p className="flex flex-wrap items-center gap-2"><b className="text-[#0B3A5C]">{titleName(x.patient_name)}</b><Tag c={tc} testId={`room-tag-${x.key}`}>{tl}</Tag>
          {x.allergies.length > 0 && <Tag c="red" testId={`room-allergy-${x.key}`}>Allergie : {x.allergies.join(", ")}</Tag>}</p>
        {meta && <p className="text-[13px] text-[#5F7085]">{meta}</p>}
        {detail && <p className="text-sm text-[#34506B]">{detail}</p>}
      </div>
      <div className="flex flex-wrap justify-end gap-2 w-full sm:w-auto">
        {x.kind === "prep" ? <button type="button" onClick={() => onVitals(x)} className={BTN_BLUE} data-testid={`room-vitals-${x.key}`}>Prendre les constantes</button> : <>
          <button type="button" onClick={() => onProtocol(x)} className={BTN_LINE} data-testid={`room-protocol-${x.key}`}>Voir le protocole</button>
          <button type="button" disabled={busy} onClick={() => mark("fait")} className={BTN_BLUE} data-testid={`room-done-${x.key}`}>Réaliser</button>
          <button type="button" disabled={busy} onClick={() => setWhy(!why)} className={BTN_RED} data-testid={`room-undone-${x.key}`}>Non réalisé</button></>}
      </div>
      {why && <div className="w-full flex flex-wrap justify-end gap-1.5" data-testid={`room-reasons-${x.key}`}><span className="w-full text-right text-[12.5px] text-[#34506B]">Motif obligatoire :</span>
        {reasons.map((m, i) => <button key={m} type="button" disabled={busy} onClick={() => mark("non_fait", m)} className="min-h-[40px] px-3 rounded-lg border border-[#DCE4EE] text-[13px] hover:bg-[#F4F6F8]" data-testid={`room-reason-${x.key}-${i}`}>{m}</button>)}</div>}
    </div>
  );
};

const Protocol = ({ x, onClose }) => {
  const p = x.protocol;
  const rows = [["Soin", x.name], ["Produit", p.product], ["Dose", p.dose], ["Voie", p.route], ["Durée", p.duration], ["Horaires", p.times.map(hh).join(", ") || "Prise unique"], ["Consignes", p.instructions], ["Note du médecin", p.note]].filter(([, v]) => v);
  return <Dialog open onOpenChange={(o) => !o && onClose()}><DialogContent className="max-w-lg" data-testid="room-protocol-dialog">
    <DialogHeader><DialogTitle className="text-[#0B3A5C]">Protocole · {titleName(x.patient_name)}</DialogTitle></DialogHeader>
    <dl className="divide-y divide-[#EEF2F6]">{rows.map(([k, v]) => <div key={k} className="flex gap-3 py-2 text-sm"><dt className="w-36 shrink-0 text-[#5F7085]">{k}</dt><dd className="font-semibold text-[#0B3A5C]">{v}</dd></div>)}</dl>
  </DialogContent></Dialog>;
};

const History = ({ day }) => {
  const { data } = useLoad(() => api.get(`/clinic/nursing/history?day=${day}`).then((r) => r.data.items), [day]);
  const label = days().find(([k]) => k === day)?.[1];
  if (data && !data.length) return <p className="text-sm text-[#5F7085]" data-testid="room-history-empty">Historique · {label} : aucune action ce jour-là.</p>;
  return <Useful when={data}><Card testId="room-history"><h2 className="font-heading text-lg font-bold text-[#0B3A5C] mb-2">Historique · {label}</h2>
    {(data || []).map((h, i) => <div key={i} className="flex flex-wrap items-center gap-2 py-2 border-b border-[#EEF2F6] last:border-0 text-sm" data-testid={`room-history-${i}`}>
      <b className="w-16 text-[#0B3A5C]">{h.hm}</b><Tag c={KIND_TAG[h.kind]}>{h.label}</Tag>
      <span className="text-[#34506B]">{titleName(h.patient_name)}{h.tracking_number && ` · ${h.tracking_number}`} · par {titleName(h.user_name)}</span></div>)}
  </Card></Useful>;
};

const Activity = ({ total }) => {
  const a = usePagedList((offset, limit) => api.get("/clinic/nursing/activity", { params: { offset, limit } }).then((r) => r.data), total);
  return <Useful when={a.items}><Card testId="room-activity"><h2 className="font-heading text-lg font-bold text-[#0B3A5C] mb-2">Activité récente</h2>
    {(a.items || []).map((x, i) => <p key={i} className="flex justify-between gap-3 py-1 text-sm text-[#34506B]" data-testid={`room-activity-${i}`}><span>{x.text}</span><b className="text-[#0B3A5C] shrink-0">{x.hm}</b></p>)}
    <ShowMore shown={(a.items || []).length} total={a.total} onMore={a.more} busy={a.busy} testId="room-activity-more" /></Card></Useful>;
};

const Side = ({ data, canMsg, onMessages }) => {
  const tr = canMsg ? data.transmissions : [];
  if (!isUseful(data.activity_total) && !isUseful(tr)) return null;
  return <div className={`grid gap-4 ${isUseful(data.activity_total) && isUseful(tr) ? "lg:grid-cols-2" : ""}`}>
  <Useful when={data.activity_total}><Activity total={data.activity_total} /></Useful>
  <Useful when={tr}><Card testId="room-transmissions"><h2 className="font-heading text-lg font-bold text-[#0B3A5C] mb-2">Transmissions à lire</h2>
    {tr.map((m) => <p key={m.id} className="flex justify-between gap-3 py-1 text-sm text-[#34506B]"><span>{m.title}{m.patient_name && ` — ${titleName(m.patient_name)}`}</span><b className="text-[#0B3A5C] shrink-0" data-testid={`room-tr-when-${m.id}`}>{m.created_at ? dayHm(m.created_at) : m.hm}</b></p>)}
    <button type="button" onClick={onMessages} className={`${BTN_BLUE} mt-3`} data-testid="room-open-messages">Ouvrir les messages</button></Card></Useful>
</div>;
};

export const NurseRoom = ({ q, data, load, tab, setTab, canMsg, onMessages, onEditing }) => {
  const [vit, setVitRaw] = useState(null);
  const setVit = (x) => { setVitRaw(x); onEditing(Boolean(x)); };
  const [prot, setProt] = useState(null);
  const [day, setDay] = useState(days()[0][0]);
  const [hist, setHist] = useState(false);
  const { data: th } = useLoad(() => api.get("/clinic/nursing/thresholds").then((r) => r.data.thresholds), []);
  const s = q.toLowerCase();
  const list = data.items.filter((x) => !s || (x.patient_name || "").toLowerCase().includes(s) || (x.tracking_number || "").includes(s));
  const prep = list.filter((x) => x.kind === "prep"), care = list.filter((x) => x.kind === "care");
  const tabsShown = usefulTabs([{ k: "all", l: "Tout", always: true }, { k: "prep", l: `Préparation (${prep.length})`, count: prep.length }, { k: "care", l: `Soins prescrits (${care.length})`, count: care.length }]);
  const cur = tabsShown.some((t) => t.k === tab) ? tab : "all";
  const shown = cur === "prep" ? prep : cur === "care" ? care : list;
  const c = data.counts, today = day === days()[0][0];
  const stats = [[c.to_prepare, "À préparer", false, "prep"], [c.care_todo, "Soins à réaliser", true, "care"], [c.undone, "Non réalisés à suivre", false, "undone"], [c.done_today, "Réalisés aujourd'hui", false, "done"]];
  const tr = canMsg ? data.transmissions : [];
  const nothing = today && !stats.some(([n]) => n) && !data.items.length && !isUseful(data.activity_total) && !isUseful(tr);
  const openVitals = (x) => { api.post(`/clinic/nursing/visits/${x.visit_id}/start`).catch(() => {}); setVit(x); };
  return (
    <div className="space-y-5" data-testid="care-room">
      <div className="flex flex-wrap items-start justify-between gap-3"><H1 sub="Préparer les patients et réaliser les soins prescrits">Salle de soins</H1>
        <div className="flex gap-2"><DaySelect value={day} onChange={setDay} testId="room-day" />
          <button type="button" onClick={() => setHist(!hist)} className={BTN_LINE} data-testid="room-history-btn">Historique</button></div></div>
      {today && <div className="grid grid-cols-2 lg:grid-cols-4 gap-3" data-testid="room-counts">{stats.map(([n, l, o, k]) => <Stat key={k} n={n} label={l} orange={o} testId={`room-count-${k}`} />)}</div>}
      {(hist || !today) && <History day={day} />}
      {nothing && <p className="text-[#34506B]" data-testid="room-nothing">Rien à traiter pour le moment</p>}
      {today && data.items.length > 0 && !shown.length && <p className="text-sm text-[#5F7085]" data-testid="room-no-match">Aucun résultat pour « {q} ».</p>}
      {today && <Useful when={shown}><Card testId="room-list"><h2 className="font-heading text-lg font-bold text-[#0B3A5C]">À traiter</h2>
        <Useful when={tabsShown}><div className="flex flex-wrap gap-x-6 border-b border-[#EEF2F6] mb-1">{tabsShown.map((t) =>
          <button key={t.k} type="button" onClick={() => setTab(t.k)} data-testid={`room-tab-${t.k}`} className={`min-h-[44px] font-semibold ${cur === t.k ? "text-[#1F5FD1] border-b-[3px] border-[#1F5FD1]" : "text-[#5F7085]"}`}>{t.l}</button>)}</div></Useful>
        {shown.map((x) => <Row key={x.key} x={x} reasons={data.undone_reasons} onVitals={openVitals} onProtocol={setProt} onDone={load} />)}
      </Card></Useful>}
      {today && <Side data={data} canMsg={canMsg} onMessages={onMessages} />}
      {prot && <Protocol x={prot} onClose={() => setProt(null)} />}
      {vit && <Dialog open onOpenChange={(o) => !o && setVit(null)}><DialogContent className="max-w-3xl max-h-[90vh] overflow-y-auto">
        <DialogHeader><DialogTitle className="text-[#0B3A5C]">Prendre les constantes</DialogTitle></DialogHeader>
        <VitalsCard v={{ id: vit.visit_id, patient_name: titleName(vit.patient_name), tracking_number: vit.tracking_number, sent_at: vit.sent_at, motif: vit.motif }} th={th}
          onDone={() => { setVit(null); load(); }} /></DialogContent></Dialog>}
    </div>
  );
};
