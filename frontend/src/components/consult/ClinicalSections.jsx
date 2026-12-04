import { useEffect, useState } from "react";
import { Search, X } from "lucide-react";
import api from "@/lib/api";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { formatDateFr, titleName } from "@/lib/format";
import { VersionBadge, VersionHistoryLink } from "@/components/consult/ConsultVersions";
import { FieldMic } from "@/components/consult/StepMic";

const add = (prev, t) => (prev ? `${prev.trimEnd()} ${t}` : t);

export const NotesSection = ({ form, set, notes, consults = [], onEdit }) => (
  <div className="space-y-3">
    <div><Label className="font-semibold">Motif de consultation</Label><Input className="h-11 mt-1.5 font-semibold" value={form.motif} onChange={(e) => set({ motif: e.target.value })} placeholder="Fièvre depuis 3 jours" data-testid="consult-motif" /></div>
    <div><Label className="font-semibold">Anamnèse <span className="font-normal text-[#8A9AAE]">(facultatif)</span></Label>
      <div className="relative mt-1.5"><Textarea rows={3} className="pr-11" value={form.note} onChange={(e) => set({ note: e.target.value })} placeholder="Histoire de la maladie, symptômes, traitements déjà pris" data-testid="dmp-note-input" />
        <FieldMic pos="top" testId="consult-anamnesis-mic" onText={(t) => set((f) => ({ note: add(f.note, t) }))} /></div></div>
    <div><Label className="font-semibold">Examen clinique <span className="font-normal text-[#8A9AAE]">(facultatif)</span></Label>
      <div className="relative mt-1.5"><Textarea rows={3} className="pr-11" value={form.exam || ""} onChange={(e) => set({ exam: e.target.value })} placeholder="Observations de l'examen…" data-testid="consult-exam-input" />
        <FieldMic pos="top" testId="consult-exam-mic" onText={(t) => set((f) => ({ exam: add(f.exam, t) }))} /></div></div>
    <p className="text-[12.5px] text-[#5B6E85] rounded-xl bg-[#F4F8FF] px-4 py-2.5" data-testid="notes-hint">Le motif, l&apos;anamnèse et l&apos;examen sont repris dans le compte rendu, que vous relisez avant de signer.</p>
    {notes?.length > 0 && (
      <details className="rounded-xl bg-[#F4F8FF] p-3" data-testid="consult-previous-notes">
        <summary className="text-sm font-medium cursor-pointer min-h-[32px]">Consultations précédentes ({notes.length})</summary>
        <div className="mt-2 space-y-2">
          {[...notes].reverse().map((n) => { const c = consults.find((x) => x.client_ref && x.client_ref === n.client_ref); return (
            <div key={n.id} className="text-sm border-l-2 border-[#1F5FD1] pl-3 py-1" data-testid={`prev-note-${n.id}`}>
              <p className="text-sm text-[#5B6E85] flex flex-wrap items-center gap-2">{formatDateFr(n.date)} · {titleName(n.doctor_name)} <VersionBadge version={n.version} modifiedAt={n.modified_at} testId={`note-version-${n.id}`} /></p>
              {n.motif && <p className="text-sm">Motif : {n.motif}</p>}
              {n.diagnosis && <p className="font-medium">{n.diagnosis}{n.icd10 ? ` (${n.icd10})` : ""}</p>}<p>{n.note}</p>
              {c && <div className="flex flex-wrap items-center gap-3 mt-1">
                {onEdit && <button type="button" onClick={() => onEdit(c)} className="min-h-[40px] text-sm font-semibold text-[#1F5FD1] underline" data-testid={`note-edit-${n.id}`}>Modifier la consultation</button>}
                {c.version > 1 && <VersionHistoryLink consultId={c.id} />}</div>}
            </div>
          ); })}
        </div>
      </details>
    )}
  </div>
);

const IcdSearch = ({ onPick }) => {
  const [count, setCount] = useState(null);
  const [q, setQ] = useState("");
  const [items, setItems] = useState([]);
  useEffect(() => { api.get("/icd10/meta").then(({ data }) => setCount(data.count)).catch(() => setCount(null)); }, []);
  useEffect(() => {
    if (q.trim().length < 2) { setItems([]); return undefined; }
    const t = setTimeout(() => api.get("/icd10/search", { params: { q } }).then(({ data }) => setItems(data.items)).catch(() => setItems([])), 400);
    return () => clearTimeout(t);
  }, [q]);
  if (count === 0) return <p className="text-sm text-[#5B6E85]" data-testid="icd-empty">Recherche CIM-10 indisponible : la liste officielle n&apos;a pas encore été importée par l&apos;administrateur.</p>;
  if (count === null) return <p className="text-sm text-[#5B6E85]" data-testid="icd-offline">Recherche CIM-10 disponible uniquement avec du réseau.</p>;
  return (
    <div className="relative">
      <Search className="w-4 h-4 absolute left-3 top-3.5 text-[#5B6E85]" />
      <Input className="h-11 pl-9" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Recherche CIM-10 (facultatif) : code ou libellé" data-testid="icd-search" />
      {items.length > 0 && (
        <ul className="absolute z-20 inset-x-0 mt-1 bg-white border border-[#E2E8F0] rounded-xl shadow max-h-60 overflow-y-auto">
          {items.map((i) => <li key={i.code}><button type="button" onClick={() => { onPick(i); setQ(""); setItems([]); }} className="w-full text-left px-3 min-h-[44px] text-sm hover:bg-[#F4F8FF]" data-testid={`icd-result-${i.code}`}><b className="font-mono-num">{i.code}</b> {i.label}</button></li>)}
        </ul>
      )}
    </div>
  );
};

export const DiagnosisSection = ({ form, set }) => (
  <div className="space-y-2">
    <Label>Diagnostic retenu par le médecin</Label>
    <Input className="h-11" value={form.diagnosis} onChange={(e) => set({ diagnosis: e.target.value })} placeholder="Texte libre" data-testid="dmp-diagnosis-input" />
    {form.icd10 && <p className="inline-flex items-center gap-1 text-xs bg-[#E8EEF9] text-[#1F5FD1] rounded-full pl-2.5" data-testid="icd-selected">CIM-10 : {form.icd10}<button type="button" aria-label="Retirer le code" onClick={() => set({ icd10: "" })} className="w-9 h-9 flex items-center justify-center"><X className="w-3.5 h-3.5" /></button></p>}
    <IcdSearch onPick={(i) => set((f) => ({ icd10: `${i.code} : ${i.label}`, diagnosis: f.diagnosis || i.label }))} />
  </div>
);
