import { useEffect, useState } from "react";
import { History, PencilLine, Loader2, Lock } from "lucide-react";
import api from "@/lib/api";
import { formatGNF } from "@/lib/format";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Textarea } from "@/components/ui/textarea";
import { lineSummary } from "@/lib/posology";

const pad = (n) => String(n).padStart(2, "0");
export const fmtDT = (iso) => { const d = new Date(iso); return `${pad(d.getDate())}/${pad(d.getMonth() + 1)} à ${pad(d.getHours())}:${pad(d.getMinutes())}`; };

export const VersionBadge = ({ version, modifiedAt, testId = "version-badge" }) => (version > 1 && modifiedAt
  ? <span className="inline-flex items-center text-[11px] font-semibold rounded-full bg-[#FFF4DC] text-[#0B3A5C] px-2 py-0.5" data-testid={testId}>Modifiée le {fmtDT(modifiedAt)} (v{version})</span>
  : null);

// Bouton visible uniquement si le médecin connecté a fait cette consultation (le serveur ne renvoie rien sinon).
export const EditConsultButton = ({ appointmentId, onEdit, className = "" }) => {
  const [c, setC] = useState(null);
  useEffect(() => { if (appointmentId) api.get(`/consultations/by-appointment/${appointmentId}`).then(({ data }) => setC(data)).catch(() => setC(null)); }, [appointmentId]);
  if (!c) return null;
  return (
    <button type="button" onClick={() => onEdit(c)} className={`inline-flex items-center gap-1.5 min-h-[44px] px-3 rounded-xl border border-[#1F5FD1] text-[#1F5FD1] text-sm font-semibold whitespace-nowrap ${className}`} data-testid={`edit-consult-${appointmentId}`}>
      <PencilLine className="w-4 h-4" />Modifier la consultation{c.version > 1 ? ` (v${c.version})` : ""}
    </button>
  );
};

const Snap = ({ s }) => (
  <div className="text-sm text-[#0B3A5C] space-y-1">
    {s.motif && <p><span className="text-[#5B6B7A]">Motif : </span>{s.motif}</p>}
    {s.diagnosis && <p><span className="text-[#5B6B7A]">Diagnostic : </span>{s.diagnosis}{s.icd10 ? ` (${s.icd10})` : ""}</p>}
    {s.note && <p className="whitespace-pre-line"><span className="text-[#5B6B7A]">Notes : </span>{s.note}</p>}
    {Object.entries(s.vitals || {}).filter(([, v]) => v).length > 0 && <p><span className="text-[#5B6B7A]">Constantes : </span>{Object.entries(s.vitals).filter(([, v]) => v).map(([k, v]) => `${k} ${v}`).join(" · ")}</p>}
    {(s.prescriptions || []).map((rx) => <p key={rx.id}><span className="text-[#5B6B7A]">Ordonnance {rx.code} (v{rx.version}) : </span>{rx.items.map(lineSummary).join(" ; ")}</p>)}
    {s.report && <p><span className="text-[#5B6B7A]">Compte rendu : </span>v{s.report.version} · {s.report.status === "DRAFT" ? "brouillon" : "signé"}</p>}
    {s.payment?.lines?.length > 0 && <p><span className="text-[#5B6B7A]">Encaissement : </span>{s.payment.lines.map((l) => `${{ COMPLEMENT: "complément ", REMBOURSEMENT: "remboursement " }[l.kind] || ""}${formatGNF(Math.abs(l.amount_gnf))}`).join(" · ")}</p>}
  </div>
);

// Historique des versions : lecture seule, jamais modifiable ni supprimable.
export const VersionHistoryLink = ({ consultId, label = "Historique des versions" }) => {
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState(null);
  useEffect(() => { if (open) api.get(`/consultations/${consultId}/versions`).then(({ data }) => setItems(data.items)).catch(() => setItems([])); }, [open, consultId]);
  return (
    <>
      <button type="button" onClick={() => setOpen(true)} className="inline-flex items-center gap-1 text-xs text-[#5B6B7A] underline min-h-[32px]" data-testid={`version-history-${consultId}`}><History className="w-3.5 h-3.5" />{label}</button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-w-2xl max-h-[85vh] overflow-y-auto" data-testid="version-history-dialog">
          <DialogHeader><DialogTitle>Historique des versions</DialogTitle></DialogHeader>
          <p className="flex items-center gap-1.5 text-xs text-[#5B6B7A]"><Lock className="w-3.5 h-3.5" />Archives en lecture seule : personne ne peut les modifier ni les supprimer.</p>
          {!items ? <Loader2 className="w-5 h-5 animate-spin text-[#1F5FD1]" /> : items.length === 0 ? <p className="text-sm text-[#5B6B7A]">Aucune modification : version d&apos;origine.</p> : (
            <ol className="space-y-3">
              {[...items].reverse().map((v, i) => (
                <li key={v.version} className="rounded-xl border border-[#E2E8F0] p-3" data-testid={`version-item-${v.version}`}>
                  <p className="text-sm font-semibold text-[#0B3A5C]">v{v.version}{i === 0 ? " · version actuelle" : ""}</p>
                  <p className="text-xs text-[#5B6B7A] mb-2">{fmtDT(v.at)} · {v.author} · {v.reason}</p>
                  <Snap s={v.snapshot} />
                </li>
              ))}
            </ol>
          )}
        </DialogContent>
      </Dialog>
    </>
  );
};

const REASONS = [["SAISIE", "Erreur de saisie"], ["COMPLEMENT", "Complément d'information"], ["TRAITEMENT", "Erreur de traitement"], ["AUTRE", "Autre"]];

export const ReviseDialog = ({ open, onOpenChange, onConfirm, busy, nextVersion }) => {
  const [kind, setKind] = useState("");
  const [text, setText] = useState("");
  useEffect(() => { if (open) { setKind(""); setText(""); } }, [open]);
  const ok = kind && (kind !== "AUTRE" || text.trim().length >= 3);
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-md" data-testid="revise-dialog">
        <DialogHeader><DialogTitle>Motif de la modification</DialogTitle></DialogHeader>
        <div className="space-y-2">
          {REASONS.map(([k, l]) => (
            <label key={k} className={`flex items-center gap-2 min-h-[44px] px-3 rounded-xl border cursor-pointer ${kind === k ? "border-[#1F5FD1] bg-[#E8EEF9]" : "border-[#E2E8F0]"}`}>
              <input type="radio" name="revise-reason" checked={kind === k} onChange={() => setKind(k)} data-testid={`revise-reason-${k}`} />{l}
            </label>
          ))}
          <Textarea value={text} onChange={(e) => setText(e.target.value)} placeholder={kind === "AUTRE" ? "Précisez le motif (obligatoire)" : "Précision (facultatif)"} data-testid="revise-reason-text" />
        </div>
        <button type="button" disabled={!ok || busy} onClick={() => onConfirm(kind, text)} className="w-full min-h-[48px] rounded-xl bg-[#0B3A5C] text-white font-semibold disabled:opacity-50" data-testid="revise-confirm">
          {busy ? <Loader2 className="w-4 h-4 animate-spin mx-auto" /> : `Enregistrer la version v${nextVersion}`}
        </button>
      </DialogContent>
    </Dialog>
  );
};
