import { useEffect, useRef, useState } from "react";
import { Search, Loader2, UserPlus } from "lucide-react";
import api from "@/lib/api";
import { formatDateFr, titleName } from "@/lib/format";
import { NewPatientDialog } from "@/components/NewPatientDialog";

// Un seul champ : nom, téléphone ou date de naissance (jj/mm/aaaa), suggestions au fil de la frappe.
const toParams = (q) => {
  const t = q.trim();
  const d = t.match(/^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})$/);
  if (d) return { birth_date: `${d[3]}-${d[2].padStart(2, "0")}-${d[1].padStart(2, "0")}` };
  if (/^\d{4}-\d{2}-\d{2}$/.test(t)) return { birth_date: t };
  if (/^[\d\s+]+$/.test(t)) return t.replace(/\D/g, "").length >= 4 ? { phone: t } : null;
  return t.length >= 2 ? { name: t } : null;
};

export const PatientSearch = ({ patients, onSelect }) => {
  const [q, setQ] = useState("");
  const [results, setResults] = useState([]);
  const [loading, setLoading] = useState(false);
  const [open, setOpen] = useState(false);
  const [creating, setCreating] = useState(false);
  const seq = useRef(0);

  useEffect(() => {
    const params = toParams(q);
    if (!params) { setResults([]); return undefined; }
    const n = ++seq.current;
    const t = setTimeout(() => {
      setLoading(true);
      api.get("/patients/search", { params }).then(({ data }) => { if (n === seq.current) setResults(data.items); })
        .catch(() => { if (n === seq.current) setResults([]); }).finally(() => { if (n === seq.current) setLoading(false); });
    }, 300);
    return () => clearTimeout(t);
  }, [q]);

  const local = q.trim().length >= 1 ? patients.filter((p) => p.name?.toLowerCase().includes(q.trim().toLowerCase())) : patients;
  const list = [...results, ...local.filter((p) => !results.some((r) => r.id === p.id))].slice(0, 12);
  const pick = (p) => { onSelect(p); setQ(""); setOpen(false); };

  return (
    <div className="flex flex-col sm:flex-row gap-2" data-testid="patient-search">
      <div className="relative flex-1 min-w-0">
        <Search className="w-4 h-4 text-[#5B6B7A] absolute left-3 top-1/2 -translate-y-1/2" />
        <input value={q} onChange={(e) => { setQ(e.target.value); setOpen(true); }} onFocus={() => setOpen(true)} onBlur={() => setTimeout(() => setOpen(false), 200)}
          placeholder="Nom, téléphone ou date de naissance" aria-label="Rechercher un patient"
          className="w-full h-12 rounded-xl border border-[#E2E8F0] pl-9 pr-9 text-base bg-white text-[#0B3A5C]" data-testid="patient-search-input" />
        {loading && <Loader2 className="w-4 h-4 animate-spin text-[#1F5FD1] absolute right-3 top-1/2 -translate-y-1/2" />}
        {open && list.length > 0 && (
          <ul className="absolute z-40 mt-1 w-full max-h-80 overflow-y-auto bg-white rounded-xl border border-[#E2E8F0] shadow-xl" data-testid="patient-search-results">
            {list.map((p) => (
              <li key={p.id}>
                <button type="button" onMouseDown={(e) => e.preventDefault()} onClick={() => pick(p)} className="w-full text-left px-3 py-2.5 min-h-[48px] hover:bg-[#F4F6F8]" data-testid={`patient-search-result-${p.id}`}>
                  <span className="block font-medium text-[#0B3A5C] break-words">{titleName(p.name)}</span>
                  <span className="block text-sm text-[#5B6B7A]">{p.birth_date ? `Né(e) le ${formatDateFr(p.birth_date)}` : "Rendez-vous à l'agenda"}{p.phone ? ` · ${p.phone}` : ""}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
        {open && toParams(q) && !loading && list.length === 0 && <p className="absolute z-40 mt-1 w-full bg-white rounded-xl border border-[#E2E8F0] p-3 text-sm text-[#5B6B7A]" data-testid="patient-search-empty">Aucun patient trouvé.</p>}
      </div>
      <button type="button" onClick={() => setCreating(true)} className="inline-flex items-center justify-center gap-1.5 h-12 px-4 rounded-xl border border-[#1F5FD1] text-[#1F5FD1] text-sm font-medium bg-white shrink-0" data-testid="new-patient-btn">
        <UserPlus className="w-4 h-4" />Nouveau patient
      </button>
      <NewPatientDialog open={creating} onOpenChange={setCreating} onCreated={pick} />
    </div>
  );
};
