import { useState } from "react";
import { Trash2, Baby, Mic } from "lucide-react";
import { DrugSearch } from "@/components/rx/DrugSearch";
import { DictationPanel } from "@/components/rx/DictationPanel";
import { SLOTS, UNITS, ROUTES, DURATION_SHORTCUTS, autoQuantity, pediatricInfo, posologyText, unitLabel, boxesLabel, packKind, packName, needsQty } from "@/lib/posology";

const lbl = "text-[15px] font-semibold text-[#0B3A5C] whitespace-nowrap";
const field = "h-11 w-full rounded-xl border border-[#E2E8F0] px-3 text-[15px] bg-white";
const chip = (on) => `min-h-[44px] px-4 rounded-xl border text-[15px] font-medium whitespace-nowrap transition-colors ${on ? "bg-[#1F5FD1] text-white border-[#1F5FD1]" : "border-[#E2E8F0] text-[#0B3A5C] bg-white hover:border-[#1F5FD1]"}`;
const PRISES = [["1 fois (matin)", [1, 0, 0, 0]], ["2 fois (matin, soir)", [1, 0, 1, 0]], ["3 fois (matin, midi, soir)", [1, 1, 1, 0]], ["1 fois (soir)", [0, 0, 1, 0]]];
const WHEN = [["avant", "Avant le repas"], ["pendant", "Pendant le repas"], ["apres", "Après le repas"], ["", "Peu importe"]];
const same = (it, v) => SLOTS.every(({ k }, i) => (Number(it.intakes[k]) || 0) === v[i]);

// Ligne résumée d'un médicament déjà saisi.
export const RxLineSummary = ({ it, idx, onEdit, onRemove }) => (
  <div className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-[14px] border border-[#E2E8F0] bg-white px-4 py-3 mb-3" data-testid={`rx-item-${idx}`}>
    <span className="w-8 h-8 shrink-0 rounded-lg bg-[#E8EEF9] text-[#1F5FD1] font-bold text-sm flex items-center justify-center">{idx + 1}</span>
    <div className="flex-1 min-w-[9rem]" data-testid={`rx-item-summary-${idx}`}>
      <p className="font-semibold text-[15px] text-[#0B3A5C] [overflow-wrap:break-word] [word-break:normal]">{it.name}{it.form ? ` · ${it.form}` : ""}
        {it.off_catalog && <span className="ml-2 text-[11px] font-semibold uppercase bg-[#FFF4DC] text-[#0B3A5C] rounded-full px-2 py-0.5 whitespace-nowrap">Hors base</span>}</p>
      <p className="text-sm text-[#5F7085] [word-break:normal]">{[posologyText(it), it.boxes ? boxesLabel(it.boxes, it) : it.quantity ? `${it.quantity} ${unitLabel(it.unit, it.quantity)}` : ""].filter(Boolean).join(" · ")}</p>
    </div>
    <div className="flex items-center shrink-0 ml-auto">
      <button type="button" onClick={onEdit} className="min-h-[44px] px-3 text-sm font-semibold text-[#1F5FD1] whitespace-nowrap" data-testid={`rx-edit-${idx}`}>Modifier</button>
      <button type="button" aria-label="Supprimer" onClick={onRemove} className="w-11 h-11 flex items-center justify-center rounded-xl hover:bg-[#FDECEA]" data-testid={`rx-remove-${idx}`}><Trash2 className="w-4 h-4 text-[#B42318]" /></button>
    </div>
  </div>
);

const Prises = ({ it, idx, set }) => {
  const [other, setOther] = useState(!!(it.intakes.bedtime || (it.name && !PRISES.some(([, v]) => same(it, v)) && it.dosage !== "Si besoin" && SLOTS.some(({ k }) => it.intakes[k]))));
  const apply = (v) => { setOther(false); set({ intakes: Object.fromEntries(SLOTS.map(({ k }, i) => [k, v[i]])), dosage: it.dosage === "Si besoin" ? "" : it.dosage }); };
  const setIntake = (k, v) => set({ intakes: { ...it.intakes, [k]: v === "" ? 0 : Math.max(0, Number(String(v).replace(",", ".")) || 0) } });
  return (
    <div>
      <p className={lbl}>Combien de prises par jour ?</p>
      <div className="flex flex-wrap gap-2 mt-2" data-testid={`rx-poso-shortcuts-${idx}`}>
        {PRISES.map(([l, v], i) => <button key={l} type="button" onClick={() => apply(v)} className={chip(!other && it.dosage !== "Si besoin" && same(it, v))} data-testid={`rx-prises-${i}-${idx}`}>{l}</button>)}
        <button type="button" onClick={() => { setOther(false); set({ dosage: "Si besoin" }); }} className={chip(it.dosage === "Si besoin")} data-testid={`rx-poso-prn-${idx}`}>Si besoin</button>
        <button type="button" onClick={() => setOther(true)} className={chip(other)} data-testid={`rx-prises-other-${idx}`}>Autre</button>
      </div>
      <div className="grid grid-cols-4 gap-2 mt-3">
        {SLOTS.map(({ k, label }) => (
          <label key={k} className={`rounded-xl border text-center py-2 ${it.intakes[k] ? "bg-[#F4F6F8] border-[#E2E8F0]" : "bg-white border-[#E2E8F0]"}`}>
            <span className="block text-sm text-[#5B6B7A]">{label}</span>
            {other ? <input type="text" inputMode="decimal" value={it.intakes[k] ? String(it.intakes[k]).replace(".", ",") : ""} onChange={(e) => setIntake(k, e.target.value)}
              className="w-14 h-10 mx-auto block text-center font-heading font-bold text-lg text-[#0B3A5C] border border-[#E2E8F0] rounded-lg" data-testid={`rx-intake-${k}-${idx}`} />
              : <span className="block font-heading font-bold text-lg text-[#0B3A5C]" data-testid={`rx-intake-${k}-${idx}`}>{it.intakes[k] ? String(it.intakes[k]).replace(".", ",") : "0"}</span>}
          </label>
        ))}
      </div>
    </div>
  );
};

const Duration = ({ it, idx, set }) => {
  const [other, setOther] = useState(it.duration_days && !DURATION_SHORTCUTS.includes(it.duration_days));
  return (
    <div>
      <p className={lbl}>Pendant combien de jours ?</p>
      <div className="flex flex-wrap gap-2 mt-2">
        {DURATION_SHORTCUTS.filter((d) => d < 30).map((d) => <button key={d} type="button" onClick={() => { setOther(false); set({ duration_days: d }); }} className={chip(!other && it.duration_days === d)} data-testid={`rx-duration-${d}-${idx}`}>{d} j</button>)}
        <button type="button" onClick={() => setOther(true)} className={chip(other)} data-testid={`rx-duration-other-${idx}`}>Autre</button>
        {other && <input type="text" inputMode="numeric" autoFocus className={`${field} w-28`} placeholder="jours" value={it.duration_days ?? ""}
          onChange={(e) => set({ duration_days: e.target.value === "" ? null : Math.max(0, parseInt(e.target.value, 10) || 0) })} data-testid={`rx-duration-${idx}`} />}
      </div>
    </div>
  );
};

const Quantity = ({ it, idx, set }) => {
  const [edit, setEdit] = useState(false);
  const need = it.quantity ?? autoQuantity(it);
  const unit = unitLabel(it.unit, need || 2);
  const ask = needsQty(it);
  return (
    <div className={`rounded-xl px-4 py-3 text-sm text-[#0B3A5C] ${ask ? "bg-[#FFF4DC] border border-[#F2A516]" : "bg-[#E8EEF9]"}`} data-testid={`rx-quantity-box-${idx}`}>
      <div className="flex flex-wrap items-center gap-2">
        <p className="flex-1" data-testid={`rx-quantity-text-${idx}`}>Quantité à délivrer : {it.boxes
          ? <><strong>{boxesLabel(it.boxes, it)}</strong>{it.box_size && packKind(it) === "boite" ? ` (boîte de ${it.box_size}${need ? ` · ${need} ${unit} nécessaires` : ""})` : need && packKind(it) !== "sachet" ? ` (${need} ${unit})` : ""}</>
          : ask ? <strong data-testid={`rx-quantity-ask-${idx}`}>calcul impossible : indiquez le nombre de {packName(it, 2)}{need ? ` (${need} ${unit} nécessaires)` : ""}</strong>
          : need ? <strong>{need} {unit}</strong> : "choisissez les prises et la durée"}</p>
        <button type="button" onClick={() => setEdit(!edit)} className="min-h-[44px] font-semibold text-[#1F5FD1] underline" data-testid={`rx-quantity-edit-${idx}`}>Modifier</button>
      </div>
      {(edit || ask) && <div className="grid grid-cols-2 gap-2 mt-2">
        {!ask && <label><span className="text-xs">{`${unitLabel(it.unit, 2) || "Unités"} par ${packName(it).replace(/^boîte$/, "boîte")}`}</span><input type="text" inputMode="numeric" className={field} value={it.box_size ?? ""} onChange={(e) => set({ box_size: parseInt(e.target.value, 10) || null, boxes_edited: false })} data-testid={`rx-box-size-${idx}`} /></label>}
        <label><span className="text-xs">{`Nombre de ${packName(it, 2)}`}</span><input type="text" inputMode="numeric" className={field} value={it.boxes ?? ""} onChange={(e) => set({ boxes: parseInt(e.target.value, 10) || null, boxes_edited: true })} data-testid={`rx-boxes-${idx}`} /></label>
      </div>}
    </div>
  );
};

// Formulaire en questions pour le médicament en cours de saisie.
export const RxLine = ({ it, idx, onChange, onRemove, onDone, catalog, catalogRef, favorites, onToggleFav, weight, isChild }) => {
  const [dictate, setDictate] = useState(false);
  const set = (patch) => onChange(patch);
  const ped = isChild ? pediatricInfo(it, catalogRef, weight) : null;
  return (
    <div className="border-2 border-[#1F5FD1] rounded-[14px] p-4 sm:p-5 mb-3 space-y-5 bg-white" data-testid={`rx-item-${idx}`}>
      <div className="flex items-center gap-3">
        <span className="w-8 h-8 rounded-lg bg-[#1F5FD1] text-white font-bold text-sm flex items-center justify-center">{idx + 1}</span>
        <p className="font-heading font-bold text-[#0B3A5C] flex-1">{it.name ? it.name : "Nouveau médicament"}</p>
        <button type="button" aria-label="Supprimer" onClick={onRemove} className="w-11 h-11 flex items-center justify-center rounded-xl hover:bg-[#FDECEA]" data-testid={`rx-remove-${idx}`}><Trash2 className="w-4 h-4 text-[#B42318]" /></button>
      </div>
      <div className="grid grid-cols-[minmax(0,1fr)] sm:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_minmax(0,1fr)] gap-3">{/* 50 % / 25 % / 25 % */}
        <div><p className={lbl}>Médicament et dosage</p>
          {it.name ? <div className="flex items-center gap-2 mt-1"><input className={`${field} border-[#1F5FD1]`} value={it.name} onChange={(e) => set({ name: e.target.value })} data-testid={`rx-item-name-${idx}`} />
            <button type="button" className="text-sm text-[#1F5FD1] underline min-h-[44px]" onClick={() => set({ name: "", drug_id: null, dci: "", form: "", strength: "", presentation: "", box_size: null, boxes: null, off_catalog: false })} data-testid={`rx-change-drug-${idx}`}>Changer</button></div>
            : <div className="mt-1"><DrugSearch catalog={catalog} favorites={favorites} onToggleFav={onToggleFav} onPick={set} idx={idx} /></div>}
          {it.presentation && <p className="text-xs text-[#5B6B7A] mt-1" data-testid={`rx-presentation-${idx}`}>{it.presentation}</p>}
        </div>
        <label><span className={lbl}>Forme</span>
          <select className={`${field} mt-1`} value={it.unit} onChange={(e) => set({ unit: e.target.value })} data-testid={`rx-unit-${idx}`}>{UNITS.map((u) => <option key={u} value={u}>{u[0].toUpperCase() + u.slice(1)}</option>)}</select></label>
        <label><span className={lbl}>Voie</span>
          <select className={`${field} mt-1`} value={it.route || ""} onChange={(e) => set({ route: e.target.value })} data-testid={`rx-route-${idx}`}>
            <option value="">Choisir</option>{[...ROUTES, ...(it.route && !ROUTES.includes(it.route) ? [it.route] : [])].map((r) => <option key={r} value={r}>{r[0].toUpperCase() + r.slice(1)}</option>)}</select></label>
      </div>
      <Prises it={it} idx={idx} set={set} />
      <div className="grid lg:grid-cols-2 gap-5">
        <Duration it={it} idx={idx} set={set} />
        <div><p className={lbl}>Quand ?</p>
          <div className="flex flex-wrap gap-2 mt-2">{WHEN.map(([v, l]) => <button key={v || "none"} type="button" onClick={() => set({ meal: v })} className={chip(it.meal === v)} data-testid={`rx-meal-${v || "none"}-${idx}`}>{l}</button>)}</div></div>
      </div>
      <Quantity it={it} idx={idx} set={set} />
      {isChild && (
        <div className="rounded-xl bg-[#EEF3FD] text-[#0B3A5C] text-sm p-2.5 flex gap-2" data-testid={`rx-pediatric-${idx}`}>
          <Baby className="w-4 h-4 shrink-0" />
          <div><p>Poids du patient : {weight ? `${weight} kg` : "non renseigné dans le dossier"}</p>
            {ped && <p>Information base{ped.source ? ` (${ped.source})` : ""} : {ped.ref} mg/kg/j → {ped.refDay} mg/j.{ped.day !== null ? ` Prescrit : ${ped.day} mg/j (écart ${ped.gap > 0 ? "+" : ""}${ped.gap} %).` : ""} Décision du médecin.</p>}</div>
        </div>
      )}
      <label className="block"><span className={lbl}>Consignes particulières</span>
        <input className={`${field} mt-1`} value={it.instructions} onChange={(e) => set({ instructions: e.target.value })} placeholder="Ex. éviter avec le lait" data-testid={`rx-instructions-${idx}`} /></label>
      <label className="flex items-center gap-2 min-h-[44px] text-sm text-[#0B3A5C]">
        <input type="checkbox" className="w-5 h-5 accent-[#1F5FD1]" checked={it.non_substitutable} onChange={(e) => set({ non_substitutable: e.target.checked })} data-testid={`rx-nonsubst-${idx}`} />Non substituable</label>
      <div className="flex flex-wrap gap-2">
        <button type="button" onClick={() => setDictate(true)} className="inline-flex items-center gap-1.5 min-h-[48px] px-5 rounded-xl border border-[#E2E8F0] text-[#0B3A5C] font-semibold" data-testid={`rx-dictate-${idx}`}><Mic className="w-4 h-4" />Dicter la posologie</button>
        {onDone && <button type="button" onClick={onDone} disabled={!it.name} className="flex-1 min-h-[48px] px-5 rounded-xl bg-[#1F5FD1] text-white font-semibold disabled:opacity-50" data-testid={`rx-line-done-${idx}`}>Ajouter à l&apos;ordonnance</button>}
      </div>
      <DictationPanel open={dictate} onClose={() => setDictate(false)} line={it} catalog={catalog} title={`${idx + 1}. ${it.name || "Nouveau médicament"}`} onApply={set} />
    </div>
  );
};
