import { useState } from "react";
import { toast } from "sonner";
import api from "@/lib/api";
import { errText, fmtTime } from "@/lib/clinic";
import { card } from "@/components/consult/ConsultLayout";
import { Btn, useBusy } from "@/components/clinic/ClinicUi";
import { bmi, level } from "@/components/clinic/VitalsCard";

export const SERVICE_SHORT = { labo: "Labo", soins: "Soins", pharmacie: "Pharmacie" };
const SERVICE_LONG = { labo: "Laboratoire", soins: "Soins infirmiers", pharmacie: "Pharmacie" };
const DONE = { labo: ["prete", "non_faite"], soins: ["faite", "non_faite"], pharmacie: ["delivree", "non_faite"] };
export const isOpenReq = (r) => ![...DONE[r.service], "annulee"].includes(r.status);
// Un retour : résultat validé, soin fait ou non réalisé, médicament délivré (même en partie).
export const hasReturn = (r) => r.status !== "annulee" && (DONE[r.service].includes(r.status) || r.status === "partielle" || (r.doses || []).length > 0 || Object.keys(r.dispensing || {}).length > 0);

const fr = (x) => String(x).replace(".", ",");
const TILES = [["ta", "Tension", ""], ["temp", "Temp.", " °C"], ["pouls", "Pouls", ""], ["spo2", "SpO2", " %"], ["poids", "Poids", " kg"], ["imc", "IMC", ""], ["glyc", "Glycémie cap.", " g/L"]];
const EDIT_LABEL = { ta: "Tension", temp: "T°", pouls: "Pouls", spo2: "SpO2", glyc: "Gly. cap.", poids: "Poids", taille: "Taille", sys: "TA syst.", dia: "TA diast." };
const arrow = (lv) => (lv === "eleve" ? " ↑" : lv === "bas" ? " ↓" : "");

export const vitalTiles = (d) => {
  const v = d.vitals?.values || {};
  const th = d.vital_thresholds;
  const ta = v.ta || (v.sys ? `${v.sys}${v.dia ? `/${v.dia}` : ""}` : "");
  const [sys, dia] = ta.split("/");
  const val = { ...v, ta, imc: v.imc || bmi(v.poids, v.taille) };
  return TILES.map(([k, l, u]) => ({ k, l, has: !!val[k], text: val[k] ? `${fr(val[k])}${u}` : "—", lv: k === "ta" ? level(th, "sys", sys) || level(th, "dia", dia) : level(th, k, val[k]) }));
};

const Chip = ({ tone = "blue", children, testId }) => {
  const c = { blue: "bg-[#E8EEF9] text-[#1A52B8]", red: "bg-[#FDE8E8] text-[#B42318]", sun: "bg-[#FFF4DC] text-[#6E5110]", grey: "bg-[#EEF2F6] text-[#4E6178]" }[tone];
  return <span className={`inline-flex items-center rounded-full text-[12.5px] font-semibold px-2.5 py-1 text-right ${c}`} data-testid={testId}>{children}</span>;
};
const Row = ({ k, children, id }) => <div className="flex items-center justify-between gap-3 py-[11px] border-t border-[#EEF2F6] text-sm" data-testid={`cmark-${id}`}><span className="text-[#5B6E85]">{k}</span>{children}</div>;

export const AllergyChip = ({ d, testId }) => (d.allergies.length ? <Chip tone="red" testId={testId}>Allergie : {d.allergies.join(", ")}</Chip>
  : d.no_known_allergy ? <Chip tone="grey" testId={testId}>Aucune allergie connue</Chip> : <Chip tone="sun" testId={testId}>Allergie : à renseigner</Chip>);

const VitalsEdit = ({ d, onDone }) => {
  const [edit, setEdit] = useState({ ...(d.vitals?.values || {}) });
  const [busy, run] = useBusy();
  const save = () => run(() => api.post(`/clinic/visits/${d.visit.id}/vitals`, { values: edit }).then(() => { toast.success("Constantes corrigées, correction tracée"); onDone(true); }).catch((e) => toast.error(errText(e))));
  return <div className="mt-2 space-y-2" data-testid="consult-vitals-form">
    <div className="grid grid-cols-3 gap-2">{Object.keys(edit).filter((k) => k !== "motif").map((k) => <label key={k} className="text-[12px] text-[#5F7085]">{EDIT_LABEL[k] || k}
      <input className="block w-full min-h-[38px] rounded-lg border border-[#C4D2E4] px-2 text-sm text-[#0B3A5C]" value={edit[k] || ""} onChange={(e) => setEdit({ ...edit, [k]: e.target.value })} data-testid={`consult-vital-${k}`} /></label>)}</div>
    <div className="flex flex-wrap gap-2"><Btn disabled={busy} onClick={save} data-testid="consult-vitals-save">Enregistrer la correction</Btn><Btn kind="ghost" onClick={() => onDone(false)} data-testid="consult-vitals-cancel">Annuler</Btn></div>
  </div>;
};

// Constantes de l'infirmier en tuiles, correction tracée, ou renvoi à l'infirmier si elles manquent.
const Vitals = ({ d, onReload }) => {
  const [edit, setEdit] = useState(false);
  const [busy, run] = useBusy();
  const back = () => run(() => api.post(`/clinic/visits/${d.visit.id}/back-to-nurse`).then(() => { toast.success("Patient renvoyé à l'infirmier, qui est prévenu"); onReload(); }).catch((e) => toast.error(errText(e))));
  if (!d.vitals) return <div className="pb-2" data-testid="consult-no-vitals">{d.visit.direct_to_doctor ? <p className="text-sm text-[#34506B]" data-testid="consult-direct-note"><b>Pas de constantes prises</b> : envoyé directement par l&apos;accueil.</p> : <p className="text-sm"><b className="text-[#9A5B00]">Constantes non prises</b></p>}
    {d.modules.nursing && ["prepare", "en_consultation"].includes(d.visit.status) && <button type="button" disabled={busy} onClick={back} className="mt-2 min-h-[40px] px-3 rounded-xl border-[1.5px] border-[#1F5FD1] text-[#1F5FD1] text-sm font-semibold" data-testid="consult-back-to-nurse">Renvoyer à l&apos;infirmier</button>}</div>;
  const ch = d.vitals.changes || [];
  return <div className="pb-3" data-testid="consult-vitals">
    <p className="text-[13px] text-[#5B6E85] mb-2">Constantes · {d.vitals.by_name}, {fmtTime(d.vitals.at)} · <button type="button" onClick={() => setEdit(true)} className="font-semibold text-[#1F5FD1]" data-testid="consult-vitals-edit">Corriger</button></p>
    <div className="grid grid-cols-4 lg:grid-cols-3 gap-2">{vitalTiles(d).map((t) => <div key={t.k} className="rounded-xl border border-[#E3E9F0] bg-[#F7F9FC] px-2.5 py-2 min-w-0" data-testid={`vital-tile-${t.k}`}>
      <p className="text-[12px] text-[#5B6E85] leading-tight break-words">{t.l}</p><p className={`text-[16px] font-semibold leading-tight mt-0.5 break-words ${t.lv ? "text-[#B42318]" : t.has ? "" : "text-[#9AA9BA]"}`}>{t.text}{arrow(t.lv)}</p></div>)}</div>
    {ch.length > 0 && <p className="mt-2 text-[12.5px] text-[#5F7085]" data-testid="consult-vitals-changes">Corrigé par {d.vitals.by_name} à {fmtTime(d.vitals.at)} : {ch.map((c) => `${EDIT_LABEL[c.key] || c.key} ${c.old || "vide"} → ${c.new}`).join(", ")}</p>}
    {edit && <VitalsEdit d={d} onDone={(ok) => { setEdit(false); if (ok) onReload(); }} />}
  </div>;
};

const dayShort = (day) => (day ? new Date(`${day.slice(0, 10)}T12:00:00`).toLocaleDateString("fr-FR", { day: "2-digit", month: "short" }) : "");
const creat = (recent) => Object.entries(recent || {}).find(([k]) => k.startsWith("creat"))?.[1];

// Carte « Repères de la consultation » : constantes, allergies, dernière visite, dernière créatinine, demandes ou retours.
export const ClinicMarks = ({ d, reqs, onReload, onGo, mode }) => {
  const open = reqs.filter(isOpenReq);
  const back = reqs.filter(hasReturn);
  const cr = creat(d.recent_labs);
  if (mode === "returns") return (
    <div className={`${card} px-5 py-[18px] min-w-0`} data-testid="consult-marks">
      <p className="text-base font-semibold mb-1.5">Repères de la consultation</p>
      <div className="flex items-center justify-between gap-3 py-[11px] text-sm"><span className="text-[#5B6E85]">Retours reçus</span><Chip tone="sun" testId="cmark-returns-count">{back.length} service{back.length > 1 ? "s" : ""}</Chip></div>
      {reqs.filter((r) => r.status !== "annulee").map((r) => <Row key={r.id} k={SERVICE_LONG[r.service]} id={`svc-${r.id}`}><Chip tone={hasReturn(r) ? "blue" : "grey"}>{r.status_label}</Chip></Row>)}
    </div>
  );
  return (
    <div className={`${card} px-5 py-[18px] min-w-0`} data-testid="consult-marks">
      <p className="text-base font-semibold mb-1.5">Repères de la consultation</p>
      <Vitals d={d} onReload={onReload} />
      <Row k="Allergies" id="allergy"><AllergyChip d={d} testId="cmark-allergy-chip" /></Row>
      {d.access === "full" && d.antecedents && <Row k="Antécédents" id="antecedents"><b className="text-right font-semibold">{d.antecedents}</b></Row>}
      {d.last_visit && <Row k="Dernière visite" id="last-visit"><b className="font-semibold">{dayShort(d.last_visit)}</b></Row>}
      {cr && <Row k="Dernière créatinine" id="creat"><b className="font-semibold">{fr(cr.value)}{cr.unit && ` ${cr.unit}`}</b></Row>}
      {back.length > 0 ? <Row k={<>Retours reçus ({back.length}) <button type="button" onClick={() => onGo("returns")} className="ml-1 font-semibold text-[#1F5FD1]" data-testid="cmark-see-returns">Voir</button></>} id="returns"><Chip tone="sun">{back.map((r) => SERVICE_SHORT[r.service]).join(" · ")}</Chip></Row>
        : open.length > 0 && <Row k={`Demandes en cours (${open.length})`} id="open"><Chip tone="sun">{open.map((r) => `${SERVICE_SHORT[r.service]} : ${r.status_label}`).join(" · ")}</Chip></Row>}
    </div>
  );
};

// Rappel compact en haut des Prescriptions : constantes mesurées et allergie.
export const VitalsReminder = ({ d }) => {
  const t = vitalTiles(d).filter((x) => x.has);
  return <div className={`${card} px-4 py-2.5 flex flex-wrap items-center gap-x-3 gap-y-1.5 text-[13px]`} data-testid="consult-vitals-reminder">
    {t.length ? t.map((x) => <span key={x.k} className="text-[#5B6E85]">{x.l} <b className={x.lv ? "text-[#B42318]" : "text-[#0B3A5C]"}>{x.text}{arrow(x.lv)}</b></span>) : <span className="text-[#9A5B00] font-semibold">Constantes non prises</span>}
    <AllergyChip d={d} testId="reminder-allergy" />
  </div>;
};
