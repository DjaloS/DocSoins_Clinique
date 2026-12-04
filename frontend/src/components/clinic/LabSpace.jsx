import { useState } from "react";
import { toast } from "sonner";
import api from "@/lib/api";
import { errText, fmtTime, clinicDate, clinicToday, CLINIC_TZ } from "@/lib/clinic";
import { Btn, Card, CHIP, ErrorText, INPUT, useBusy, useLoad } from "@/components/clinic/ClinicUi";
import { ShowMore, usePagedList } from "@/components/common/ShowWhenUseful";
import { LabSheet, who } from "@/components/clinic/LabSheet";

const TUBE_WORD = { sec: ["tube sec", "tubes secs"], edta: ["tube EDTA", "tubes EDTA"], citrate: ["tube citrate", "tubes citrate"], fluorure: ["tube fluorure", "tubes fluorure"], héparine: ["tube héparine", "tubes héparine"] };
const tubeTxt = (t, n) => { const k = t.split(" (")[0].toLowerCase(); const w = TUBE_WORD[k] || (/^(pot|flacon|lame)/.test(k) ? [k, k.replace(/^(\S+)/, "$1s")] : [`tube ${k}`, `tubes ${k}`]); return `${n} ${w[n > 1 ? 1 : 0]}`; };
const TUBE_SHORT = (lines) => { const c = {}; lines.forEach((l) => { if (l.tube_label) c[l.tube_label] = (c[l.tube_label] || 0) + 1; }); return Object.entries(c).map(([t, n]) => tubeTxt(t, n)).join(", "); };
const when = (iso) => (iso ? `${clinicToday(new Date(iso)) === clinicToday() ? "Aujourd'hui" : new Date(iso).toLocaleDateString("fr-FR", { day: "numeric", month: "short", timeZone: CLINIC_TZ })} · ${fmtTime(iso)}` : "");
const STATE = { recue: ["En attente", "bg-[#FFF4DC] text-[#6E5110]"], en_cours: ["À saisir", "bg-[#FFF4DC] text-[#6E5110]"], partielle: ["À saisir", "bg-[#FFF4DC] text-[#6E5110]"],
  a_valider: ["À valider", "bg-[#E8EEF9] text-[#1A52B8]"], prete: ["Rendu", "bg-[#E6F6EC] text-[#166534]"], non_faite: ["Non réalisée", "bg-[#FDE8E8] text-[#B42318]"] };
const FILTERS = [["tout", "Tout"], ["saisir", "À saisir"], ["valider", "À valider"], ["rendus", "Rendus aujourd'hui"], ["non_faites", "Non réalisées"]];
const COUNTERS = [["attente", "En attente", "text-[#D97706]"], ["cours", "En cours", "text-[#5B6E85]"], ["valider", "À valider", "text-[#D97706]"], ["rendus", "Rendus aujourd'hui", "text-[#5B6E85]"]];
const initials = (n) => (n || "P").split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join("");

const External = ({ onDone }) => {
  const { data } = useLoad(() => api.get("/clinic/lab/external-visits").then((r) => r.data.items), []);
  const [pick, setPick] = useState(null);
  const [txt, setTxt] = useState("");
  const [err, setErr] = useState("");
  const [busy, run] = useBusy();
  if (!data?.length) return null;
  const save = () => run(() => api.post("/clinic/lab/external", { visit_id: pick, items: txt.split(/\n|;/).map((s) => s.trim()).filter(Boolean) })
    .then(() => { toast.success("Ordonnance externe enregistrée"); setPick(null); setTxt(""); setErr(""); onDone(); }).catch((e) => setErr(errText(e))));
  return <Card testId="lab-external" className="space-y-2"><p className="font-semibold text-[#0B3A5C]">Labo seul (ordonnance externe) à saisir</p>
    <div className="flex flex-wrap gap-2">{data.map((v) => <button key={v.id} type="button" aria-pressed={pick === v.id} onClick={() => setPick(v.id)} className={`${CHIP} ${pick === v.id ? "!bg-[#0B3A5C] !text-white !border-[#0B3A5C]" : ""}`} data-testid={`lab-external-${v.id}`}>{v.tracking_number} · {v.patient_name}</button>)}</div>
    {pick && <><textarea aria-label="Analyses de l'ordonnance" className={`${INPUT} min-h-[90px] py-2`} placeholder="Une analyse par ligne, comme sur l'ordonnance" value={txt} onChange={(e) => setTxt(e.target.value)} data-testid="lab-external-items" />
      <Btn disabled={!txt.trim() || busy} onClick={save} data-testid="lab-external-save">{busy ? "Envoi…" : "Enregistrer"}</Btn></>}
    <ErrorText>{err}</ErrorText></Card>;
};

const Row = ({ r, canValidate, busy, onOpen, onCollect }) => {
  const [lbl, cls] = STATE[r.status] || [r.status_label, "bg-[#EEF2F6] text-[#4E6178]"];
  const tubes = TUBE_SHORT(r.lines);
  return (
    <div className="flex flex-wrap items-center gap-3 py-3.5 border-b border-[#EEF2F6] last:border-0" data-testid={`lab-row-${r.id}`}>
      <span className="w-[42px] h-[42px] shrink-0 rounded-full bg-[#E8EEF9] text-[#1F5FD1] text-[14px] font-semibold flex items-center justify-center">{initials(r.patient_name)}</span>
      <div className="flex-[1_1_240px] min-w-0">
        <p className="font-semibold text-[16px] flex flex-wrap items-center gap-1.5" data-testid={`lab-patient-${r.id}`}>{r.patient_name}
          {r.priority === "urgente" && <span className="rounded-full px-2 py-0.5 text-[12px] font-semibold bg-[#FDE8E8] text-[#B42318]" data-testid={`lab-urgent-${r.id}`}>Urgent</span>}
          <span className={`rounded-full px-2 py-0.5 text-[12px] font-semibold ${cls}`} data-testid={`lab-state-${r.id}`}>{lbl}</span>
          {r.external && <span className="rounded-full px-2 py-0.5 text-[12px] bg-[#E8EEF9] text-[#1A52B8]">Ordonnance externe</span>}</p>
        <p className="text-[13px] text-[#5B6E85]" data-testid={`lab-who-${r.id}`}>{[who(r), r.doctor_name, when(r.created_at), r.exam_number && `N° d'examen ${r.exam_number}`].filter(Boolean).join(" · ")}{r.entered && r.status === "a_valider" && ` · saisi par ${r.entered.by_name} à ${fmtTime(r.entered.at)}`}</p>
        <p className="text-[13px] text-[#34506B]">{r.lines.map((l) => l.name).join(" · ")}{tubes && ` · ${tubes}`}{r.clinical_info && ` · « ${r.clinical_info} »`}
          {r.off > 0 && <b className="text-[#B42318]"> · {r.off} valeur{r.off > 1 ? "s" : ""} hors normes</b>}{r.status === "non_faite" && r.undone_reason && <b className="text-[#B42318]"> · {r.undone_reason}</b>}</p>
      </div>
      <div className="flex flex-wrap gap-2">
        {r.status === "recue" && <Btn disabled={busy} onClick={() => onCollect(r)} data-testid={`lab-collected-${r.id}`}>Échantillon reçu</Btn>}
        {["en_cours", "partielle"].includes(r.status) && <><Btn kind="ghost" onClick={() => onOpen(r.id)} data-testid={`lab-import-${r.id}`}>Importer</Btn><Btn onClick={() => onOpen(r.id)} data-testid={`lab-enter-${r.id}`}>Saisir</Btn></>}
        {(["a_valider", "prete", "non_faite"].includes(r.status) || r.status === "recue") && <Btn kind="ghost" onClick={() => onOpen(r.id)} data-testid={`lab-view-${r.id}`}>Voir</Btn>}
        {r.status === "a_valider" && canValidate && <Btn onClick={() => onOpen(r.id)} data-testid={`lab-validate-open-${r.id}`}>Valider</Btn>}
      </div>
    </div>
  );
};

// Écran 1 « Analyses » : 4 compteurs toujours affichés, filtres, urgences en tête, 8 lignes puis « Afficher plus ».
export const LabSpace = ({ onChange }) => {
  const [rid, setRid] = useState(null);
  const [filter, setFilter] = useState("tout");
  const [tick, setTick] = useState(0);
  const [meta, setMeta] = useState(null);
  const [busy, run] = useBusy();
  const pg = usePagedList((offset, limit) => api.get("/clinic/lab/requests", { params: { filter, offset, limit } }).then((r) => { setMeta(r.data); return r.data; }), `${filter}-${tick}`);
  const reload = () => { setTick((t) => t + 1); onChange?.(); };
  if (rid) return <LabSheet rid={rid} onBack={() => { setRid(null); reload(); }} />;
  const collect = (r) => run(() => api.post(`/clinic/requests/${r.id}/status`, { status: "en_cours" }).then(() => { toast.success("Échantillon reçu"); reload(); }).catch((e) => toast.error(errText(e))));
  const day = clinicDate();
  return (
    <div className="space-y-4 text-[#0B3A5C]" data-testid="lab-space">
      <p className="text-[13.5px] text-[#5B6E85] first-letter:uppercase" data-testid="lab-date">{day}</p>
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3" data-testid="lab-counters">{COUNTERS.map(([k, l, c]) => <div key={k} className="bg-white border border-[#E3E9F0] rounded-2xl py-4 px-2 text-center" data-testid={`lab-count-${k}`}>
        <p className={`text-3xl font-bold ${c}`}>{meta?.counts[k] ?? 0}</p><p className="text-[13.5px] text-[#34506B] mt-1">{l}</p></div>)}</div>
      <div className="flex flex-wrap gap-2" data-testid="lab-filters">{FILTERS.filter(([k]) => k !== "non_faites" || filter === k || meta?.tabs.non_faites > 0).map(([k, l]) => <button key={k} type="button" aria-pressed={filter === k} onClick={() => setFilter(k)}
        className={`min-h-[40px] px-4 rounded-full text-sm font-semibold border ${filter === k ? "bg-[#0B3A5C] text-white border-[#0B3A5C]" : "bg-white border-[#C4D2E4]"}`} data-testid={`lab-filter-${k}`}>{l}{k !== "tout" && meta ? ` (${meta.tabs[k]})` : ""}</button>)}</div>
      <External onDone={reload} />
      {pg.items && !pg.items.length && <p className="text-[#34506B]" data-testid="lab-empty">{filter === "tout" ? "Aucune demande pour le moment. Les analyses demandées par les médecins s'afficheront ici, les urgences en premier." : "Aucune demande pour ce filtre."}</p>}
      {pg.items?.length > 0 && <Card testId="lab-list">{pg.items.map((r) => <Row key={r.id} r={r} canValidate={meta?.can_validate} busy={busy} onOpen={setRid} onCollect={collect} />)}
        <ShowMore shown={pg.items.length} total={pg.total} onMore={pg.more} busy={pg.busy} testId="lab-more" /></Card>}
    </div>
  );
};
