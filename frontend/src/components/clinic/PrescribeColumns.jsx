import { useState } from "react";
import { X } from "lucide-react";
import { Field, INPUT } from "@/components/clinic/ClinicUi";
import { CatalogSearch } from "@/components/clinic/CatalogSearch";
import { Switch } from "@/components/ui/switch";

const COL = "bg-white rounded-2xl border border-[#E3E9F0] p-4 space-y-3 min-w-0 h-full";
const ADD = "w-full min-h-[44px] rounded-xl border-[1.5px] border-[#C4D2E4] text-sm font-semibold text-[#1F5FD1] hover:border-[#1F5FD1]";
const H = ({ children, sub, n, none }) => <div className="flex items-start gap-2"><div className="flex-1"><h3 className="font-heading font-bold text-[#0B3A5C]">{children}</h3><p className="text-[12.5px] text-[#5F7085]">{sub}</p></div>
  <span className={`rounded-full px-2.5 py-0.5 text-[12px] font-semibold ${n ? "bg-[#E8EEF9] text-[#1A52B8]" : "bg-[#EEF2F6] text-[#5F7085]"}`}>{n ? n : none}</span></div>;
const Remove = ({ onClick, testId }) => <button type="button" onClick={onClick} aria-label="Retirer" className="w-8 h-8 inline-flex items-center justify-center rounded-lg text-[#5F7085] hover:bg-[#EEF3FC]" data-testid={testId}><X className="w-4 h-4" /></button>;
const TIMES = ["06:00", "08:00", "10:00", "12:00", "14:00", "16:00", "18:00", "20:00", "22:00", "00:00"];
export const nrm = (s) => (s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();
const tubeName = (t) => (t || "").replace(/^tube\s+/i, "");

// Résumé des tubes : un tube par type, quel que soit le nombre d'analyses.
export const tubeSummary = (items) => {
  const types = [...new Set(items.map((i) => tubeName(i.tube_label)).filter(Boolean))];
  return types.length ? `${types.length} tube${types.length > 1 ? "s" : ""} à prélever : ${types.map((t) => `1 ${t}`).join(", ")}` : "";
};
const recentOf = (recent, name) => Object.entries(recent || {}).find(([k]) => k === nrm(name) || k.startsWith(nrm(name)) || nrm(name).startsWith(k))?.[1];

export const LabColumn = ({ lab, setLab, panels, frequent, recent, enabled }) => {
  const has = (n) => lab.items.some((y) => y.name === n);
  const add = (list) => setLab({ ...lab, items: [...lab.items, ...list.filter((x) => !has(x.name))] });
  const del = (n) => setLab({ ...lab, items: lab.items.filter((x) => x.name !== n) });
  const seen = lab.items.map((i) => [i, recentOf(recent, i.name)]).filter(([, r]) => r);
  const tubes = tubeSummary(lab.items);
  const list = [...frequent, ...lab.items.filter((i) => !frequent.some((f) => f.name === i.name))];
  return (
    <div className={COL} data-testid="rx-col-lab">
      <H sub="Demande au laboratoire" n={lab.items.length && `${lab.items.length} sélectionnée${lab.items.length > 1 ? "s" : ""}`} none="Aucune">Analyses</H>
      {!enabled && <p className="text-[12.5px] text-[#1F5FD1] bg-[#EEF3FC] rounded-lg px-2.5 py-1.5">Laboratoire interne non activé : les analyses seront imprimées pour un labo extérieur.</p>}
      <CatalogSearch kind="lab" suggest={false} placeholder="Rechercher une analyse, ex. « gl »" testId="lab-search" render={(i) => i.family} onPick={(i) => add([i])}
        empty={(q) => <p className="text-[13px] text-[#1F5FD1] px-1 py-2" data-testid="lab-search-empty">Aucun examen ne commence par « {q} ». Contactez le responsable du labo pour l&apos;ajouter.</p>} />
      {seen.map(([i, r]) => <p key={i.name} className="text-[13px] text-[#34506B]" data-testid={`lab-recent-${i.name}`}><span className="rounded-lg px-2 py-0.5 mr-1.5 bg-[#E6F6EC] text-[#166534] font-semibold">Suggestion</span>
        {i.name} déjà faite le {r.date.slice(8, 10)}/{r.date.slice(5, 7)} ({r.value}{r.unit && ` ${r.unit}`}) : refaire ? <button type="button" onClick={() => del(i.name)} className="font-semibold text-[#1F5FD1]" data-testid={`lab-recent-remove-${i.name}`}>Ne pas refaire</button></p>)}
      {panels.length > 0 && <><p className="text-[12.5px] font-semibold text-[#5F7085]">Bilans en un clic</p>
        <div className="flex flex-wrap gap-1.5">{panels.map((p) => <button key={p.id} type="button" onClick={() => add(p.exams.map((name) => ({ name, ...(frequent.find((f) => f.name === name) || {}) })))} className="min-h-[36px] px-3 rounded-full border-[1.5px] border-[#C4D2E4] text-[12.5px] font-semibold text-[#0B3A5C] hover:border-[#1F5FD1]" data-testid={`lab-panel-${p.id}`}>{p.name}</button>)}</div></>}
      {list.length > 0 && <div className="max-h-[264px] overflow-y-auto pr-1 divide-y divide-[#EEF2F6]" data-testid="lab-frequent">{list.map((f) => <label key={f.name} className="flex items-center gap-2.5 min-h-[40px] py-1 text-sm text-[#0B3A5C]">
        <input type="checkbox" className="w-5 h-5 shrink-0" checked={has(f.name)} onChange={() => (has(f.name) ? del(f.name) : add([f]))} data-testid={`lab-freq-${f.name}`} /><span className="flex-1 min-w-0 break-words">{f.name}</span><span className="shrink-0 max-w-[45%] text-right text-[12px] text-[#5F7085]">{f.tube_label}</span></label>)}</div>}
      {tubes && <p className="text-[13px] text-[#34506B] rounded-xl bg-[#F4F8FF] px-3 py-2" data-testid="lab-tubes">{tubes}</p>}
      <div className="flex items-center gap-3"><span className="text-sm font-semibold text-[#0B3A5C]">Priorité</span><div className="flex-1 flex gap-2">{["normale", "urgente"].map((v) => <button key={v} type="button" onClick={() => setLab({ ...lab, priority: v })} className={`flex-1 min-h-[40px] rounded-xl text-[13px] font-semibold border-[1.5px] ${lab.priority === v ? "bg-[#0B3A5C] border-[#0B3A5C] text-white" : "border-[#C4D2E4] text-[#34506B]"}`} data-testid={`lab-priority-${v}`}>{v === "normale" ? "Normale" : "Urgente"}</button>)}</div></div>
      {lab.priority === "urgente" && <Field label="Raison de l'urgence (obligatoire)"><input className={INPUT} value={lab.urgent_reason || ""} onChange={(e) => setLab({ ...lab, urgent_reason: e.target.value })} placeholder="ex. suspicion d'infection grave" data-testid="lab-urgent-reason" /></Field>}
      {lab.clinical_info && <p className="text-[12.5px] text-[#5F7085]" data-testid="lab-clinical-info">Renseignement clinique transmis : {lab.clinical_info}</p>}
      <Field label="Consigne pour le labo (facultatif)"><input className={INPUT} value={lab.note} onChange={(e) => setLab({ ...lab, note: e.target.value })} placeholder="ex. Patient à jeun depuis 22 h" data-testid="lab-note" /></Field>
    </div>
  );
};

const CareItem = ({ c, onChange, onRemove, idx }) => (
  <div className="border border-[#E3E9F0] rounded-xl p-2.5 space-y-2" data-testid={`care-item-${idx}`}>
    <div className="flex items-center gap-2"><p className="flex-1 font-semibold text-[13.5px] text-[#0B3A5C]">{c.name}</p><Remove onClick={onRemove} testId={`care-remove-${idx}`} /></div>
    <div className="grid grid-cols-2 gap-2">{[["product", "Produit"], ["dose", "Dose"], ["route", "Voie"], ["duration", "Durée"]].map(([k, l]) => <input key={k} className={`${INPUT} min-h-[38px]`} placeholder={l} value={c[k] || ""} onChange={(e) => onChange({ ...c, [k]: e.target.value })} data-testid={`care-${k}-${idx}`} />)}</div>
    <input className={`${INPUT} min-h-[38px]`} placeholder="Consignes" value={c.instructions || ""} onChange={(e) => onChange({ ...c, instructions: e.target.value })} data-testid={`care-instr-${idx}`} />
    <div className="flex flex-wrap gap-1">{TIMES.map((t) => { const on = (c.times || []).includes(t); return <button key={t} type="button" onClick={() => onChange({ ...c, times: on ? c.times.filter((x) => x !== t) : [...(c.times || []), t].sort() })} className={`px-2 py-1 rounded-full text-[12px] font-semibold border ${on ? "bg-[#1F5FD1] border-[#1F5FD1] text-white" : "border-[#C4D2E4] text-[#34506B]"}`} data-testid={`care-time-${idx}-${t}`}>{parseInt(t, 10)} h</button>; })}</div>
  </div>
);

export const CareColumn = ({ care, setCare }) => {
  const [adding, setAdding] = useState(false);
  const [free, setFree] = useState("");
  const add = (i) => setCare({ ...care, items: [...care.items, { name: i.name, product: i.product, dose: i.dose, route: i.route, duration: i.duration, times: [], off_list: !!i.off_list }] });
  const set = (idx, v) => setCare({ ...care, items: care.items.map((x, j) => (j === idx ? v : x)) });
  const n = care.items.length;
  return (
    <div className={COL} data-testid="rx-col-care">
      <H sub="Réalisé par les infirmiers" n={n && `${n} soin${n > 1 ? "s" : ""}`} none="Aucun">Protocole de soins</H>
      {care.items.map((c, i) => <CareItem key={i} idx={i} c={c} onChange={(v) => set(i, v)} onRemove={() => setCare({ ...care, items: care.items.filter((_, j) => j !== i) })} />)}
      {adding ? <><CatalogSearch kind="care" placeholder="Rechercher un soin, ex. pansement" testId="care-search" onPick={(i) => { add(i); setAdding(false); }} empty={() => null} />
        <div className="flex gap-2"><input className={INPUT} value={free} onChange={(e) => setFree(e.target.value)} placeholder="Ou saisir un soin libre" data-testid="care-free" />
          <button type="button" disabled={free.trim().length < 2} onClick={() => { add({ name: free.trim(), off_list: true }); setFree(""); setAdding(false); }} className="px-3 rounded-xl bg-[#1F5FD1] text-white text-sm font-semibold disabled:opacity-50" data-testid="care-free-add">Ajouter</button></div></>
        : <button type="button" onClick={() => setAdding(true)} className={ADD} data-testid="care-add">+ Ajouter un soin</button>}
      <p className="text-[12.5px] text-[#5F7085]">L&apos;infirmier reçoit les horaires et confirme chaque prise, avec son nom et l&apos;heure.</p>
    </div>
  );
};

const parseIntakes = (pos) => {
  const t = (pos || "").toLowerCase();
  const n = parseFloat((t.match(/^(\d+(?:[.,]\d+)?)/) || [])[1]?.replace(",", ".")) || 1;
  const f = parseInt((t.match(/(\d+)\s*fois/) || [])[1], 10) || (t.includes("par jour") ? 1 : 0);
  const slots = { 1: ["morning"], 2: ["morning", "evening"], 3: ["morning", "noon", "evening"], 4: ["morning", "noon", "evening", "bedtime"] }[f] || [];
  return { morning: 0, noon: 0, evening: 0, bedtime: 0, ...Object.fromEntries(slots.map((s) => [s, n])) };
};
const SLOTS = [["morning", "Matin"], ["noon", "Midi"], ["evening", "Soir"], ["bedtime", "Coucher"]];

// Même règle que le serveur : mot d'allergie (plus de 4 lettres) dans le nom, ou pénicilline.
export const allergyHit = (d, allergies) => {
  const a = allergies.map(nrm).join(" ");
  const n = nrm(d.name);
  return (d.penicillin && /penicil|amoxi|beta-lact/.test(a)) || a.split(/\s+/).some((w) => w.length > 4 && n.includes(w));
};

export const RxColumn = ({ rx, setRx, enabled, allergies }) => {
  const [adding, setAdding] = useState(false);
  const add = (i) => { setRx({ ...rx, items: [...rx.items, { name: i.name, form: i.form, posology: i.posology, duration: i.duration, quantity: i.quantity, penicillin: !!i.penicillin, off_list: !!i.off_list, intakes: parseIntakes(i.posology) }] }); setAdding(false); };
  const set = (idx, k, v) => setRx({ ...rx, items: rx.items.map((x, j) => (j === idx ? { ...x, [k]: v } : x)) });
  const n = rx.items.length;
  return (
    <div className={COL} data-testid="rx-col-drugs">
      <H sub="Délivrée par la pharmacie" n={n && `${n} médicament${n > 1 ? "s" : ""}`} none="Aucun">Ordonnance</H>
      {rx.items.map((d, i) => <div key={i} className="border border-[#E3E9F0] rounded-xl p-2.5 space-y-2" data-testid={`drug-item-${i}`}>
        <div className="flex items-center gap-2"><p className="flex-1 font-semibold text-[13.5px] text-[#0B3A5C]">{d.name}{d.off_list && <span className="ml-1.5 rounded-full px-2 py-0.5 text-[11px] bg-[#E8EEF9] text-[#1A52B8]">À préciser par la pharmacie</span>}</p>
          <Remove onClick={() => setRx({ ...rx, items: rx.items.filter((_, j) => j !== i) })} testId={`drug-remove-${i}`} /></div>
        {allergyHit(d, allergies) && <p className="rounded-lg bg-[#FDE8E8] px-2.5 py-1.5 text-[13px] font-semibold text-[#B42318]" data-testid={`drug-allergy-${i}`}>Alerte : allergie connue du patient ({allergies.join(", ")})</p>}
        <input className={`${INPUT} min-h-[38px]`} placeholder="Posologie" value={d.posology || ""} onChange={(e) => set(i, "posology", e.target.value)} data-testid={`drug-posology-${i}`} />
        <div className="grid grid-cols-4 gap-1.5" data-testid={`drug-intakes-${i}`}>{SLOTS.map(([k, l]) => <label key={k} className="text-[11.5px] text-[#5F7085] text-center">{l}
          <input type="number" min="0" step="0.5" className={`${INPUT} min-h-[36px] text-center px-1`} value={d.intakes?.[k] ?? 0} onChange={(e) => set(i, "intakes", { ...(d.intakes || {}), [k]: Number(e.target.value) || 0 })} data-testid={`drug-intake-${i}-${k}`} /></label>)}</div>
        <div className="grid grid-cols-2 gap-2"><input className={`${INPUT} min-h-[38px]`} placeholder="Durée" value={d.duration || ""} onChange={(e) => set(i, "duration", e.target.value)} data-testid={`drug-duration-${i}`} />
          <input className={`${INPUT} min-h-[38px]`} placeholder="Quantité" value={d.quantity || ""} onChange={(e) => set(i, "quantity", e.target.value)} data-testid={`drug-qty-${i}`} /></div>
      </div>)}
      {adding ? <CatalogSearch kind="drug" placeholder="Médicament ou usage, ex. fièvre" testId="drug-search" render={(i) => i.form} onPick={add}
        empty={(q) => <button type="button" onClick={() => add({ name: q, off_list: true })} className="w-full text-left px-2.5 py-2 rounded-lg text-[13px] font-semibold text-[#1F5FD1] hover:bg-[#EEF3FC]" data-testid="drug-add-offlist">Ajouter « {q} » comme médicament hors liste</button>} />
        : <button type="button" onClick={() => setAdding(true)} className={ADD} data-testid="drug-add">+ Ajouter un médicament</button>}
      {n > 0 && <p className="text-[12.5px] text-[#5F7085]">La posologie se remplit toute seule, vous pouvez la changer.</p>}
      {n > 0 && <label className="flex items-center gap-2 text-[13.5px] text-[#34506B]">Renouvelable
        <input type="number" min="0" max="12" className={`${INPUT} min-h-[36px] w-16 text-center px-1`} value={rx.renewals ?? 0} onChange={(e) => setRx({ ...rx, renewals: Math.max(0, Math.min(12, Number(e.target.value) || 0)) })} data-testid="drug-renewals" />fois</label>}
      <label className="flex items-center gap-2.5 text-[13.5px] font-semibold text-[#0B3A5C]"><Switch checked={!!(rx.dispense_internal && enabled)} disabled={!enabled} onCheckedChange={(v) => setRx({ ...rx, dispense_internal: v })} data-testid="drug-dispense-internal" />Délivrer à la pharmacie de la clinique</label>
      <p className="text-[12.5px] text-[#5F7085]">{rx.dispense_internal && enabled ? "La pharmacie confirmera les quantités réellement délivrées." : "L'ordonnance sera imprimée et remise au patient."} L&apos;ordonnance signée reste aussi dans l&apos;espace du patient.</p>
    </div>
  );
};
