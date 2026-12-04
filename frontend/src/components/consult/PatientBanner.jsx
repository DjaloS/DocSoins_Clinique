import { useState } from "react";
import { Baby, HeartPulse, Pencil, Save, Check, ChevronDown } from "lucide-react";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { ageYears, weightKg } from "@/lib/posology";
import { titleName } from "@/lib/format";
import { DateInputFR } from "@/components/DateInputFR";

export const STEPS = [["1", "Résumé"], ["2", "Constantes"], ["3", "Motif"], ["4", "Diagnostic"], ["5", "Ordonnance"], ["6", "Contrôle"], ["7", "Compte rendu"], ["8", "Encaissement"]];

const lbl = "text-sm text-[#0B3A5C]";

export const SummaryEdit = ({ record, set, onSave, onSex }) => (
  <div className="space-y-3 pt-3 mt-3 border-t border-[#E2E8F0]" data-testid="consult-summary-edit">
    {onSex && <div><Label className={lbl}>Sexe</Label><div className="flex gap-2">{[["F", "Femme"], ["M", "Homme"]].map(([v, l]) => (
      <button key={v} type="button" onClick={() => onSex(v)} className={`min-h-[44px] px-4 rounded-xl border text-sm font-medium ${record.sex === v ? "bg-[#1F5FD1] text-white border-[#1F5FD1]" : "border-[#E2E8F0] text-[#0B3A5C]"}`} data-testid={`dmp-sex-${v}`}>{l}</button>))}</div></div>}
    <div><Label className={lbl}>Groupe sanguin</Label><Input className="h-11" value={record.blood_type || ""} onChange={(e) => set({ blood_type: e.target.value })} placeholder="O+" data-testid="dmp-blood-input" /></div>
    <div><Label className={lbl}>Allergies (séparées par ,)</Label><Input className="h-11" value={(record.allergies || []).join(", ")} onChange={(e) => set({ allergies: e.target.value.split(",").map((s) => s.trim()).filter(Boolean) })} data-testid="dmp-allergies-input" /></div>
    <div><Label className={lbl}>Antécédents</Label><Textarea rows={2} value={record.antecedents || ""} onChange={(e) => set({ antecedents: e.target.value })} data-testid="dmp-antecedents-input" /></div>
    <div><Label className={lbl}>Traitements en cours</Label><Textarea rows={2} value={record.treatments || ""} onChange={(e) => set({ treatments: e.target.value })} data-testid="dmp-treatments-input" /></div>
    <div className="flex flex-wrap gap-x-4 items-end" data-testid="dmp-pregnancy-block">
      <label className="flex items-center gap-2 min-h-[44px] text-sm"><input type="checkbox" className="w-5 h-5 accent-[#1F5FD1]" checked={!!record.pregnant} onChange={(e) => set({ pregnant: e.target.checked })} data-testid="dmp-pregnant" />Grossesse en cours</label>
      {record.pregnant && <div><Label className={lbl}>Date prévue d&apos;accouchement</Label><DateInputFR className="h-11 w-full rounded-md border border-input px-3 text-sm" value={record.due_date || ""} onChange={(v) => set({ due_date: v || null })} testId="dmp-due-date" /></div>}
      <label className="flex items-center gap-2 min-h-[44px] text-sm"><input type="checkbox" className="w-5 h-5 accent-[#1F5FD1]" checked={!!record.breastfeeding} onChange={(e) => set({ breastfeeding: e.target.checked })} data-testid="dmp-breastfeeding" />Allaitement</label>
    </div>
    <button type="button" onClick={onSave} className="inline-flex items-center gap-1.5 px-3 min-h-[44px] rounded-xl bg-[#1F5FD1] text-white text-sm" data-testid="dmp-save-btn"><Save className="w-4 h-4" />Enregistrer le résumé (chiffré)</button>
  </div>
);

const Flags = ({ record, age }) => {
  const chip = "inline-flex items-center gap-1 text-xs rounded-full px-2 py-0.5";
  return (
    <div className="flex flex-wrap gap-1.5">
      {age !== null && age < 15 && <span className={`${chip} bg-[#EEF3FD] text-[#0B3A5C]`}><Baby className="w-3 h-3" />Enfant</span>}
      {record.pregnant && <span className={`${chip} bg-[#FDECF3] text-[#A0265A]`} data-testid="consult-pregnant"><HeartPulse className="w-3 h-3" />Enceinte{record.due_date ? ` · terme ${record.due_date}` : ""}</span>}
      {record.breastfeeding && <span className={`${chip} bg-[#FDECF3] text-[#A0265A]`}>Allaitement</span>}
      {record.offline && <span className={`${chip} bg-[#FFF4DB] text-[#0B3A5C]`}>Hors ligne</span>}
    </div>
  );
};

// Carte du patient : complète sur ordinateur (colonne gauche), repliée en bandeau compact sur mobile.
export const PatientCard = ({ record, set, onSave }) => {
  const [edit, setEdit] = useState(false);
  const [more, setMore] = useState(false);
  const age = ageYears(record.patient_birth_date);
  const w = weightKg(record);
  const details = (
    <div className="space-y-1.5 text-sm">
      <p className="text-[#0B3A5C]" data-testid="consult-antecedents"><span className="text-[#5B6B7A]">Antécédents : </span>{record.antecedents || "Aucun"}</p>
      <p className="text-[#0B3A5C]" data-testid="consult-treatments"><span className="text-[#5B6B7A]">Traitements en cours : </span>{record.treatments || "Aucun"}</p>
      <p className="text-[#0B3A5C]"><span className="text-[#5B6B7A]">Grossesse / allaitement : </span>{record.pregnant ? "grossesse en cours" : "non"}{record.breastfeeding ? " · allaitement" : ""}</p>
    </div>
  );
  return (
    <div className="bg-white border border-[#E2E8F0] rounded-2xl p-4" data-testid="consult-banner">
      <div className="flex items-start gap-2">
        <div className="flex-1 min-w-0 space-y-1">
          <p className="font-semibold text-[#0B3A5C] text-base break-words" data-testid="dmp-patient-name">{titleName(record.patient_name) || "Patient"}</p>
          <p className="text-sm text-[#5B6B7A]" data-testid="consult-age-weight">{age !== null ? `${age} an${age > 1 ? "s" : ""}` : "âge ?"} · {w ? `${w} kg` : "poids ?"}</p>
          <p className={`text-sm ${record.allergies?.length ? "text-[#B42318] font-medium" : "text-[#5B6B7A]"}`} data-testid="consult-allergies">Allergies : {record.allergies?.length ? record.allergies.join(", ") : "aucune connue"}</p>
        </div>
        <button type="button" onClick={() => setEdit(!edit)} aria-label="Modifier le résumé" className="w-11 h-11 shrink-0 rounded-xl border border-[#E2E8F0] bg-white flex items-center justify-center" data-testid="consult-edit-summary"><Pencil className="w-4 h-4 text-[#1F5FD1]" /></button>
      </div>
      <div className="mt-2"><Flags record={record} age={age} /></div>
      <div className="hidden lg:block mt-3">{details}</div>
      <div className="lg:hidden">
        <button type="button" onClick={() => setMore(!more)} className="mt-1 inline-flex items-center gap-1 text-sm text-[#1F5FD1] min-h-[44px]" data-testid="consult-banner-more">
          <ChevronDown className={`w-4 h-4 transition-transform ${more ? "rotate-180" : ""}`} />{more ? "Masquer" : "Antécédents, traitements…"}
        </button>
        {more && details}
      </div>
      {edit && <SummaryEdit record={record} set={set} onSave={onSave} />}
    </div>
  );
};

const Dot = ({ n, done, active }) => (done
  ? <span className="inline-flex w-7 h-7 rounded-full bg-[#1F5FD1] text-white items-center justify-center shrink-0" data-testid={`consult-step-done-${n}`}><Check className="w-4 h-4" strokeWidth={3} /></span>
  : <span className={`inline-flex w-7 h-7 rounded-full text-sm font-semibold items-center justify-center shrink-0 ${active ? "bg-[#1F5FD1] text-white" : "bg-[#EEF1F4] text-[#0B3A5C]"}`}>{n}</span>);

// Liste verticale des étapes (ordinateur).
export const StepNav = ({ active, done, onGo }) => (
  <nav className="bg-white border border-[#E2E8F0] rounded-2xl p-2" data-testid="consult-steps">
    {STEPS.map(([n, l]) => (
      <button key={n} type="button" onClick={() => onGo(n)} className={`w-full flex items-center gap-3 px-2 min-h-[48px] rounded-xl text-left text-sm ${active === n ? "bg-[#EEF3FD] font-semibold text-[#0B3A5C]" : "text-[#0B3A5C] hover:bg-[#F4F6F8]"}`} data-testid={`consult-step-link-${n}`}>
        <Dot n={n} done={done[n]} active={active === n} />{l}
      </button>
    ))}
  </nav>
);

// Une étape : en-tête cliquable sur mobile (une seule ouverte à la fois), contenu affiché si active.
export const Step = ({ n, title, active, done, onOpen, children }) => (
  <section id={`consult-step-${n}`} className={`scroll-mt-24 bg-white rounded-2xl border border-[#E2E8F0] ${active ? "" : "lg:hidden"}`} data-testid={`consult-step-${n}`}>
    <button type="button" onClick={() => onOpen(n)} className="lg:hidden w-full flex items-center gap-3 p-4 min-h-[56px] text-left" data-testid={`consult-step-toggle-${n}`} aria-expanded={active}>
      <Dot n={n} done={done} active={active} /><span className="flex-1 font-heading font-semibold text-[#0B3A5C]">{title}</span>
      <ChevronDown className={`w-5 h-5 text-[#5B6B7A] transition-transform ${active ? "rotate-180" : ""}`} />
    </button>
    <h3 className="hidden lg:flex items-center gap-3 font-heading font-semibold text-lg text-[#0B3A5C] px-5 pt-5"><Dot n={n} done={done} active />{title}</h3>
    <div className={`${active ? "" : "hidden"} px-4 pb-5 lg:px-5 lg:pt-4`}>{children}</div>
  </section>
);
