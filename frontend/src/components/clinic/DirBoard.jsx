import { useState } from "react";
import api from "@/lib/api";
import { clinicDate, seatsTxt } from "@/lib/clinic";
import { formatGNF } from "@/lib/format";
import { Card, useLoad, Waiting } from "@/components/clinic/ClinicUi";
import { H1, ini, sx } from "@/components/clinic/NurseKit";
import { ShowMore, Useful, usePagedList } from "@/components/common/ShowWhenUseful";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";

export const dur = (m) => (m === null || m === undefined ? "" : m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, "0")}`);
const STAGE_C = { Secrétariat: "bg-[#EEF2F6] text-[#34506B]", Infirmier: "bg-[#E6F6EC] text-[#166534]", Médecin: "bg-[#E8EEF9] text-[#1A52B8]",
  Laboratoire: "bg-[#FDE8E8] text-[#B42318]", Pharmacie: "bg-[#FFF4DC] text-[#6E5110]", "Retour des services": "bg-[#E8EEF9] text-[#1A52B8]",
  Caisse: "bg-[#E6F6EC] text-[#166534]", Départ: "bg-[#E6F6EC] text-[#166534]", Terminé: "bg-[#EEF2F6] text-[#4E6178]", Sorti: "bg-[#EEF2F6] text-[#4E6178]" };
export const StageTag = ({ s, testId }) => <span className={`rounded-full px-2.5 py-0.5 text-[12.5px] font-semibold whitespace-nowrap ${STAGE_C[s] || STAGE_C.Terminé}`} data-testid={testId}>{s}</span>;
export const Late = ({ testId }) => <span className="rounded-full px-2.5 py-0.5 text-[12.5px] font-semibold bg-[#FDE8E8] text-[#B42318]" data-testid={testId}>Retard</span>;
export const idLine = (x) => (x.age !== null && x.age !== undefined ? `${x.age} ans` : "");

export const Counter = ({ n, label, problem, testId }) => <div className="bg-white border border-[#E3E9F0] rounded-2xl py-4 px-2 text-center" data-testid={testId}>
  <p className={`text-3xl font-bold ${!n ? "text-[#9AA9BA]" : problem ? "text-[#B42318]" : "text-[#D97706]"}`}>{n}</p><p className="text-[13.5px] text-[#34506B] mt-1">{label}</p></div>;

// Ligne patient : NOM + DS-ID, sexe/âge, étape, depuis, retard. Clic : fiche de suivi administrative.
export const PatientRow = ({ x, onOpen, right }) => <button type="button" onClick={() => onOpen(x.visit_id)} data-testid={`dir-row-${x.visit_id}`}
  className="w-full text-left flex flex-wrap items-center gap-x-3 gap-y-1.5 py-3 border-b border-[#EEF2F6] last:border-0 hover:bg-[#F8FAFC]">
  <span className="w-10 h-10 shrink-0 rounded-full bg-[#EEF3FC] text-[#1A52B8] text-sm font-bold flex items-center justify-center">{ini(x.patient_name)}</span>
  <span className="flex-[1_1_180px] min-w-0">{x.yesterday && <span className="mr-1.5 rounded-full bg-[#FFF4DC] text-[#6E5110] px-2 py-0.5 text-[11.5px] font-semibold" data-testid={`dir-yesterday-${x.visit_id}`}>Hier</span>}<b className="text-[#0B3A5C] break-words">{x.patient_name}</b> <span className="text-[13px] text-[#5F7085]">{idLine(x) && `· ${idLine(x)}`}</span>
    {x.ds_code && <span className="block text-[12px] text-[#5F7085]">{x.ds_code}</span>}</span>
  <span className="flex flex-wrap items-center gap-2 ml-auto">{right || <><StageTag s={x.stage} testId={`dir-stage-${x.visit_id}`} /><span className="text-[13px] text-[#5F7085] whitespace-nowrap" data-testid={`dir-since-${x.visit_id}`}>depuis {x.since_hm?.replace(/^0(\d)/, "$1")} · {dur(x.minutes)}</span>
    {x.late && <Late testId={`dir-late-${x.visit_id}`} />}</>}</span>
</button>;

export const Suivi = ({ vid, onClose }) => {
  const { data, err, load } = useLoad(() => api.get(`/clinic/direction/visits/${vid}/suivi`).then((r) => r.data), [vid]);
  return <Dialog open onOpenChange={(o) => !o && onClose()}><DialogContent className="max-w-lg max-h-[85vh] overflow-y-auto" data-testid="dir-suivi">
    <DialogHeader><DialogTitle className="font-heading text-[#0B3A5C]">{data ? data.patient_name : "Fiche de suivi"}</DialogTitle>
      <DialogDescription className="text-sm text-[#34506B]">{data ? [idLine(data), data.ds_code].filter(Boolean).join(" · ") : ""} · fiche de suivi administrative, sans dossier médical</DialogDescription></DialogHeader>
    {!data ? <Waiting data={data} err={err} load={load} /> : <div className="space-y-3">
      <p className="text-sm text-[#34506B]">Étape actuelle : <StageTag s={data.stage} testId="dir-suivi-stage" /></p>
      <ol className="space-y-2" data-testid="dir-suivi-steps">{data.events.map((e, i) => <li key={i} className="flex flex-wrap gap-x-3 gap-y-0.5 rounded-xl border border-[#E3E9F0] px-3 py-2 text-sm">
        <b className="text-[#0B3A5C] w-[64px] shrink-0">{e.hm}</b><span className="flex-1 min-w-[140px] text-[#34506B]">{e.label}</span>
        {e.minutes !== null && e.minutes !== undefined && <span className={`whitespace-nowrap ${e.minutes > 60 ? "text-[#B42318] font-semibold" : "text-[#5F7085]"}`}>{dur(e.minutes)}</span>}</li>)}</ol>
    </div>}
  </DialogContent></Dialog>;
};

const TEAM_LABEL = "Équipes";
const SideCards = ({ d }) => <div className="space-y-4">
  <Card testId="dir-teams"><h2 className="font-heading text-lg font-bold text-[#0B3A5C] mb-2">{TEAM_LABEL}</h2>
    {d.teams.map((t) => <div key={t.key} className="flex justify-between py-2 border-b border-[#EEF2F6] last:border-0 text-sm" data-testid={`dir-team-${t.key}`}>
      <span className="text-[#34506B]">{t.label}</span><b className={t.used >= t.limit ? "text-[#4E6178]" : "text-[#0B3A5C]"} data-testid={`dir-team-count-${t.key}`}>{seatsTxt(t.used, t.limit)}</b></div>)}</Card>
  <Useful when={d.admins}><Card testId="dir-admin"><h2 className="font-heading text-lg font-bold text-[#0B3A5C] mb-1">Administratrice</h2>
    {d.admins.map((a) => <p key={a.name} className="text-sm text-[#34506B]">{a.name} · {a.rights.length ? `accès délégués : ${a.rights.join(", ")}` : "aucun accès délégué"}</p>)}</Card></Useful>
</div>;

export const DirBoard = ({ me, isDirector }) => {
  const [vid, setVid] = useState(null);
  const [d, setD] = useState(null);
  const pg = usePagedList((offset, limit) => api.get("/clinic/direction/dashboard", { params: { offset, limit } }).then((r) => { setD(r.data); return r.data; }), "board");
  const today = clinicDate();
  return <div className="space-y-5" data-testid="dir-board">
    <H1 sub={`${today.charAt(0).toUpperCase()}${today.slice(1)} · ${me.user_name}${isDirector ? ", directeur" : ""}`}>Tableau de bord</H1>
    <div className="grid grid-cols-2 lg:grid-cols-4 gap-3" data-testid="dir-counters">
      <Counter n={d?.counts.today ?? 0} label="Patients aujourd'hui" testId="dir-count-today" />
      <Counter n={d?.counts.inside ?? 0} label="Dans la clinique" testId="dir-count-inside" />
      <Counter n={d?.counts.undone ?? 0} label="Soins ou analyses non réalisés" problem testId="dir-count-undone" />
      <Counter n={d?.counts.done ?? 0} label="Terminés aujourd'hui" testId="dir-count-done" /></div>
    {d?.money && <div className="grid grid-cols-2 gap-3" data-testid="dir-money">
      <Card testId="dir-money-paid"><p className="text-[13px] text-[#5F7085]">Encaissé aujourd&apos;hui</p><p className="text-2xl font-bold text-[#0B3A5C]">{formatGNF(d.money.paid_gnf)}</p></Card>
      <Card testId="dir-money-due"><p className="text-[13px] text-[#5F7085]">Reste à encaisser</p><p className={`text-2xl font-bold ${d.money.due_gnf ? "text-[#B45309]" : "text-[#0B3A5C]"}`}>{formatGNF(d.money.due_gnf)}</p></Card></div>}
    {d && <div className="grid lg:grid-cols-[minmax(0,1fr)_320px] gap-4 items-start">
      <Card testId="dir-where"><h2 className="font-heading text-lg font-bold text-[#0B3A5C] mb-1">Où en est chaque patient</h2>
        {!pg.items?.length ? <p className="text-[#34506B] py-3" data-testid="dir-empty">Rien à traiter pour le moment</p>
          : pg.items.map((x) => <PatientRow key={x.visit_id} x={x} onOpen={setVid} />)}
        <ShowMore shown={pg.items?.length || 0} total={pg.total} onMore={pg.more} busy={pg.busy} testId="dir-more" />
        <Useful when={pg.items}><p className="text-[12.5px] text-[#5F7085] pt-3">Étapes : Secrétariat · Infirmier · Médecin · Laboratoire · Pharmacie · Retour des services · Départ. « Retard » rouge au-delà d&apos;1 h dans la même étape. Cette vue ne montre aucun contenu médical.</p></Useful>
      </Card>
      <SideCards d={d} />
    </div>}
    {vid && <Suivi vid={vid} onClose={() => setVid(null)} />}
  </div>;
};
