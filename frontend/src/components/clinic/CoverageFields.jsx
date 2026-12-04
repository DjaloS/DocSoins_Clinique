import { useState } from "react";
import { toast } from "sonner";
import api from "@/lib/api";
import { errText } from "@/lib/clinic";
import { Btn, ErrorText, Field, INPUT } from "@/components/clinic/ClinicUi";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";

export const EMPTY_COVERAGE = { insurer: "", insured_number: "", matricule: "", pec: false, pec_number: "" };

export const coverageText = (c) => (c ? [c.insurer && `Assurance : ${c.insurer}`, c.insured_number && `n° assuré ${c.insured_number}`, c.matricule && `matricule ${c.matricule}`,
  c.pec && `bon de prise en charge${c.pec_number ? ` n° ${c.pec_number}` : ""}`].filter(Boolean).join(" · ") : "");

// Prise en charge à l'accueil : tout est facultatif.
export const CoverageFields = ({ c, setC }) => {
  const input = (k, label) => <Field label={label}><input className={INPUT} value={c[k]} maxLength={k === "insurer" ? 80 : 40} onChange={(e) => setC({ ...c, [k]: e.target.value })} data-testid={`coverage-${k}`} /></Field>;
  return (
    <div className="space-y-3" data-testid="coverage-fields">
      <p className="text-[13px] text-[#34506B]">Prise en charge (facultatif)</p>
      <div className="grid sm:grid-cols-2 gap-3">{input("insurer", "Assurance")}{input("insured_number", "Numéro d'assuré")}{input("matricule", "Matricule")}
        <Field label="Bon de prise en charge"><select className={INPUT} value={c.pec ? "oui" : "non"} onChange={(e) => setC({ ...c, pec: e.target.value === "oui" })} data-testid="coverage-pec"><option value="non">Non</option><option value="oui">Oui</option></select></Field>
        {c.pec && input("pec_number", "Numéro du bon")}</div>
    </div>
  );
};

export const ArriveDialog = ({ v, onClose, onDone }) => {
  const [c, setC] = useState(EMPTY_COVERAGE);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const save = async () => {
    setErr(""); setBusy(true);
    try { const { data } = await api.post(`/clinic/visits/${v.id}/arrive`, c); toast.success(`Arrivé : n° ${data.tracking_number}`); onDone(); }
    catch (e) { setErr(errText(e)); } finally { setBusy(false); }
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-lg" data-testid="arrive-dialog">
        <DialogHeader><DialogTitle className="font-heading text-[#0B3A5C]">Arrivée de {v.patient_name}</DialogTitle>
          <DialogDescription className="text-[#34506B]">{v.ds_code}</DialogDescription></DialogHeader>
        <CoverageFields c={c} setC={setC} />
        <ErrorText testId="arrive-error">{err}</ErrorText>
        <Btn disabled={busy} onClick={save} className="w-full" data-testid="arrive-submit">{busy ? "Envoi…" : "Marquer arrivé"}</Btn>
      </DialogContent>
    </Dialog>
  );
};
