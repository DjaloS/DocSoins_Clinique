import { toast } from "sonner";
import { DrugSearch } from "@/components/rx/DrugSearch";
import { SLOTS, FORMS, DURATION_SHORTCUTS, autoQuantity, autoBoxes, qtyLabel, needHint, packKind, packName } from "@/lib/posology";
import { pill, btnPri, inp, Lbl } from "@/components/consult/ConsultLayout";

const PRESETS = [["1 fois le matin", [1, 0, 0, 0]], ["1 fois le soir", [0, 0, 1, 0]], ["2 fois", [1, 0, 1, 0]], ["3 fois", [1, 1, 1, 0]]];
const WHEN = [["avant", "Avant le repas"], ["pendant", "Pendant le repas"], ["apres", "Après le repas"], ["", "Peu importe"]];
const same = (it, v) => it.dosage !== "Si besoin" && SLOTS.every(({ k }, i) => (Number(it.intakes[k]) || 0) === v[i]);
const RESET_KEYS = ["intakes", "duration_days", "dosage", "unit", "drug_id"];

// Recalcul de la quantité : les boîtes suivent les prises et la durée, sauf si le médecin les a ajustées.
export const updLine = (cur, patch) => {
  const m = { ...cur, ...patch };
  if (RESET_KEYS.some((k) => k in patch) && !("boxes" in patch)) m.boxes_edited = false;
  m.quantity = autoQuantity(m);
  if (!m.boxes_edited) m.boxes = autoBoxes(m);
  return m;
};

const Counter = ({ label, n, onDec, onInc, k }) => (
  <div className={`rounded-[14px] border-[1.5px] p-2.5 text-center ${n ? "border-[#7FA6F0] bg-[#EEF3FD]" : "border-[#E3E9F0] bg-white"}`} data-testid={`rx-moment-${k}`}>
    <p className="text-[12.5px] font-medium text-[#5B6E85]">{label}</p>
    <div className="flex items-center justify-between gap-1.5 mt-1.5">
      <button type="button" onClick={onDec} aria-label={`Moins ${label}`} className="w-10 h-10 rounded-full border-[1.5px] border-[#C4D2E4] bg-white text-xl leading-none shrink-0" data-testid={`rx-dec-${k}`}>−</button>
      <b className={`text-[22px] ${n ? "text-[#1F5FD1]" : "text-[#9AA9BC]"}`} data-testid={`rx-count-${k}`}>{String(n || 0).replace(".", ",")}</b>
      <button type="button" onClick={onInc} aria-label={`Plus ${label}`} className="w-10 h-10 rounded-full bg-[#1F5FD1] text-white text-xl leading-none shrink-0" data-testid={`rx-inc-${k}`}>+</button>
    </div>
  </div>
);

const Quantity = ({ cur, set }) => {
  const kind = packKind(cur);
  const boxes = cur.boxes || 0;
  const step = (d) => set({ boxes: Math.max(1, boxes + d), boxes_edited: true });
  return (
    <div className="bg-[#F4F8FF] rounded-xl px-3.5 py-3 text-sm flex flex-wrap items-center gap-3" data-testid="rx-quantity-box">
      <div className="flex-[1_1_220px]">
        <p className="text-[13px] text-[#5B6E85]">Quantité à délivrer</p>
        <b className="text-[17px]" data-testid="rx-quantity-text">{qtyLabel(cur) || "Choisissez les prises et la durée"}</b>
        <p className="text-[13px] text-[#5B6E85]" data-testid="rx-quantity-help">{needHint(cur) || (cur.boxes_edited ? "Quantité modifiée par vous" : "")}</p>
      </div>
      <div className="flex items-center gap-2">
        <span className="text-[13px] text-[#5B6E85] capitalize">{packName(cur, 2)}</span>
        <button type="button" onClick={() => step(-1)} aria-label="Une boîte de moins" className="w-9 h-9 rounded-full border-[1.5px] border-[#C4D2E4] bg-white text-lg" data-testid="rx-box-dec">−</button>
        <b className="text-lg min-w-[18px] text-center" data-testid="rx-box-count">{boxes || "–"}</b>
        <button type="button" onClick={() => step(1)} aria-label="Une boîte de plus" className="w-9 h-9 rounded-full border-[1.5px] border-[#C4D2E4] bg-white text-lg" data-testid="rx-box-inc">+</button>
      </div>
    </div>
  );
};

// Bloc « Ajouter un médicament ».
export const MedBuilder = ({ cur, setCur, catalog, favorites, onToggleFav, onAdd }) => {
  const set = (p) => setCur((c) => updLine(c, p));
  const forms = FORMS.some(([v]) => v === cur.unit) || cur.unit === "UI" || !cur.unit ? FORMS : [...FORMS, [cur.unit, cur.unit[0].toUpperCase() + cur.unit.slice(1)]];
  const bump = (k, d) => set({ intakes: { ...cur.intakes, [k]: Math.max(0, (Number(cur.intakes[k]) || 0) + d) }, dosage: cur.dosage === "Si besoin" ? "" : cur.dosage });
  return (
    <div className="border-[1.5px] border-[#C9D9F5] rounded-2xl p-4 flex flex-col gap-3.5" data-testid="rx-builder">
      <p className="font-semibold">Ajouter un médicament</p>
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
        <div className="sm:col-span-2"><Lbl className="!mb-1.5">Médicament et dosage</Lbl>
          {cur.name ? <div className="flex items-center gap-2"><input className={inp} value={cur.name} onChange={(e) => set({ name: e.target.value })} data-testid="rx-item-name" />
            <button type="button" className="text-sm font-semibold text-[#1F5FD1] min-h-[44px]" onClick={() => setCur((c) => ({ ...c, name: "", drug_id: null, dci: "", form: "", strength: "", presentation: "", box_size: null, boxes: null, off_catalog: false }))} data-testid="rx-change-drug">Changer</button></div>
            : <DrugSearch catalog={catalog} favorites={favorites} onToggleFav={onToggleFav} onPick={(p) => set({ ...p, unit: p.unit && p.unit !== "UI" ? p.unit : cur.unit })} idx={0} />}
        </div>
        <label className="text-[13px] font-semibold">Forme
          <select className={`${inp} mt-1.5`} value={cur.unit === "UI" ? "comprimé" : cur.unit} onChange={(e) => set({ unit: e.target.value })} data-testid="rx-form">{forms.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></label>
      </div>
      <div><Lbl>Prises par jour</Lbl>
        <div className="flex flex-wrap gap-2">
          {PRESETS.map(([l, v], i) => <button key={l} type="button" onClick={() => set({ intakes: Object.fromEntries(SLOTS.map(({ k }, j) => [k, v[j]])), dosage: "" })} className={pill(same(cur, v))} data-testid={`rx-preset-${i}`}>{l}</button>)}
          <button type="button" onClick={() => set({ intakes: { morning: 0, noon: 0, evening: 0, bedtime: 0 }, dosage: "Si besoin" })} className={pill(cur.dosage === "Si besoin")} data-testid="rx-preset-prn">Si besoin</button>
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 mt-2.5">
          {SLOTS.map(({ k, label }) => <Counter key={k} k={k} label={label} n={cur.intakes[k]} onDec={() => bump(k, -1)} onInc={() => bump(k, 1)} />)}
        </div>
      </div>
      <div className="flex flex-wrap gap-[18px]">
        <div><Lbl>Durée</Lbl><div className="flex flex-wrap gap-2">{DURATION_SHORTCUTS.map((d) => <button key={d} type="button" onClick={() => set({ duration_days: d })} className={pill(cur.duration_days === d)} data-testid={`rx-duration-${d}`}>{d} jours</button>)}</div></div>
        <div><Lbl>Quand</Lbl><div className="flex flex-wrap gap-2">{WHEN.map(([v, l]) => <button key={v || "none"} type="button" onClick={() => set({ meal: v })} className={pill(cur.meal === v)} data-testid={`rx-meal-${v || "none"}`}>{l}</button>)}</div></div>
      </div>
      <Quantity cur={cur} set={set} />
      <div className="flex flex-wrap gap-2.5 items-center">
        <label className="flex items-center gap-2 text-[13.5px] min-h-[40px]"><input type="checkbox" className="w-4 h-4 accent-[#1F5FD1]" checked={cur.non_substitutable} onChange={(e) => set({ non_substitutable: e.target.checked })} data-testid="rx-nonsubst" />Non substituable</label>
        <span className="ml-auto" title={cur.name ? undefined : "Choisissez un médicament et les prises"} onClick={() => { if (!cur.name) toast.info("Choisissez un médicament et les prises"); }} data-testid="rx-add-wrap">
          <button type="button" onClick={onAdd} disabled={!cur.name} className={`${btnPri} disabled:pointer-events-none`} data-testid="rx-add-btn">Ajouter à l&apos;ordonnance</button></span>
      </div>
    </div>
  );
};
