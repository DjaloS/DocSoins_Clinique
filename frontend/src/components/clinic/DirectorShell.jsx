import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import api from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { Card, useLoad, Waiting } from "@/components/clinic/ClinicUi";
import { Side, Top } from "@/components/clinic/NurseShell";
import { NurseMessages } from "@/components/clinic/NurseMessages";
import { H1 } from "@/components/clinic/NurseKit";
import { OptionsView } from "@/components/clinic/OptionsView";
import { ListsEditor } from "@/components/clinic/ListsEditor";
import { DirTeam } from "@/components/clinic/DirTeam";
import { DirBoard, PatientRow, StageTag, Suivi } from "@/components/clinic/DirBoard";
import { ShowMore, Useful, usePagedList } from "@/components/common/ShowWhenUseful";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";

const DIR_LABELS = { tableau: "Tableau de bord", coordination: "Coordination", patients: "Patients", messages: "Messages", equipe: "Équipe et droits", options: "Options" };
const DIR_FILTERS = [["all", "Tout"], ["unread", "Non lus"], ["non_realise", "Non réalisés"], ["retard", "Retards"]];

const Coordination = ({ onOpen }) => {
  const { data: d, err, load } = useLoad(() => api.get("/clinic/direction/coordination").then((r) => r.data), [], 30000);
  if (!d) return <Waiting data={d} err={err} load={load} />;
  const empty = !d.flow.some((f) => f.count) && !d.undone.length;
  return <div className="space-y-5" data-testid="dir-coord"><H1 sub="Flux en direct, retards et non réalisés. Cette vue ne montre aucun contenu médical.">Coordination</H1>
    {empty && <p className="text-[#34506B]" data-testid="dir-coord-empty">Rien à traiter pour le moment</p>}
    <Useful when={d.flow.filter((f) => f.count)}><Card testId="dir-flow"><h2 className="font-heading text-lg font-bold text-[#0B3A5C] mb-3">Flux par étape</h2>
      <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2">{d.flow.map((f) => <div key={f.stage} className="rounded-xl border border-[#E3E9F0] p-3 text-center" data-testid={`dir-flow-${f.stage}`}>
        <p className={`text-2xl font-bold ${f.late ? "text-[#B42318]" : f.count ? "text-[#D97706]" : "text-[#9AA9BA]"}`}>{f.count}</p><p className="text-[13px] text-[#34506B]">{f.stage}</p>
        {f.late > 0 && <p className="text-[12px] font-semibold text-[#B42318]">{f.late} en retard</p>}</div>)}</div></Card></Useful>
    <Useful when={d.piles}><Card testId="dir-piles"><h2 className="font-heading text-lg font-bold text-[#0B3A5C] mb-2">Services</h2>
      {d.piles.map((s) => <div key={s.service} className="flex flex-wrap items-center justify-between gap-2 py-2 border-b border-[#EEF2F6] last:border-0 text-sm" data-testid={`dir-pile-${s.service}`}>
        <span className="text-[#34506B]">{s.service} : <b className="text-[#0B3A5C]">{s.waiting} en attente</b>{s.late ? `, ${s.late} depuis plus d'1 h` : ""}</span>
        {s.piling && <span className="rounded-full px-2.5 py-0.5 text-[12.5px] font-semibold bg-[#FFF4DC] text-[#6E5110]">S&apos;accumule</span>}</div>)}</Card></Useful>
    <Useful when={d.late}><Card testId="dir-coord-late"><h2 className="font-heading text-lg font-bold text-[#0B3A5C] mb-1">Retards (plus d&apos;1 h dans la même étape)</h2>
      {d.late.map((x) => <PatientRow key={x.visit_id} x={x} onOpen={onOpen} />)}</Card></Useful>
    <Useful when={d.undone}><Card testId="dir-undone"><h2 className="font-heading text-lg font-bold text-[#0B3A5C] mb-1">Non réalisés</h2>
      {d.undone.map((x, i) => <div key={i} className="flex flex-wrap gap-x-3 gap-y-0.5 py-2.5 border-b border-[#EEF2F6] last:border-0 text-sm" data-testid={`dir-undone-${i}`}>
        <b className="text-[#0B3A5C] break-words">{x.patient_name}</b><span className="text-[#34506B]">{x.service_label} · {x.hm}</span>
        <span className="basis-full text-[#B42318] break-words">Motif : {x.reason}</span></div>)}</Card></Useful>
  </div>;
};

const Patients = ({ q, onOpen }) => {
  const pg = usePagedList((offset, limit) => api.get("/clinic/direction/patients", { params: { q, offset, limit } }).then((r) => r.data), q);
  const day = (d) => new Date(`${d}T12:00:00`).toLocaleDateString("fr-FR");
  return <div className="space-y-5" data-testid="dir-patients"><H1 sub="Identité, dernière visite et étape. Aucun dossier médical.">Patients</H1>
    {pg.items && !pg.items.length && <p className="text-[#34506B]" data-testid="dir-patients-empty">{q ? "Aucun patient pour cette recherche" : "Rien à traiter pour le moment"}</p>}
    <Useful when={pg.items}><Card>{pg.items?.map((x) => <PatientRow key={x.patient_id} x={x} onOpen={onOpen}
      right={<><span className="text-[13px] text-[#5F7085] whitespace-nowrap">Dernière visite : {day(x.last_visit)}</span><StageTag s={x.stage} testId={`dir-pstage-${x.patient_id}`} /></>} />)}
      <ShowMore shown={pg.items?.length || 0} total={pg.total} onMore={pg.more} busy={pg.busy} testId="dir-pmore" /></Card></Useful>
  </div>;
};

const Help = ({ onClose }) => <Dialog open onOpenChange={(o) => !o && onClose()}><DialogContent className="max-w-md" data-testid="dir-help">
  <DialogHeader><DialogTitle className="font-heading text-[#0B3A5C]">Aide et raccourcis</DialogTitle><DialogDescription className="text-sm text-[#34506B]">Suivre la clinique, sans contenu médical.</DialogDescription></DialogHeader>
  <ul className="space-y-2 text-sm text-[#34506B] list-disc pl-5"><li>Tableau de bord : où en est chaque patient ; cliquez une ligne pour voir ses étapes et durées.</li>
    <li>« Retard » : plus d&apos;1 h dans la même étape.</li><li>Équipe et droits : ajoutez un collaborateur en 3 gestes.</li></ul>
  <p className="text-sm font-semibold text-[#0B3A5C]">Raccourcis</p>
  <ul className="space-y-1 text-sm text-[#34506B]"><li><kbd className="rounded border px-1.5">/</kbd> : rechercher un patient</li><li><kbd className="rounded border px-1.5">Échap</kbd> : fermer une fenêtre</li></ul>
</DialogContent></Dialog>;

// Espace directeur : même coque que les services. Aucun contenu médical ; pas de Caisse dans cette étape.
export const DirectorShell = ({ me, reloadMe }) => {
  const shell = useLoad(() => api.get("/clinic/direction/me").then((r) => r.data), [], 30000);
  const msgs = useLoad(() => api.get("/clinic/direction/messages").then((r) => r.data).catch(() => ({ items: [], unread: 0 })), [], 30000);
  const [page, setPage] = useState(null);
  const [q, setQ] = useState("");
  const [open, setOpen] = useState(false);
  const [help, setHelp] = useState(false);
  const [vid, setVid] = useState(null);
  const [lost, setLost] = useState(false);
  const { logout } = useAuth();
  const navigate = useNavigate();
  useEffect(() => {
    const k = (e) => { if (e.key === "/" && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement?.tagName)) { e.preventDefault(); document.querySelector("[data-testid=nurse-search]")?.focus(); } };
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, []);
  const s = shell.data;
  const lostPage = !!(s && page && !s.tabs.includes(page));
  useEffect(() => {
    if (lostPage) { setPage("messages"); setLost(true); }
  }, [lostPage]);
  if (!s) return <Waiting data={s} err={shell.err} load={shell.load} />;
  const cur = s.tabs.includes(page) ? page : s.tabs[0];
  const go = (k) => { setLost(false); setPage(k); shell.load(); };
  const onLogout = async () => { await logout(); navigate("/login", { replace: true }); };
  const role = s.is_director ? "Directeur" : "Administratrice";
  return (
    <div className="min-h-screen bg-[#F4F6F8]" data-testid="dir-shell">
      <Side me={me} pages={s.tabs} page={cur} go={go} labels={DIR_LABELS} place={me.active.district || me.active.city} badges={{ messages: msgs.data?.unread || 0 }}
        open={open} setOpen={setOpen} onLogout={onLogout} extra={[["aide", "Aide et raccourcis", () => setHelp(true)]]} />
      {open && <button type="button" className="md:hidden fixed inset-0 z-30 bg-black/40" aria-label="Fermer le menu" onClick={() => setOpen(false)} data-testid="nurse-menu-overlay" />}
      <div className="md:pl-64 min-w-0">
        <Top me={me} q={q} setQ={(v) => { setQ(v); if (v && s.tabs.includes("patients")) go("patients"); }} bell={msgs.data?.unread || 0} onBell={() => s.tabs.includes("messages") && go("messages")} setOpen={setOpen} onLogout={onLogout} role={role} />
        <main className="px-3 md:px-6 py-6 min-w-0 w-full">
          {cur === "tableau" && <DirBoard me={me} isDirector={s.is_director} />}
          {cur === "coordination" && <Coordination onOpen={setVid} />}
          {cur === "patients" && <Patients q={q} onOpen={setVid} />}
          {cur === "messages" && lost && <p className="mb-4 rounded-xl border border-[#F2D58A] bg-[#FFF8E6] px-4 py-3 text-sm font-semibold text-[#6E5110]" data-testid="dir-right-changed">Un droit a changé.</p>}
          {cur === "messages" && s.no_rights && <p className="mb-4 rounded-xl border border-[#F2D58A] bg-[#FFF8E6] px-4 py-3 text-sm text-[#6E5110]" data-testid="dir-no-rights">Le directeur n&apos;a encore activé aucun droit. Les autres pages apparaissent dès qu&apos;il les active.</p>}
          {cur === "messages" && (msgs.data ? <NurseMessages data={msgs.data} reload={msgs.load} onSee={(m) => m.visit_id && setVid(m.visit_id)} filterList={DIR_FILTERS} readBase="/clinic/direction/messages"
            seeLabel="Voir la fiche de suivi" note="Alertes automatiques et notifications. Cette vue ne montre aucun contenu médical." /> : <Waiting data={msgs.data} err={msgs.err} load={msgs.load} />)}
          {cur === "equipe" && <DirTeam isDirector={s.is_director} onChanged={() => { shell.load(); reloadMe?.(); }} />}
          {cur === "options" && <div className="space-y-5"><H1>Options</H1>{s.is_director ? <OptionsView onChanged={reloadMe} /> : <ListsEditor />}</div>}
        </main>
      </div>
      {vid && <Suivi vid={vid} onClose={() => setVid(null)} />}
      {help && <Help onClose={() => setHelp(false)} />}
    </div>
  );
};
