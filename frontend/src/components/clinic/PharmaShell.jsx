import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import api from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { fmtDateTime } from "@/lib/clinic";
import { Card, useLoad, Waiting } from "@/components/clinic/ClinicUi";
import { Side, Top } from "@/components/clinic/NurseShell";
import { NurseMessages } from "@/components/clinic/NurseMessages";
import { NurseTeam } from "@/components/clinic/NurseTeam";
import { H1, ini } from "@/components/clinic/NurseKit";
import { PharmacySpace } from "@/components/clinic/PharmacySpace";
import { PharmaSheet, RxTag } from "@/components/clinic/PharmaSheet";
import { who } from "@/components/clinic/LabSheet";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";

const PH_LABELS = { ordonnances: "Ordonnances", patients: "Patients", messages: "Messages", equipe: "Équipe" };
const PH_FILTERS = [["all", "Tout"], ["unread", "Non lus"], ["delivrer", "À délivrer"], ["signal", "Signalements"]];

// Patients de la pharmacie, en lecture : identité, dernière ordonnance et état. Aucun diagnostic ni note du médecin.
const PharmaPatients = ({ q, onOpen }) => {
  const { data, err, load } = useLoad(() => api.get("/clinic/pharmacy/patients").then((r) => r.data.items), [], 30000);
  if (!data) return <Waiting data={data} err={err} load={load} />;
  const s = q.toLowerCase();
  const pts = data.filter((x) => !s || (x.patient_name || "").toLowerCase().includes(s) || (x.patient?.ds_code || "").toLowerCase().includes(s));
  return <div className="space-y-5" data-testid="pharma-patients"><H1 sub="Patients ayant une ordonnance destinée à la pharmacie">Patients</H1>
    {!pts.length && <p className="text-[#34506B]" data-testid="pharma-patients-empty">{s ? "Aucun patient pour cette recherche" : "Rien à traiter pour le moment"}</p>}
    {pts.length > 0 && <Card>{pts.map((x) => <button key={x.patient_id} type="button" onClick={() => onOpen(x.request_id)} data-testid={`pharma-patient-${x.patient_id}`}
      className="w-full text-left flex flex-wrap items-center gap-3 py-3 border-b border-[#EEF2F6] last:border-0 hover:bg-[#F8FAFC]">
      <span className="w-10 h-10 shrink-0 rounded-full bg-[#EEF3FC] text-[#1A52B8] text-sm font-bold flex items-center justify-center">{ini(x.patient_name)}</span>
      <span className="flex-[1_1_200px] min-w-0"><b className="block text-[#0B3A5C] break-words">{x.patient_name}</b>
        <span className="block text-[12.5px] text-[#5F7085]">{who(x)}</span></span>
      <span className="text-[13px] text-[#34506B]">Dernière ordonnance : {fmtDateTime(x.last_at)}{x.count > 1 ? ` · ${x.count} ordonnances` : ""}</span>
      <RxTag r={x} testId={`pharma-patient-state-${x.patient_id}`} />
    </button>)}</Card>}
  </div>;
};

const Help = ({ onClose }) => <Dialog open onOpenChange={(o) => !o && onClose()}><DialogContent className="max-w-md" data-testid="pharma-help">
  <DialogHeader><DialogTitle className="font-heading text-[#0B3A5C]">Aide et raccourcis</DialogTitle><DialogDescription className="text-sm text-[#34506B]">Délivrer une ordonnance de la clinique.</DialogDescription></DialogHeader>
  <ul className="space-y-2 text-sm text-[#34506B] list-disc pl-5">
    <li>Ouvrez une ordonnance avec « Délivrer », saisissez les boîtes remises puis « Confirmer la délivrance ».</li>
    <li>Moins que le prescrit : « Délivrée en partie », à compléter plus tard.</li>
    <li>« Substituer » ou « Non délivré » demandent un motif ; le médecin est informé.</li>
    <li>Cliquer un compteur filtre la liste.</li>
  </ul>
  <p className="text-sm font-semibold text-[#0B3A5C]">Raccourcis</p>
  <ul className="space-y-1 text-sm text-[#34506B]"><li><kbd className="rounded border px-1.5">/</kbd> : rechercher un patient</li><li><kbd className="rounded border px-1.5">Échap</kbd> : fermer une fenêtre</li></ul>
</DialogContent></Dialog>;

// Espace pharmacie de la clinique : même coque que l'infirmerie et le laboratoire. Aucun montant ni stock.
export const PharmaShell = ({ me }) => {
  const shell = useLoad(() => api.get("/clinic/pharmacy/me").then((r) => r.data), [], 30000);
  const msgs = useLoad(() => api.get("/clinic/pharmacy/messages").then((r) => r.data).catch(() => ({ items: [], unread: 0 })), [], 30000);
  const [page, setPage] = useState(null);
  const [rid, setRid] = useState(null);
  const [q, setQ] = useState("");
  const [open, setOpen] = useState(false);
  const [help, setHelp] = useState(false);
  const [nav, setNav] = useState(0);
  const { logout } = useAuth();
  const navigate = useNavigate();
  useEffect(() => {
    const k = (e) => { if (e.key === "/" && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement?.tagName)) { e.preventDefault(); document.querySelector("[data-testid=nurse-search]")?.focus(); } };
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, []);
  const s = shell.data;
  if (!s) return <Waiting data={s} err={shell.err} load={shell.load} />;
  const pages = [...Object.keys(s.tabs).filter((k) => s.tabs[k]), ...(s.head ? ["equipe"] : [])];
  const cur = pages.includes(page) ? page : pages[0];
  const go = (k) => { setRid(null); setPage(k); setNav((n) => n + 1); };
  const see = (id) => { if (s.tabs.ordonnances) { setRid(id); setPage("ordonnances"); } };
  const onLogout = async () => { await logout(); navigate("/login", { replace: true }); };
  const reload = () => { msgs.load(); shell.load(); };
  const role = me.function || (s.head ? "Pharmacien responsable" : "Pharmacie");
  return (
    <div className="min-h-screen bg-[#F4F6F8]" data-testid="pharma-shell">
      <Side me={me} pages={pages} page={cur} go={go} labels={PH_LABELS} place={me.active.district || me.active.city} badges={{ ordonnances: s.todo, messages: msgs.data?.unread || 0 }}
        open={open} setOpen={setOpen} onLogout={onLogout} extra={[["aide", "Aide et raccourcis", () => setHelp(true)]]} />
      {open && <button type="button" className="md:hidden fixed inset-0 z-30 bg-black/40" aria-label="Fermer le menu" onClick={() => setOpen(false)} data-testid="nurse-menu-overlay" />}
      <div className="md:pl-64 min-w-0">
        <Top me={me} q={q} setQ={(v) => { setQ(v); if (v && s.tabs.patients) go("patients"); }} bell={msgs.data?.unread || 0} onBell={() => s.tabs.messages && go("messages")} setOpen={setOpen} onLogout={onLogout} role={role} />
        <main className="px-3 md:px-6 py-6 min-w-0 w-full">
          {!pages.length && <Card testId="pharma-no-access"><p className="text-[#34506B]">Aucun espace n&apos;est ouvert pour votre compte. Contactez le responsable de la pharmacie.</p></Card>}
          {cur === "ordonnances" && (rid ? <PharmaSheet rid={rid} onBack={() => { setRid(null); reload(); }} /> : <PharmacySpace key={nav} title={<H1>Ordonnances</H1>} onChange={reload} />)}
          {cur === "patients" && <PharmaPatients q={q} onOpen={see} />}
          {cur === "messages" && (msgs.data ? <NurseMessages data={msgs.data} reload={reload} onSee={(m) => m.request_id && see(m.request_id)} filterList={PH_FILTERS} readBase="/clinic/pharmacy/messages"
            seeLabel="Voir l'ordonnance" note="Lire une notification ne délivre aucun médicament." /> : <Waiting data={msgs.data} err={msgs.err} load={msgs.load} />)}
          {cur === "equipe" && <NurseTeam base="/clinic/pharmacy" journalTitle="Journal de la pharmacie" />}
        </main>
      </div>
      {help && <Help onClose={() => setHelp(false)} />}
    </div>
  );
};
