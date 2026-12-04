import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import { titleName, hFmt } from "@/lib/format";
import { useLoad } from "@/components/clinic/ClinicUi";
import { hhmmClinic } from "@/lib/clinic";
import { CSTATES, stateLabel } from "@/lib/clinicStates";
import { Tags } from "@/components/clinic/ClinicBridge";

const card = "bg-white border border-[#E3E9F0] rounded-2xl shadow-[0_1px_2px_rgba(11,58,92,.04),0_6px_18px_rgba(11,58,92,.04)]";
const BY = { medecin: "pris par le médecin", medecin_suivi: "pris par le médecin (suivi)", secretariat: "pris par le secrétariat" };
export const canOpen = (a) => a.state === "pret" || a.state === "retour" || (a.state === "consult" && a.visit_status === "en_consultation");
export const patientsOf = (d) => (d?.appts || []).filter((a) => a.state !== "regroupe");
const hm = (t) => hFmt((t || "").slice(0, 5));
const pl = (n, w) => `${n} ${w}${n > 1 ? "s" : ""}`;

// Données « Aujourd'hui » du médecin en mode clinique : une seule source pour l'en-tête, les tuiles et les listes.
export const useClinicToday = (deps = [], on = true) => useLoad(() => (on ? api.get("/clinic/doctor/today").then((r) => r.data) : Promise.resolve(null)), [...deps, on], on ? 30000 : 0);

// Agenda clinique : le statut affiché suit la visite clinique, pas le statut Cabinet.
const AS = { confirme: "CONFIRMED", accueil: "CONFIRMED", infirmier: "CONFIRMED", pret: "ARRIVED", consult: "CONFIRMED", services: "CONFIRMED", retour: "ARRIVED", termine: "COMPLETED" };
export const clinicAppts = (appts, data) => {
  const st = Object.fromEntries((data?.appts || []).map((a) => [a.id, a.state]));
  const info = Object.fromEntries((data?.appts || []).map((a) => [a.id, a]));
  return appts.map((a) => (st[a.id] ? { ...a, status: AS[st[a.id]] || "CONFIRMED", clinic: info[a.id] } : a.status === "ARRIVED" ? { ...a, status: "CONFIRMED" } : a));
};
export const clinicSeen = (data) => new Set((data?.appts || []).filter((a) => a.state === "consult").map((a) => a.patient_id));

const pret = (n) => `${n} prêt${n > 1 ? "s" : ""} pour le médecin`;
export const clinicSummary = (d) => (!d ? "…" : !d.appts.length && !d.walkins?.length ? "Aucun rendez-vous aujourd'hui."
  : `${pl(patientsOf(d).length + (d.walkins || []).filter((w) => !w.yesterday).length, "patient")} aujourd'hui · ${pret(waitingOf(d))} · ${d.nurse} chez l'infirmier · ${d.desk || 0} à l'accueil`);

export const useStartVisit = () => {
  const navigate = useNavigate();
  const [busy, setBusy] = useState(null);
  const start = (visitId, status) => {
    setBusy(visitId);
    (["en_consultation", "services_en_cours"].includes(status) ? Promise.resolve() : api.post(`/clinic/visits/${visitId}/start`))
      .then(() => navigate(`/medecin?v=clinic-consult&visit=${visitId}${status === "retour_medecin" ? "&step=results" : ""}`))
      .catch((e) => toast.error(formatApiErrorDetail(e.response?.data?.detail))).finally(() => setBusy(null));
  };
  return [busy, start];
};

const Badge = ({ a, testId }) => { const c = (CSTATES[a.state] || CSTATES.confirme)[1]; const label = a.state === "regroupe" ? `Regroupé avec le rendez-vous de ${hm(a.grouped_with)}` : stateLabel(a.state, a.sent_to_nurse_at); return <span className="inline-flex flex-wrap items-center gap-1"><span className={`inline-flex rounded-full px-2.5 py-1 text-[12.5px] font-semibold ${c}`} data-testid={testId}>{label}</span><Tags v={{ id: a.id, direct_to_doctor: a.direct || a.direct_to_doctor, kind: a.kind }} /></span>; };

const btnPri = "min-h-[38px] px-3.5 rounded-xl bg-[#1F5FD1] text-white text-[13px] font-semibold whitespace-nowrap hover:bg-[#1A52B8] transition-colors";
const btnGhost = "min-h-[38px] px-3.5 rounded-xl border-[1.5px] border-[#C4D2E4] bg-white text-[13px] font-semibold whitespace-nowrap hover:bg-[#F4F6F9] transition-colors";
// Action selon l'état : « À l'accueil », « Chez l'infirmier » et « Regroupé » n'ont aucun bouton.
const ACTION = { pret: ["Démarrer la consultation", btnPri], consult: ["Reprendre", btnPri], services: ["Reprendre", btnGhost], retour: ["Lire les résultats", btnPri], termine: ["Voir", btnGhost] };
const Action = ({ a, busy, start, onFile, full, testId }) => {
  const x = ACTION[a.state];
  if (!x || !a.visit_id) return null;
  const go = () => (a.state === "termine" ? onFile?.({ patient_id: a.patient_id, patient_name: a.patient_name }) : start(a.visit_id, a.visit_status));
  return <button type="button" disabled={busy === a.visit_id} onClick={go} className={`${x[1]} ${full ? "w-full" : ""}`} data-testid={testId}>{x[0]}</button>;
};

const DayRow = ({ a, busy, start, onFile }) => (
  <div className="flex flex-wrap xl:flex-nowrap items-center gap-x-3 gap-y-1.5 px-3.5 md:px-5 py-[11px] border-b border-[#EEF2F6]" data-testid={`day-appt-row-${a.id}`}>
    <b className="w-[60px] shrink-0 text-sm">{hm(a.time)}</b>
    <div className="flex-[1_1_calc(100%-72px)] xl:flex-1 min-w-0" data-testid={`day-appt-name-${a.id}`}>
      <p className="text-sm font-semibold break-words">{a.yesterday && <span className="mr-1.5 rounded-full bg-[#FFF4DC] text-[#6E5110] px-2 py-0.5 text-[11.5px] font-semibold" data-testid={`day-appt-yesterday-${a.id}`}>Hier</span>}{titleName(a.patient_name)}</p>
      <p className="text-[12.5px] text-[#5B6E85] break-words">{[a.motif || (a.kind === "sans_rdv" ? "Sans rendez-vous" : ""), a.ds_code].filter(Boolean).join(" · ")}</p>
      {a.state !== "regroupe" && a.by && <p className="text-[11.5px] text-[#8193A8]" data-testid={`day-appt-by-${a.id}`}>{BY[a.by]}</p>}
    </div>
    <span className="xl:w-[210px] min-w-0"><Badge a={a} testId={`day-appt-state-${a.id}`} />{a.services && <span className="block text-[11.5px] text-[#5B6E85] mt-0.5" data-testid={`day-appt-services-${a.id}`}>{a.services}</span>}</span>
    <span className="ml-auto xl:w-[190px] flex justify-end"><Action a={a} busy={busy} start={start} onFile={onFile} testId={`day-appt-action-${a.id}`} /></span>
  </div>
);

// Menu de l'Agenda en clinique : l'action de l'état (sauf « Voir », déjà dans le menu), sinon l'état seul.
export const ClinicCall = ({ a }) => {
  const [busy, start] = useStartVisit();
  return ACTION[a.state] && a.state !== "termine" ? <Action a={a} busy={busy} start={start} full testId={`day-menu-open-${a.id}`} />
    : <Badge a={a} testId={`day-menu-state-${a.id}`} />;
};

const TABS = [["tous", "Tous", null], ["recevoir", "À recevoir", ["confirme", "accueil", "infirmier", "pret", "consult", "services", "retour"]], ["attente", "En salle d'attente", ["pret", "retour"]], ["termines", "Terminés", ["termine"]]];

// Une ligne par visite (ou par RDV sans visite), visites d'hier non clôturées en tête.
export const dayRows = (items, walkins = []) => {
  const seen = new Set();
  return [...(items || []), ...walkins.map((w) => ({ ...w, time: w.time || hhmmClinic(w.arrived_at), kind: w.kind || "sans_rdv" }))]
    .sort((x, y) => (x.state === "termine" ? 1 : 0) - (y.state === "termine" ? 1 : 0) || (x.yesterday ? 1 : 0) - (y.yesterday ? 1 : 0))
    .filter((a) => { const k = a.patient_id || a.visit_id || a.id; if (seen.has(k)) return false; seen.add(k); return true; })
    .sort((x, y) => (x.yesterday ? 0 : 1) - (y.yesterday ? 0 : 1) || (x.time || "").localeCompare(y.time || ""));
};
const inTab = (rows, k) => { const s = TABS.find((t) => t[0] === k)[2]; return s ? rows.filter((a) => s.includes(a.state)) : rows; };
// Tuile et onglet « En salle d'attente » : même calcul.
export const waitingOf = (d) => inTab(dayRows(d?.appts, d?.walkins), "attente").length;

// « Votre journée » du médecin de clinique : même carte que le Cabinet, états de la visite clinique.
export const DayAppts = ({ items, walkins = [], onFile }) => {
  const [tab, setTab] = useState("recevoir");
  const [all, setAll] = useState(false);
  const [busy, start] = useStartVisit();
  const rows = dayRows(items, walkins);
  const pick = (k) => inTab(rows, k);
  const list = pick(tab);
  const people = rows.filter((a) => a.state !== "regroupe");
  return (
    <section className={`${card} pt-[18px] pb-1.5 min-w-0`} data-testid="day-appts">
      <div className="flex flex-wrap items-center gap-2.5 px-3.5 md:px-5 pb-3">
        <div className="flex-[1_1_200px]"><h2 className="text-[17px] font-semibold">Votre journée</h2><p className="text-[13px] text-[#5B6E85]">Rendez-vous et salle d&apos;attente, mis à jour en direct</p></div>
        <a href="/medecin?v=agenda" className="text-sm font-semibold text-[#1F5FD1] min-h-[36px] inline-flex items-center" data-testid="day-see-agenda">Voir l&apos;agenda</a>
      </div>
      <div className="flex flex-wrap gap-1.5 px-3.5 md:px-5 pb-3" data-testid="day-tabs">
        {TABS.map(([k, l]) => <button key={k} type="button" onClick={() => { setTab(k); setAll(false); }} className={`min-h-[40px] px-[15px] rounded-full border text-[13.5px] font-semibold whitespace-nowrap transition-colors ${tab === k ? "bg-[#0B3A5C] border-[#0B3A5C] text-white" : "bg-white border-[#DCE4EE]"}`} data-testid={`day-tab-${k}`}>{l}{k !== "tous" && <span className="font-normal"> ({pick(k).length})</span>}</button>)}
      </div>
      <div className="hidden xl:flex gap-3 px-5 py-2 text-[12.5px] text-[#5B6E85] bg-[#F8FAFC] border-y border-[#EEF2F6]"><span className="w-[60px]">Heure</span><span className="flex-1">Patient et motif</span><span className="w-[210px]">Statut</span><span className="w-[190px] text-right">Action</span></div>
      {!rows.length ? <p className="px-5 py-7 text-center font-semibold" data-testid="day-empty">Aucun rendez-vous aujourd&apos;hui</p>
        : !list.length ? <p className="px-5 py-6 text-center text-sm text-[#5B6E85]" data-testid="day-tab-empty">Aucun patient dans cette liste pour le moment.</p>
          : (all ? list : list.slice(0, 8)).map((a) => <DayRow key={a.id} a={a} busy={busy} start={start} onFile={onFile} />)}
      {list.length > 8 && !all && <button type="button" onClick={() => setAll(true)} className="mx-3.5 md:mx-5 mt-1 min-h-[36px] text-sm font-semibold text-[#1F5FD1]" data-testid="day-appts-more">Afficher plus ({list.length - 8})</button>}
      {!!rows.length && <p className="px-3.5 md:px-5 pt-2.5 pb-1.5 text-[12.5px] text-[#5B6E85]" data-testid="day-footer">{people.length} rendez-vous, {pl(people.filter((a) => a.state === "termine").length, "terminé")}</p>}
    </section>
  );
};

// Carte « Patient suivant » : le patient prêt depuis le plus longtemps.
export const NextClinicPatient = ({ data }) => {
  const [busy, start] = useStartVisit();
  const ready = [...(data?.appts || []), ...(data?.walkins || [])].filter((a) => a.state === "pret")
    .sort((x, y) => (x.arrived_at || x.time || "").localeCompare(y.arrived_at || y.time || ""));
  const n = ready[0];
  if (!n) return null;
  return (
    <div className={`${card} p-[18px] flex flex-col gap-2.5`} data-testid="next-patient-card">
      <p className="text-[13px] font-semibold text-[#5B6E85]">Patient suivant</p>
      <div className="min-w-0"><p className="text-[17px] font-semibold break-words" data-testid="next-patient-name">{titleName(n.patient_name)}</p>
        <p className="text-[13px] text-[#5B6E85]" data-testid="next-patient-when">{n.time ? `${hm(n.time)}, ` : ""}prêt pour le médecin</p></div>
      <button type="button" disabled={busy === n.visit_id} onClick={() => start(n.visit_id, n.visit_status)} className={`${btnPri} min-h-[44px] text-sm`} data-testid="next-patient-start">Démarrer la consultation</button>
    </div>
  );
};

// Salle d'attente de l'Agenda en mode clinique : « Appeler » seulement après l'envoi par l'infirmier.
export const ClinicWaiting = ({ data }) => {
  const [busy, start] = useStartVisit();
  const rows = [...(data?.appts || []), ...(data?.walkins || [])].filter((a) => ["pret", "infirmier"].includes(a.state)).sort((x, y) => (x.state === "pret" ? -1 : 1) - (y.state === "pret" ? -1 : 1));
  return (
    <div className={`${card} px-5 py-[18px]`} data-testid="agenda-waiting">
      <p className="flex items-center text-base font-semibold mb-1">Salle d&apos;attente<span className="ml-auto rounded-full bg-[#E3F5EA] text-[#17683A] text-[12.5px] px-2.5 py-0.5" data-testid="agenda-waiting-count">{data ? data.waiting : "…"}</span></p>
      {data && !rows.length && <p className="text-sm text-[#5B6E85] py-2">Personne en salle d&apos;attente.</p>}
      {rows.map((a, i) => (
        <div key={a.id} className={`flex flex-wrap items-center gap-2 py-[11px] text-sm ${i ? "border-t border-[#EEF2F6]" : ""}`} data-testid={`agenda-wait-${a.id}`}>
          <p className="flex-[1_1_120px] min-w-0 font-semibold break-words">{titleName(a.patient_name)}</p>
          {a.state === "pret" ? <><Badge a={a} /><button type="button" disabled={busy === a.visit_id} onClick={() => start(a.visit_id, a.visit_status)} className="min-h-[36px] px-3 rounded-xl bg-[#1F5FD1] text-white text-[13px] font-semibold" data-testid={`agenda-call-${a.id}`}>Appeler</button></>
            : <Badge a={a} testId={`agenda-nurse-${a.id}`} />}
        </div>
      ))}
    </div>
  );
};
