import { useMemo, useState } from "react";
import { Search, Star, PenLine } from "lucide-react";
import { searchDrugs, drugLabel, norm } from "@/lib/drugCatalog";
import { UNITS } from "@/lib/posology";

// Recherche instantanée dans la base importée (hors connexion), ou saisie libre « hors base ».
export const DrugSearch = ({ catalog, favorites, onToggleFav, onPick, idx }) => {
  const [q, setQ] = useState("");
  const [open, setOpen] = useState(false);
  const results = useMemo(() => searchDrugs(catalog, q, favorites), [catalog, q, favorites]);
  const pick = (patch) => { onPick(patch); setQ(""); setOpen(false); };
  return (
    <div className="relative">
      <div className="flex items-center gap-2 border border-[#E2E8F0] rounded-xl px-3 h-11 bg-white focus-within:border-[#1F5FD1]">
        <Search className="w-4 h-4 text-[#5B6E85] shrink-0" />
        <input value={q} onChange={(e) => { setQ(e.target.value); setOpen(true); }} onFocus={() => setOpen(true)}
          placeholder="Médicament ou DCI" className="flex-1 min-w-0 bg-transparent outline-none text-sm" data-testid={`rx-drug-search-${idx}`} />
      </div>
      {open && (q || results.length > 0) && (
        <div className="absolute z-20 left-0 right-0 mt-1 bg-white border border-[#E2E8F0] rounded-xl shadow-lg max-h-72 overflow-y-auto" data-testid={`rx-drug-results-${idx}`}>
          {!q && <p className="px-3 pt-2 text-[11px] font-semibold text-[#5B6E85]">Vos favoris</p>}
          {results.map((d) => (
            <div key={d.id} className="flex items-center border-b border-[#EEF2F6] last:border-0">
              <button type="button" className="flex-1 text-left px-3 min-h-[44px] text-sm hover:bg-[#F4F8FF]" data-testid={`rx-drug-option-${d.id}`}
                onClick={() => { const t = norm(`${d.form} ${d.presentation}`); const f = UNITS.find((u) => norm(d.form).startsWith(norm(u)))
                  || (/stylo|cartouche|unites? ml|ui ml/.test(norm(`${t} ${d.strength} ${d.brand}`)) ? "UI" : /inject/.test(t) ? (/ampoule/.test(t) ? "ampoule" : "injection") : /sachet/.test(t) ? "sachet" : /collyre|auriculaire|nasale/.test(t) ? "goutte" : /sirop|buvable|suspension/.test(t) ? "ml" : /pommade|creme|gel/.test(t) ? "application" : null); pick({ name: `${d.brand || d.dci}${d.strength ? ` ${d.strength}` : ""}`, drug_id: d.id, off_catalog: false, dci: d.dci, form: d.form, strength: d.strength, route: d.route === "ophtalmique" ? "oculaire" : d.route || "", presentation: d.presentation || "", box_size: d.box_size || null, boxes_edited: false, ...(f ? { unit: f } : {}) }); }}>
                {drugLabel(d)}
              </button>
              <button type="button" aria-label="Favori" className="w-11 h-11 flex items-center justify-center" onClick={() => onToggleFav(d.id)} data-testid={`rx-fav-toggle-${d.id}`}>
                <Star className={`w-4 h-4 ${favorites.includes(d.id) ? "fill-[#F5B81C] text-[#F5B81C]" : "text-[#9AA9BC]"}`} />
              </button>
            </div>
          ))}
          {q && results.length === 0 && <p className="px-3 py-2 text-xs text-[#5B6E85]">{catalog.length ? "Aucun résultat dans la base." : "Base de médicaments vide : utilisez la saisie libre."}</p>}
          {q.trim() && (
            <button type="button" className="w-full text-left px-3 min-h-[44px] text-sm text-[#1F5FD1] font-medium flex items-center gap-2 hover:bg-[#F4F8FF]" data-testid={`rx-drug-free-${idx}`}
              onClick={() => pick({ name: q.trim(), drug_id: null, off_catalog: true, dci: "", form: "", strength: "" })}>
              <PenLine className="w-4 h-4" />Utiliser « {q.trim()} » (hors base)
            </button>
          )}
        </div>
      )}
    </div>
  );
};
