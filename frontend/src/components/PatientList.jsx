import { useCallback, useEffect, useState } from "react";
import { ChevronRight, Loader2, Search, UserPlus } from "lucide-react";
import api from "@/lib/api";
import { titleName, hFmt } from "@/lib/format";
import { ageOf } from "@/components/BirthDateField";

const initials = (n) => titleName(n).split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join("") || "P";
const MONTHS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."];
const today = () => new Date().toISOString().slice(0, 10);
const dayLabel = (iso) => (iso === today() ? "Aujourd'hui" : `${Number(iso.slice(8, 10))} ${MONTHS[Number(iso.slice(5, 7)) - 1]}`);
const nextLabel = (s) => (s ? `${dayLabel(s.slice(0, 10))}, ${hFmt(s.slice(11, 16))}` : "");
const age = (p) => { const a = ageOf(p.birth_date); return a === null ? "" : `${a} an${a > 1 ? "s" : ""}`; };
const FILTERS = [["all", "Tous"], ["recent", "Vus récemment"], ["upcoming", "Avec RDV à venir"]];

// Liste des patients du cabinet (informations administratives) : tableau sur ordinateur, cartes sur téléphone.
export const PatientList = ({ doctorId, onOpen, onNew }) => {
  const [q, setQ] = useState("");
  const [filter, setFilter] = useState("all");
  const [data, setData] = useState(null);
  const [more, setMore] = useState(false);
  const load = useCallback((skip = 0) => api.get("/patients/mine", { params: { q, filter, skip, ...(doctorId ? { doctor_id: doctorId } : {}) } })
    .then(({ data: d }) => setData((prev) => (skip ? { ...d, items: [...prev.items, ...d.items] } : d))).catch(() => setData({ total: 0, items: [] })), [q, filter, doctorId]);
  useEffect(() => { const t = setTimeout(() => load(0), 250); return () => clearTimeout(t); }, [load]);
  const loadMore = async () => { setMore(true); await load(data.items.length); setMore(false); };
  const open = (p) => onOpen({ id: p.id, name: p.name });
  if (data && data.total === 0 && !q && filter === "all") return (
    <div className="bg-white rounded-2xl border border-[#E2E8F0] p-6 text-center space-y-3" data-testid="patient-list-empty">
      <p className="text-[#0B3A5C]">Aucun patient pour l&apos;instant. Ils apparaîtront ici après leur premier rendez-vous.</p>
      {onNew && <button type="button" onClick={onNew} className="min-h-[44px] px-5 rounded-xl bg-[#1F5FD1] text-white text-sm font-semibold inline-flex items-center gap-1.5" data-testid="patient-list-new-empty"><UserPlus className="w-4 h-4" />Nouveau patient</button>}
    </div>);
  return (
    <div className="space-y-3" data-testid="patient-list">
      <div className="relative"><Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-[#5F7085]" />
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Nom, téléphone ou date de naissance" className="w-full h-11 rounded-xl border border-[#E2E8F0] bg-white pl-9 pr-3 text-[16px] md:text-sm" data-testid="patient-list-search" /></div>
      <div className="flex items-center gap-2 overflow-x-auto no-scrollbar">
        {FILTERS.map(([k, l]) => <button key={k} type="button" onClick={() => setFilter(k)} className={`shrink-0 whitespace-nowrap min-h-[40px] px-4 rounded-full text-sm font-semibold ${filter === k ? "bg-[#0B3A5C] text-white" : "bg-white border border-[#E2E8F0] text-[#0B3A5C]"}`} data-testid={`patient-list-filter-${k}`}>{l}</button>)}
      </div>
      <p className="text-sm text-[#5F7085]" data-testid="patient-list-count">{data ? `${data.total} patient${data.total > 1 ? "s" : ""}${filter === "all" && !q ? " dans votre cabinet" : ""}` : ""}</p>
      {!data ? <Loader2 className="w-5 h-5 animate-spin text-[#1F5FD1]" /> : data.items.length === 0 ? <p className="text-sm text-[#5F7085]" data-testid="patient-list-none">Aucun patient ne correspond.</p> : <>
        <div className="hidden md:block bg-white rounded-2xl border border-[#E2E8F0] overflow-hidden">
          <table className="w-full text-sm" data-testid="patient-list-table"><thead className="bg-[#F7F9FB] text-left text-[#5F7085]"><tr>{["Patient", "Âge", "Téléphone", "Dernière visite", "Prochain rendez-vous", ""].map((h) => <th key={h} className="px-3 py-2 font-medium">{h}</th>)}</tr></thead>
            <tbody>{data.items.map((p) => (
              <tr key={p.id} onClick={() => open(p)} className="border-t border-[#EEF1F5] hover:bg-[#F5F8FE] cursor-pointer" data-testid={`patient-row-${p.id}`}>
                <td className="px-3 py-2.5"><span className="inline-flex items-center gap-2"><span className="w-8 h-8 rounded-full bg-[#E8EEF9] text-[#1F5FD1] text-xs font-bold flex items-center justify-center">{initials(p.name)}</span><span className="font-semibold text-[#0B3A5C]">{titleName(p.name)}</span></span></td>
                <td className="px-3 py-2.5 text-[#0B3A5C]">{age(p)}{p.birth_date_approx ? " (env.)" : ""}</td>
                <td className="px-3 py-2.5 text-[#5F7085] font-mono-num">{p.phone_masked}</td>
                <td className="px-3 py-2.5 text-[#0B3A5C]">{p.last_visit ? dayLabel(p.last_visit) : "Aucune"}</td>
                <td className="px-3 py-2.5">{p.next_appointment ? <span className="rounded-full bg-[#E8EEF9] text-[#1F5FD1] text-xs font-semibold px-2.5 py-1">{nextLabel(p.next_appointment)}</span> : <span className="text-[#5F7085]">Aucun</span>}</td>
                <td className="px-3 py-2.5 text-[#1F5FD1] font-semibold whitespace-nowrap">Ouvrir</td>
              </tr>))}</tbody></table>
        </div>
        <ul className="md:hidden space-y-2">{data.items.map((p) => (
          <li key={p.id}><button type="button" onClick={() => open(p)} className="w-full text-left bg-white rounded-2xl border border-[#E2E8F0] p-3 flex items-center gap-3" data-testid={`patient-card-${p.id}`}>
            <span className="w-10 h-10 rounded-full bg-[#E8EEF9] text-[#1F5FD1] text-sm font-bold flex items-center justify-center shrink-0">{initials(p.name)}</span>
            <span className="flex-1 min-w-0"><span className="flex items-center gap-1.5 font-semibold text-[#0B3A5C]"><span className="truncate">{titleName(p.name)}</span></span>
              <span className="block text-[12.5px] text-[#5B6E85]" data-testid={`patient-card-last-${p.id}`}>Dernière visite : {p.last_visit ? dayLabel(p.last_visit) : "Aucune"}</span>
              {p.next_appointment && <span className="inline-block mt-0.5 rounded-full bg-[#E8EEF9] text-[#1F5FD1] text-xs font-semibold px-2 py-0.5">{nextLabel(p.next_appointment)}</span>}</span>
            <span className="text-[13px] text-[#5B6E85] whitespace-nowrap">{age(p)}</span><span className="text-sm font-semibold text-[#1F5FD1]">Ouvrir</span></button></li>))}</ul>
        {data.has_more && <button type="button" onClick={loadMore} disabled={more} className="w-full min-h-[44px] rounded-xl border border-[#E2E8F0] bg-white text-sm font-semibold text-[#0B3A5C]" data-testid="patient-list-more">{more ? <Loader2 className="w-4 h-4 animate-spin mx-auto" /> : "Voir plus"}</button>}
      </>}
    </div>
  );
};
