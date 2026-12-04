import { useState } from "react";
import { useNavigate } from "react-router-dom";
import api from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { fmtTime } from "@/lib/clinic";
import { Card, useLoad, Waiting } from "@/components/clinic/ClinicUi";
import { Side, Top } from "@/components/clinic/NurseShell";
import { NurseMessages } from "@/components/clinic/NurseMessages";
import { NurseTeam } from "@/components/clinic/NurseTeam";
import { H1, ini, Tag } from "@/components/clinic/NurseKit";
import { LabSpace } from "@/components/clinic/LabSpace";
import { LabSheet, refText, who } from "@/components/clinic/LabSheet";

const LAB_LABELS = { analyses: "Analyses", patients: "Patients", messages: "Messages", equipe: "Équipe" };
const LAB_FILTERS = [["all", "Tout"], ["unread", "Non lus"], ["saisir", "À saisir"], ["validation", "Validation"]];

// Patients du laboratoire, en lecture : identité, demandes, résultats, renseignement et consigne seulement.
const LabPatients = ({ q, onOpen }) => {
  const { data, err, load } = useLoad(() => api.get("/clinic/lab/patients").then((r) => r.data.items), [], 30000);
  if (!data) return <Waiting data={data} err={err} load={load} />;
  const s = q.toLowerCase();
  const pts = data.filter((x) => !s || (x.patient_name || "").toLowerCase().includes(s) || (x.ds_code || "").toLowerCase().includes(s));
  return <div className="space-y-5" data-testid="lab-patients"><H1 sub="Patients ayant une demande d'analyse, en lecture">Patients</H1>
    {!pts.length && <p className="text-[#34506B]" data-testid="lab-patients-empty">Aucun patient</p>}
    {pts.map((x) => <Card key={x.patient_id} testId={`lab-patient-card-${x.patient_id}`} className="space-y-3">
      <div className="flex flex-wrap items-center gap-3"><span className="w-10 h-10 rounded-full bg-[#EEF3FC] text-[#1A52B8] text-sm font-bold flex items-center justify-center">{ini(x.patient_name)}</span>
        <div className="flex-1 min-w-[180px]"><b className="text-[#0B3A5C]">{x.patient_name}</b><p className="text-[13px] text-[#5F7085]">{who({ patient: x })}</p></div></div>
      {x.requests.map((r) => <div key={r.id} className="rounded-xl border border-[#E3E9F0] p-3 space-y-1.5 text-sm" data-testid={`lab-patient-req-${r.id}`}>
        <p className="flex flex-wrap items-center gap-2"><b className="text-[#0B3A5C]">N° d&apos;examen {r.exam_number || "—"}</b><Tag c={r.status === "prete" ? "green" : r.status === "non_faite" ? "red" : "orange"}>{r.status_label}</Tag>
          {r.priority === "urgente" && <Tag c="red">Urgent</Tag>}{r.corrected && <Tag c="blue">Corrigé</Tag>}<span className="text-[12.5px] text-[#5F7085]">{fmtTime(r.created_at)}</span></p>
        <p className="text-[#34506B]">{r.lines.join(" · ")}</p>
        {r.clinical_info && <p className="text-[13px] text-[#34506B]">Renseignement clinique : {r.clinical_info}</p>}
        {r.note && <p className="text-[13px] text-[#34506B]">Consigne : {r.note}</p>}
        {r.undone_reason && <p className="text-[13px] font-semibold text-[#B42318]">Non réalisée : {r.undone_reason}</p>}
        {r.rows.length > 0 && <div className="overflow-x-auto"><table className="w-full min-w-[360px] text-[13px]"><tbody>{r.rows.map((y, i) => <tr key={i} className="border-t border-[#EEF2F6]">
          <td className="py-1.5 pr-2">{y.analyte}</td><td className={`pr-2 font-semibold ${y.flag ? "text-[#B42318]" : ""}`}>{y.value} {y.unit}</td><td className="text-[#5F7085]">{refText(y)}</td></tr>)}</tbody></table></div>}
        <button type="button" onClick={() => onOpen(r.id)} className="text-[13px] font-semibold text-[#1F5FD1]" data-testid={`lab-patient-open-${r.id}`}>Voir la demande</button>
      </div>)}
    </Card>)}
  </div>;
};

// Espace laboratoire de la clinique : même coque que l'infirmerie, menus réglés par le responsable.
export const LabShell = ({ me }) => {
  const shell = useLoad(() => api.get("/clinic/lab/me").then((r) => r.data), [], 30000);
  const msgs = useLoad(() => api.get("/clinic/lab/messages").then((r) => r.data).catch(() => ({ items: [], unread: 0 })), [], 30000);
  const [page, setPage] = useState(null);
  const [rid, setRid] = useState(null);
  const [q, setQ] = useState("");
  const [open, setOpen] = useState(false);
  const [nav, setNav] = useState(0);
  const { logout } = useAuth();
  const navigate = useNavigate();
  const s = shell.data;
  if (!s) return <Waiting data={s} err={shell.err} load={shell.load} />;
  const pages = [...Object.keys(s.tabs).filter((k) => s.tabs[k]), ...(s.head ? ["equipe"] : [])];
  const cur = pages.includes(page) ? page : pages[0];
  const go = (k) => { setRid(null); setPage(k); setNav((n) => n + 1); };
  const see = (id) => { setRid(id); setPage("analyses"); };
  const onLogout = async () => { await logout(); navigate("/login", { replace: true }); };
  const reload = () => { msgs.load(); shell.load(); };
  const place = me.active.district || me.active.city;
  const role = me.function || (s.head ? "Responsable du laboratoire" : "Laborantin");
  return (
    <div className="min-h-screen bg-[#F4F6F8]" data-testid="lab-shell">
      <Side me={me} pages={pages} page={cur} go={go} labels={LAB_LABELS} place={place} badges={{ analyses: s.todo, messages: msgs.data?.unread || 0 }} open={open} setOpen={setOpen} onLogout={onLogout} />
      {open && <button type="button" className="md:hidden fixed inset-0 z-30 bg-black/40" aria-label="Fermer le menu" onClick={() => setOpen(false)} data-testid="nurse-menu-overlay" />}
      <div className="md:pl-64 min-w-0">
        <Top me={me} q={q} setQ={(v) => { setQ(v); if (v && s.tabs.patients) go("patients"); }} bell={msgs.data?.unread || 0} onBell={() => s.tabs.messages && go("messages")} setOpen={setOpen} onLogout={onLogout} role={role} />
        <main className="px-3 md:px-6 py-6 max-w-[1200px] min-w-0">
          {!pages.length && <Card testId="lab-no-access"><p className="text-[#34506B]">Aucun espace n&apos;est ouvert pour votre compte. Contactez le responsable du laboratoire.</p></Card>}
          {cur === "analyses" && (rid ? <LabSheet rid={rid} onBack={() => { setRid(null); reload(); }} /> : <><H1>Analyses</H1><div className="mt-3"><LabSpace key={nav} onChange={reload} /></div></>)}
          {cur === "patients" && <LabPatients q={q} onOpen={(id) => (s.tabs.analyses ? see(id) : null)} />}
          {cur === "messages" && (msgs.data ? <NurseMessages data={msgs.data} reload={reload} onSee={(m) => m.request_id && see(m.request_id)} filterList={LAB_FILTERS} readBase="/clinic/lab/messages"
            seeLabel="Voir la demande" note="Lire une notification ne valide aucun résultat." /> : <Waiting data={msgs.data} err={msgs.err} load={msgs.load} />)}
          {cur === "equipe" && <NurseTeam base="/clinic/lab" journalTitle="Journal du laboratoire" validateNote />}
        </main>
      </div>
    </div>
  );
};
