import { useState } from "react";
import api from "@/lib/api";
import { fmtTime, clinicToday, CLINIC_TZ } from "@/lib/clinic";
import { Btn, Card } from "@/components/clinic/ClinicUi";
import { ShowMore, usePagedList } from "@/components/common/ShowWhenUseful";
import { who } from "@/components/clinic/LabSheet";
import { PharmaSheet, RxTag } from "@/components/clinic/PharmaSheet";

const COUNTERS = [["todo", "À délivrer", "text-[#D97706]"], ["partial", "Délivrées en partie", "text-[#D97706]"], ["none", "Non délivrées", "text-[#B42318]"], ["closed", "Délivrées aujourd'hui", "text-[#0B3A5C]"]];
const FILTERS = [["tout", "Tout"], ["todo", "À délivrer"], ["partial", "Délivrées en partie"], ["closed", "Délivrées"], ["none", "Non délivrées"]];
const when = (iso) => (iso ? `${clinicToday(new Date(iso)) === clinicToday() ? "Aujourd'hui" : new Date(iso).toLocaleDateString("fr-FR", { day: "numeric", month: "short", timeZone: CLINIC_TZ })} · ${fmtTime(iso)}` : "");
const old = (r) => ["todo", "partial"].includes(r.state) && r.created_at && Date.now() - new Date(r.created_at).getTime() > 864e5;
const ini = (n) => (n || "P").split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join("");

const Row = ({ r, onOpen }) => {
  const open = ["todo", "partial"].includes(r.state);
  const meds = r.lines.length === 1 ? r.lines[0].name : `${r.lines.length} médicaments`;
  return <div className="flex flex-wrap items-center gap-3 py-3.5 border-b border-[#EEF2F6] last:border-0" data-testid={`pharma-row-${r.id}`}>
    <span className="w-[42px] h-[42px] shrink-0 rounded-full bg-[#E8EEF9] text-[#1F5FD1] text-[14px] font-semibold flex items-center justify-center">{ini(r.patient_name)}</span>
    <div className="flex-[1_1_220px] min-w-0">
      <p className="font-semibold text-[16px] flex flex-wrap items-center gap-1.5 break-words">{r.patient_name}
        {r.allergies.length > 0 && <span className="rounded-full px-2 py-0.5 text-[12px] font-semibold bg-[#FDE8E8] text-[#B42318]" data-testid={`pharma-row-allergy-${r.id}`}>Allergie : {r.allergies.join(", ")}</span>}
        <RxTag r={r} testId={`pharma-row-state-${r.id}`} />{old(r) && <span className="rounded-full px-2 py-0.5 text-[12px] font-semibold bg-[#FFF4DC] text-[#6E5110]" data-testid={`pharma-row-old-${r.id}`}>Ancienne</span>}</p>
      <p className="text-[13px] text-[#5B6E85] break-words" data-testid={`pharma-row-date-${r.id}`}>{[who(r), r.doctor_name, when(r.created_at), meds].filter(Boolean).join(" · ")}</p>
    </div>
    <div className="flex gap-2 ml-auto"><Btn kind="ghost" onClick={() => onOpen(r.id)} data-testid={`pharma-view-${r.id}`}>Voir</Btn>
      {open && <Btn onClick={() => onOpen(r.id)} data-testid={`pharma-open-${r.id}`}>{r.state === "partial" ? "Compléter" : "Délivrer"}</Btn>}</div>
  </div>;
};

const Counter = ({ k, l, c, n, on, onClick }) => <button type="button" onClick={onClick} aria-pressed={on} data-testid={`pharma-count-${k}`}
  className={`bg-white border rounded-2xl py-4 px-2 text-center transition-colors ${on ? "border-[#1F5FD1] ring-2 ring-[#1F5FD1]/20" : "border-[#E3E9F0] hover:border-[#C4D2E4]"}`}>
  <p className={`text-3xl font-bold ${n ? c : "text-[#9AA9BA]"}`}>{n}</p><p className="text-[13.5px] text-[#34506B] mt-1">{l}</p></button>;

// Écran « Ordonnances » : 4 compteurs toujours affichés (cliquables), filtres, 8 lignes puis « Afficher plus ». Aucun prix, montant ni stock.
export const PharmacySpace = ({ title, onChange }) => {
  const [rid, setRid] = useState(null);
  const [tab, setTab] = useState("tout");
  const [tick, setTick] = useState(0);
  const [meta, setMeta] = useState(null);
  const pg = usePagedList((offset, limit) => api.get("/clinic/pharmacy/requests", { params: { tab, offset, limit } }).then((r) => { setMeta(r.data); return r.data; }), `${tab}-${tick}`);
  if (rid) return <PharmaSheet rid={rid} onBack={() => { setRid(null); setTick((t) => t + 1); onChange?.(); }} />;
  return <div className="space-y-4 text-[#0B3A5C]" data-testid="pharmacy-space">
    {title}
    <div className="grid grid-cols-2 lg:grid-cols-4 gap-3" data-testid="pharma-counters">{COUNTERS.map(([k, l, c]) =>
      <Counter key={k} k={k} l={l} c={c} n={k === "none" ? meta?.tabs.none ?? 0 : meta?.counts[k] ?? 0} on={tab === k} onClick={() => setTab(tab === k ? "tout" : k)} />)}</div>
    <div className="flex flex-wrap gap-2" data-testid="pharma-filters">{FILTERS.map(([k, l]) => <button key={k} type="button" aria-pressed={tab === k} onClick={() => setTab(k)}
      className={`min-h-[40px] px-4 rounded-full text-sm font-semibold border ${tab === k ? "bg-[#0B3A5C] text-white border-[#0B3A5C]" : "bg-white border-[#C4D2E4]"}`} data-testid={`pharma-filter-${k}`}>{l}{k !== "tout" && meta ? ` (${meta.tabs[k]})` : ""}</button>)}
      {tab === "signal" && <span className="min-h-[40px] px-4 rounded-full text-sm font-semibold bg-[#FDE8E8] text-[#B42318] flex items-center" data-testid="pharma-filter-signal">Non délivrée à signaler ({meta?.tabs.signal ?? 0})</span>}</div>
    {pg.items && !pg.items.length && <p className="text-[#34506B]" data-testid="pharma-empty">Rien à traiter pour le moment</p>}
    {pg.items?.length > 0 && <Card testId="pharma-list">{pg.items.map((r) => <Row key={r.id} r={r} onOpen={setRid} />)}<ShowMore shown={pg.items.length} total={pg.total} onMore={pg.more} busy={pg.busy} testId="pharma-more" /></Card>}
    <p className="text-[12.5px] text-[#5B6E85]">Ordre : À délivrer d&apos;abord, les plus anciennes en premier. Cliquer un compteur filtre la liste. Aucun stock, aucun prix.</p>
  </div>;
};
