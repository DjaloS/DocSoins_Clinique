import { titleName } from "@/lib/format";

// Retour au dossier du patient, même ouvert par un lien direct.
const toFile = (pid, name) => () => { window.location.assign(pid ? `/medecin?v=patients&pid=${pid}&pn=${encodeURIComponent(name || "")}` : "/medecin?v=patients"); };

const Block = ({ label, text, testId }) => (
  <div className="py-3 border-t border-[#EEF2F6] first:border-t-0" data-testid={testId}>
    <p className="text-[12.5px] font-semibold text-[#5B6E85]">{label}</p>
    <p className="text-sm whitespace-pre-line break-words">{text || "Non renseigné"}</p>
  </div>
);

// Consultation terminée : lecture seule, modification seulement via « Nouvelle version ».
export const ClinicConsultReadOnly = ({ d, parts, form, onEdit, onExit }) => (
  <div className="space-y-4 text-[#0B3A5C]" data-testid="consult-readonly">
    <button type="button" onClick={toFile(d.visit.patient_id, d.patient?.name)} className="min-h-[36px] text-sm font-semibold text-[#1F5FD1]" data-testid="consult-readonly-back">← Retour au dossier</button>
    <div className="bg-white rounded-2xl border border-[#E3E9F0] p-5">
      <div className="flex flex-wrap items-center gap-3 mb-2">
        <h2 className="text-xl font-semibold flex-1 min-w-0 break-words">{titleName(d.patient?.name)}</h2>
        <span className="rounded-full bg-[#0B3A5C] text-white text-[12px] font-semibold px-3 py-1" data-testid="consult-readonly-status">Terminée</span>
        {d.consult?.version > 1 && <span className="text-[12.5px] text-[#5B6E85]" data-testid="consult-readonly-version">Version {d.consult.version}</span>}
      </div>
      <p className="text-[13px] text-[#5B6E85] mb-2">n° {d.visit.tracking_number} · {d.visit.date?.split("-").reverse().join("/")}</p>
      <Block label="Motif" text={parts.motif || "Motif non précisé"} testId="consult-readonly-motif" />
      <Block label="Anamnèse" text={parts.anamnese} testId="consult-readonly-anamnese" />
      <Block label="Examen clinique" text={parts.examen} testId="consult-readonly-examen" />
      <Block label="Diagnostic" text={form.diagnosis} testId="consult-readonly-diagnosis" />
      {form.control && <Block label="Contrôle" text={form.control} testId="consult-readonly-control" />}
    </div>
    <div className="flex flex-wrap gap-2">
      <button type="button" onClick={onEdit} className="min-h-[44px] px-5 rounded-full bg-[#1F5FD1] text-white text-sm font-semibold hover:bg-[#1A52B8] transition-colors" data-testid="consult-new-version">Nouvelle version</button>
    </div>
  </div>
);

export const ConsultGone = () => (
  <div className="bg-white rounded-2xl border border-[#E3E9F0] p-6 text-[#0B3A5C]" data-testid="consult-gone">
    <p className="font-semibold mb-3">Cette consultation n&apos;est plus disponible</p>
    <button type="button" onClick={toFile()} className="min-h-[44px] px-5 rounded-full border border-[#DCE4EE] text-sm font-semibold text-[#1F5FD1]" data-testid="consult-gone-back">Retour au dossier</button>
  </div>
);
