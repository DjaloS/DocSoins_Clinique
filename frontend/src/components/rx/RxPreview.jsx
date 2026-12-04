import { IntakePictos } from "@/components/rx/IntakePictos";
import { DocSoinsLogo } from "@/components/DocSoinsLogo";
import { posologyText, perDay, boxesLabel, unitLabel } from "@/lib/posology";
import { titleName } from "@/lib/format";

// Aperçu en direct de l'ordonnance au format A5 (148 × 210 mm), avec les pictogrammes de prise.
export const RxPreview = ({ lines, notes, patientName, doctorName, validity, renewals, patientAge, weight }) => {
  const items = lines.filter((l) => l.name);
  return (
    <div className="bg-white border border-[#E2E8F0] shadow-sm mx-auto w-full max-w-[360px] aspect-[148/210] overflow-y-auto p-4 text-[#0B3A5C]" data-testid="rx-preview">
      <div className="flex items-start justify-between border-b border-[#E2E8F0] pb-2 mb-2">
        <DocSoinsLogo size={18} testId="rx-preview-logo" />
        <div className="text-right text-[11px]"><p className="font-semibold">{titleName(doctorName) || "Médecin"}</p><p>{new Date().toLocaleDateString("fr-FR")}</p></div>
      </div>
      <p className="text-xs mb-3">Patient : <b>{titleName(patientName) || "non renseigné"}</b>{patientAge !== null && patientAge !== undefined ? ` · ${patientAge} an${patientAge > 1 ? "s" : ""}` : ""}{weight ? ` · ${weight} kg` : ""}</p>
      {items.length === 0 && <p className="text-xs text-[#9AA4AE]">Les médicaments ajoutés apparaissent ici.</p>}
      <ol className="space-y-3">
        {items.map((it, i) => (
          <li key={i} className="text-xs" data-testid={`rx-preview-item-${i}`}>
            <p className="font-semibold">{i + 1}. {it.name}</p>
            <p className="text-[#5B6B7A]">{posologyText(it)}</p>
            {(it.boxes || it.quantity) && <p className="font-semibold">Qté : {it.boxes ? boxesLabel(it.boxes, it) : `${it.quantity} ${unitLabel(it.unit, it.quantity)}`}</p>}
            {it.instructions && <p className="text-[#5B6B7A]">{it.instructions}</p>}
            {perDay(it) > 0 && <div className="mt-1 scale-90 origin-left"><IntakePictos intakes={it.intakes} /></div>}
          </li>
        ))}
      </ol>
      {notes && <p className="text-[11px] mt-3 border-t border-[#E2E8F0] pt-2">{notes}</p>}
      <p className="text-[10px] text-[#5B6B7A] mt-3">Valable {validity} jours{renewals ? ` · renouvelable ${renewals} fois` : ""}</p>
    </div>
  );
};
