import { useEffect, useState } from "react";
import { Loader2, Upload, Trash2 } from "lucide-react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";

// Admin : import du référentiel CIM-10 officiel (CSV code;libelle) pour la recherche de diagnostic.
export const IcdAdmin = () => {
  const [count, setCount] = useState(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { api.get("/icd10/meta").then(({ data }) => setCount(data.count)).catch(() => setCount(0)); }, []);
  const upload = async (e) => {
    const f = e.target.files?.[0]; e.target.value = "";
    if (!f) return;
    setBusy(true);
    const fd = new FormData(); fd.append("file", f);
    try { const { data } = await api.post("/icd10/import", fd); setCount(data.count); toast.success(`${data.imported} code(s) importé(s)${data.error_count ? `, ${data.error_count} ligne(s) ignorée(s)` : ""}`); }
    catch (err) { toast.error(formatApiErrorDetail(err.response?.data?.detail)); } finally { setBusy(false); }
  };
  const clear = async () => {
    if (!window.confirm("Vider la liste CIM-10 ?")) return;
    await api.delete("/icd10"); setCount(0); toast.success("Liste CIM-10 vidée");
  };
  return (
    <section className="bg-white rounded-2xl border border-[#E2E8F0] p-5 mt-6 max-w-2xl" data-testid="icd-admin">
      <h3 className="font-heading font-semibold text-[#0B3A5C]">Référentiel CIM-10 (diagnostics)</h3>
      <p className="text-sm text-[#5B6B7A] mt-1">Importez la liste officielle (OMS) au format CSV : colonnes <b>code ; libelle</b>. Codes actuellement disponibles : <b data-testid="icd-count">{count ?? "…"}</b></p>
      <div className="flex flex-wrap gap-2 mt-3">
        <a href={`${process.env.REACT_APP_BACKEND_URL}/api/icd10/template.csv`} className="inline-flex items-center px-3 min-h-[44px] rounded-xl border border-[#E2E8F0] text-sm" data-testid="icd-template">Modèle CSV</a>
        <label className="inline-flex items-center gap-1.5 px-3 min-h-[44px] rounded-xl bg-[#1F5FD1] text-white text-sm cursor-pointer" data-testid="icd-import-label">
          {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <Upload className="w-4 h-4" />}Importer un CSV
          <input type="file" accept=".csv,text/csv" className="hidden" onChange={upload} data-testid="icd-import-input" />
        </label>
        {count > 0 && <button type="button" onClick={clear} className="inline-flex items-center gap-1.5 px-3 min-h-[44px] rounded-xl border border-[#E2E8F0] text-sm text-[#C92A2A]" data-testid="icd-clear"><Trash2 className="w-4 h-4" />Vider</button>}
      </div>
    </section>
  );
};
