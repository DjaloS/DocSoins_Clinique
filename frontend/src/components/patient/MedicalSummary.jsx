import { useState } from "react";
import { X } from "lucide-react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import { Dialog, DialogContent, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { FieldMic } from "@/components/consult/StepMic";

export const card = "bg-white border border-[#E3E9F0] rounded-2xl shadow-[0_1px_2px_rgba(11,58,92,.04),0_6px_18px_rgba(11,58,92,.04)]";
const BLOOD = ["Inconnu", "O+", "O-", "A+", "A-", "B+", "B-", "AB+", "AB-"];
const inp = "w-full min-h-[44px] rounded-xl border-[1.5px] border-[#C4D2E4] bg-white px-3 text-sm focus:outline-none focus:border-[#1F5FD1]";
const Lbl = ({ children }) => <p className="text-[13px] font-semibold mb-1.5">{children}</p>;
export const Line = ({ k, children }) => <div className="flex items-start justify-between gap-3 py-2.5 border-t border-[#EEF2F6] first:border-t-0 text-sm"><span className="text-[#5B6E85]">{k}</span><span className="font-semibold text-right">{children}</span></div>;
export const AllergyChip = ({ a, onRemove }) => <span className="inline-flex items-center gap-1 rounded-full bg-[#FFF4DC] text-[#6E5110] shadow-[inset_0_0_0_1px_#F2C86A] text-[12.5px] font-semibold px-2.5 py-1">{a}{onRemove && <button type="button" onClick={onRemove} aria-label={`Retirer ${a}`} data-testid={`allergy-remove-${a}`}><X className="w-3.5 h-3.5" /></button>}</span>;

// Fenêtre « Modifier le résumé médical » (panneau du bas sur téléphone). Rien ne change sans « Enregistrer ».
const EditDialog = ({ open, onOpenChange, record, sex, patientId, onSaved }) => {
  const [f, setF] = useState(null);
  const [add, setAdd] = useState("");
  const [busy, setBusy] = useState(false);
  const init = () => setF({ sex, blood_type: record.blood_type || "Inconnu", allergies: [...(record.allergies || [])], no_known_allergy: !!record.no_known_allergy,
    antecedents: record.antecedents || "", treatments: record.treatments || "", pregnant: !!record.pregnant, breastfeeding: !!record.breastfeeding });
  if (open && !f) init();
  const set = (k, v) => setF((x) => ({ ...x, [k]: v }));
  const close = (o) => { if (!o) { setF(null); setAdd(""); } onOpenChange(o); };
  const addAllergy = () => { const a = add.trim(); if (a && !f.allergies.includes(a)) setF((x) => ({ ...x, allergies: [...x.allergies, a], no_known_allergy: false })); setAdd(""); };
  const save = async () => {
    setBusy(true);
    try {
      if (f.sex && f.sex !== sex) await api.patch(`/patients/${patientId}/sex`, { sex: f.sex });
      const fem = f.sex === "F";
      await api.put("/records", { patient_id: patientId, allergies: f.allergies, no_known_allergy: f.no_known_allergy && !f.allergies.length, antecedents: f.antecedents,
        treatments: f.treatments, blood_type: f.blood_type === "Inconnu" ? null : f.blood_type, vitals: record.vitals || {}, pregnant: fem && f.pregnant,
        due_date: fem && f.pregnant ? record.due_date : null, breastfeeding: fem && f.breastfeeding });
      toast.success("Résumé médical enregistré");
      close(false); onSaved();
    } catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); } finally { setBusy(false); }
  };
  return (
    <Dialog open={open} onOpenChange={close}>
      <DialogContent className="max-w-[520px] w-full max-h-[92vh] overflow-y-auto rounded-[20px] p-[22px] gap-3.5 text-[#0B3A5C] [&>button]:hidden max-md:top-auto max-md:bottom-0 max-md:translate-y-0 max-md:rounded-b-none max-md:data-[state=open]:slide-in-from-bottom" data-testid="summary-edit-dialog">
        <div className="flex items-center"><DialogTitle className="text-[19px] font-semibold">Modifier le résumé médical</DialogTitle>
          <button type="button" onClick={() => close(false)} className="ml-auto text-sm font-semibold text-[#5B6E85] min-h-[36px]" data-testid="summary-edit-close">Fermer</button></div>
        <DialogDescription className="sr-only">Sexe, groupe sanguin, allergies, antécédents et traitement</DialogDescription>
        {f && <>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
            <div><Lbl>Sexe</Lbl><div className="flex bg-[#E8EEF9] rounded-xl p-1">{[["F", "Femme"], ["M", "Homme"]].map(([k, l]) => <button key={k} type="button" onClick={() => set("sex", k)} className={`flex-1 min-h-[36px] rounded-full text-[13.5px] font-semibold ${f.sex === k ? "bg-[#0B3A5C] text-white" : "bg-white"}`} data-testid={`summary-sex-${k}`}>{l}</button>)}</div></div>
            <div><Lbl>Groupe sanguin</Lbl><select value={f.blood_type} onChange={(e) => set("blood_type", e.target.value)} className={inp} data-testid="summary-blood">{BLOOD.map((b) => <option key={b}>{b}</option>)}</select></div>
          </div>
          <div><Lbl>Allergies</Lbl>
            {f.allergies.length > 0 && <div className="flex flex-wrap gap-1.5 mb-2">{f.allergies.map((a) => <AllergyChip key={a} a={a} onRemove={() => set("allergies", f.allergies.filter((x) => x !== a))} />)}</div>}
            <div className="flex gap-2"><div className="relative flex-1"><input value={add} onChange={(e) => setAdd(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); addAllergy(); } }} placeholder="Ajouter une allergie" className={`${inp} pr-11`} data-testid="summary-allergy-input" />
              <FieldMic testId="summary-allergy-mic" onText={(t) => setAdd(t)} /></div>
              <button type="button" onClick={addAllergy} className="min-h-[44px] px-4 rounded-xl border-[1.5px] border-[#C4D2E4] bg-white text-sm font-semibold" data-testid="summary-allergy-add">Ajouter</button></div>
            <label className="flex items-center gap-2 mt-2 text-sm min-h-[36px]"><input type="checkbox" checked={f.no_known_allergy} disabled={f.allergies.length > 0} onChange={(e) => set("no_known_allergy", e.target.checked)} className="w-4 h-4 accent-[#1F5FD1]" data-testid="summary-no-allergy" />Aucune allergie connue</label>
          </div>
          <div><Lbl>Antécédents</Lbl><div className="relative"><input value={f.antecedents} onChange={(e) => set("antecedents", e.target.value)} className={`${inp} pr-11`} data-testid="summary-antecedents" />
            <FieldMic testId="summary-antecedents-mic" onText={(t) => set("antecedents", f.antecedents ? `${f.antecedents}, ${t}` : t)} /></div></div>
          <div><Lbl>Traitement en cours</Lbl><div className="relative"><input value={f.treatments} onChange={(e) => set("treatments", e.target.value)} className={`${inp} pr-11`} data-testid="summary-treatments" />
            <FieldMic testId="summary-treatments-mic" onText={(t) => set("treatments", f.treatments ? `${f.treatments}, ${t}` : t)} /></div></div>
          {f.sex === "F" && <div className="flex flex-wrap gap-4 text-sm">
            <label className="flex items-center gap-2 min-h-[36px]"><input type="checkbox" checked={f.pregnant} onChange={(e) => set("pregnant", e.target.checked)} className="w-4 h-4 accent-[#1F5FD1]" data-testid="summary-pregnant" />Grossesse en cours</label>
            <label className="flex items-center gap-2 min-h-[36px]"><input type="checkbox" checked={f.breastfeeding} onChange={(e) => set("breastfeeding", e.target.checked)} className="w-4 h-4 accent-[#1F5FD1]" data-testid="summary-breastfeeding" />Allaitement</label></div>}
          <p className="text-[12.5px] text-[#5B6E85]">Chaque modification est notée dans l&apos;historique du dossier.</p>
          <div className="flex justify-end gap-2.5">
            <button type="button" onClick={() => close(false)} className="min-h-[44px] px-4 rounded-xl border-[1.5px] border-[#C4D2E4] bg-white text-sm font-semibold" data-testid="summary-cancel">Annuler</button>
            <button type="button" onClick={save} disabled={busy} className="min-h-[44px] px-4 rounded-xl bg-[#1F5FD1] text-white text-sm font-semibold disabled:opacity-50" data-testid="summary-save">Enregistrer</button></div>
        </>}
      </DialogContent>
    </Dialog>
  );
};

const v = (x) => (x ? x : "Non renseigné");

// Résumé médical et dernières constantes (médecin avec accès au dossier).
export const MedicalSummary = ({ record, sex, patientId, onSaved, noVitals = false, children }) => {
  const [open, setOpen] = useState(false);
  const last = [...(record.vitals_history || [])].reverse()[0];
  const vit = last || record.vitals || {};
  const allergies = record.allergies?.length ? <span className="flex flex-wrap justify-end gap-1">{record.allergies.map((a) => <AllergyChip key={a} a={a} />)}</span> : record.no_known_allergy ? <span className="rounded-full bg-[#EEF2F6] text-[#4E6178] text-[12.5px] font-semibold px-2.5 py-1" data-testid="summary-no-allergy-chip">Aucune</span> : "Non renseigné";
  return (
    <div className="flex flex-col gap-4">
      <div className={`${card} px-5 py-[18px]`} data-testid="medical-summary">
        <div className="flex items-center mb-1"><h3 className="text-base font-semibold">Résumé médical</h3><button type="button" onClick={() => setOpen(true)} className="ml-auto text-sm font-semibold text-[#1F5FD1] min-h-[36px]" data-testid="medical-summary-edit">Modifier</button></div>
        <Line k="Groupe sanguin">{v(record.blood_type)}</Line>
        <Line k="Allergies">{allergies}</Line>
        <Line k="Antécédents">{v(record.antecedents)}</Line>
        <Line k="Traitement en cours">{v(record.treatments)}</Line>
        {sex === "F" && <Line k="Grossesse ou allaitement">{[record.pregnant && "Grossesse en cours", record.breastfeeding && "Allaitement"].filter(Boolean).join(", ") || "Non"}</Line>}
        {children}
      </div>
      {!noVitals && <div className={`${card} px-5 py-[18px]`} data-testid="last-vitals">
        <div className="flex items-center mb-2"><h3 className="text-base font-semibold">Dernières constantes</h3>{last?.date && <span className="ml-auto text-[12.5px] text-[#5B6E85]">{new Date(last.date).toLocaleDateString("fr-FR", { day: "numeric", month: "short", year: "numeric" })}</span>}</div>
        <div className="grid grid-cols-3 gap-3">
          {[["Tension", vit.tension, ""], ["Température", vit.temperature, "°C"], ["Poids", vit.poids, "kg"]].map(([k, x, u]) => (
            <div key={k}><p className="text-[12.5px] text-[#5B6E85]">{k}</p><p className="text-xl md:text-[22px] font-semibold">{x ? String(x).replace(".", ",") : "–"}{x && u && <span className="text-sm font-medium text-[#5B6E85]"> {u}</span>}</p></div>
          ))}
        </div>
      </div>}
      <EditDialog open={open} onOpenChange={setOpen} record={record} sex={sex} patientId={patientId} onSaved={onSaved} />
    </div>
  );
};
