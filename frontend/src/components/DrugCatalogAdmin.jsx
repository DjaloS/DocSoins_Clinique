import { useCallback, useEffect, useState } from "react";
import { Database, Upload, FileDown, Trash2, Loader2, Info } from "lucide-react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import { formatDateFr } from "@/lib/format";

// Import de la base de médicaments (CSV) : OMS d'abord, noms commerciaux ensuite.
export const DrugCatalogAdmin = () => {
  const [meta, setMeta] = useState(null);
  const [file, setFile] = useState(null);
  const [pres, setPres] = useState(null);
  const [mode, setMode] = useState("append");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);

  const load = useCallback(() => api.get("/drugs/catalog/meta").then(({ data }) => setMeta(data)).catch(() => {}), []);
  useEffect(() => { load(); }, [load]);

  const template = async () => {
    const { data } = await api.get("/drugs/template.csv", { responseType: "blob" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(data); a.download = "modele_medicaments_guidoc.csv"; a.click();
  };

  const upload = async () => {
    if (!file) { toast.error("Choisissez un fichier CSV ou CIS_bdpm.txt"); return; }
    if (mode === "replace" && !window.confirm("Remplacer toute la base actuelle par ce fichier ?")) return;
    setBusy(true);
    const fd = new FormData(); fd.append("file", file); fd.append("mode", mode); if (pres) fd.append("presentations", pres);
    try { const { data } = await api.post("/drugs/import", fd, { timeout: 120000 }); setResult(data); setMeta(data); toast.success(`${data.added} ajouté(s), ${data.updated} mis à jour`); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); } finally { setBusy(false); }
  };

  const clear = async () => {
    if (!window.confirm("Vider complètement la base de médicaments ?")) return;
    try { await api.delete("/drugs/catalog"); setResult(null); load(); toast.success("Base vidée"); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
  };

  return (
    <div className="bg-white rounded-2xl border border-[#E2E8F0] p-4 sm:p-6 max-w-2xl space-y-4" data-testid="drug-catalog-admin">
      <h3 className="font-heading font-semibold text-[#0B3A5C] flex items-center gap-2"><Database className="w-4 h-4 text-[#1F5FD1]" />Base de médicaments</h3>
      <p className="text-sm text-[#5B6B7A]" data-testid="drug-catalog-count">{meta ? `${meta.count} médicament(s)${meta.version ? ` · mise à jour le ${formatDateFr(meta.version)}` : ""}` : "Chargement…"}</p>
      <p className="flex gap-2 text-xs rounded-xl bg-[#F1F4F8] text-[#5B6B7A] p-2.5" data-testid="drug-interactions-status">
        <Info className="w-4 h-4 shrink-0" />{meta?.interactions_configured ? "Base d'interactions configurée." : "Base d'interactions non configurée : alertes d'interactions et contre-indications désactivées chez les médecins."}
      </p>
      <div className="text-xs text-[#5B6B7A] space-y-1">
        <p>Colonnes (séparateur « ; » ou « , ») : <span className="font-mono-num">dci ; nom_commercial ; forme ; dosage ; voie ; presentation ; boite ; dose_ref_mg_kg_jour ; source</span></p>
        <p>Base BDPM : importez directement le fichier <strong>CIS_bdpm.txt</strong> et, pour les tailles de boîtes, <strong>CIS_CIP_bdpm.txt</strong> (base-donnees-publique.medicaments.gouv.fr).</p>
        <p>Seule la DCI est obligatoire. Importez d&apos;abord la liste OMS en « Ajouter », puis les noms commerciaux : une ligne identique (DCI + nom + forme + dosage) est mise à jour au lieu d&apos;être dupliquée.</p>
      </div>
      <button type="button" onClick={template} className="inline-flex items-center gap-1.5 px-3 min-h-[44px] rounded-xl border border-[#1F5FD1] text-[#1F5FD1] text-sm" data-testid="drug-template-download"><FileDown className="w-4 h-4" />Télécharger le modèle CSV</button>
      <div className="space-y-2">
        <input type="file" accept=".csv,.txt,text/csv,text/plain" onChange={(e) => setFile(e.target.files?.[0] || null)} className="block w-full text-sm" data-testid="drug-import-file" />
        <label className="block text-xs text-[#5B6B7A]">Présentations BDPM (CIS_CIP_bdpm.txt, facultatif)
          <input type="file" accept=".txt,text/plain" onChange={(e) => setPres(e.target.files?.[0] || null)} className="block w-full text-sm mt-1" data-testid="drug-import-presentations" /></label>
        <div className="flex flex-wrap gap-2">
          {[["append", "Ajouter / mettre à jour"], ["replace", "Remplacer toute la base"]].map(([v, l]) => (
            <button key={v} type="button" onClick={() => setMode(v)} className={`px-3 min-h-[44px] rounded-xl border text-sm ${mode === v ? "bg-[#1F5FD1] text-white border-[#1F5FD1]" : "border-[#E2E8F0]"}`} data-testid={`drug-import-mode-${v}`}>{l}</button>
          ))}
        </div>
        <button type="button" onClick={upload} disabled={busy} className="inline-flex items-center gap-1.5 px-4 min-h-[48px] rounded-xl bg-[#1F5FD1] text-white text-sm" data-testid="drug-import-submit">
          {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <Upload className="w-4 h-4" />}Importer
        </button>
      </div>
      {result && (
        <div className="text-sm rounded-xl border border-[#E2E8F0] p-3" data-testid="drug-import-result">
          <p>{result.added} ajouté(s) · {result.updated} mis à jour · {result.error_count} ligne(s) rejetée(s)</p>
          {result.errors.map((e) => <p key={e.line} className="text-xs text-[#C92A2A]">Ligne {e.line} : {e.error}</p>)}
        </div>
      )}
      <button type="button" onClick={clear} className="inline-flex items-center gap-1.5 px-3 min-h-[44px] rounded-xl text-[#C92A2A] text-sm" data-testid="drug-catalog-clear"><Trash2 className="w-4 h-4" />Vider la base</button>
    </div>
  );
};
