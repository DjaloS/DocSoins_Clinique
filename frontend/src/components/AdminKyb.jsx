import { useEffect, useState } from "react";
import api, { formatApiErrorDetail } from "@/lib/api";
import { formatGNF, titleName } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { AdminReviewsPanel } from "@/components/Reviews";
import { toast } from "sonner";

const STATUS = {
  PENDING: { label: "En attente", cls: "bg-[#FFF1DC] text-[#B45309]" },
  VALIDATED: { label: "Validé", cls: "bg-[#E8EEF9] text-[#1F5FD1]" },
  SUSPENDED: { label: "Suspendu", cls: "bg-[#FDE8E8] text-[#C92A2A]" },
};

// Console d'onboarding KYB : statut, champs manquants pour l'annuaire, suspension.
export const AdminKyb = () => {
  const [items, setItems] = useState(null);
  const [filter, setFilter] = useState("ALL");
  const load = () => api.get("/admin/kyb").then(({ data }) => setItems(data.items)).catch(() => setItems([]));
  useEffect(() => { load(); }, []);

  const suspend = async (d, suspended) => {
    try { await api.post(`/admin/doctors/${d.id}/suspend`, { suspended }); toast.success(suspended ? "Praticien suspendu" : "Praticien réactivé"); load(); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
  };
  const approve = async (d) => {
    try { await api.post(`/v1/admin/doctors/${d.id}/approve`); toast.success("Compte validé"); load(); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
  };
  const shown = (items || []).filter((d) => filter === "ALL" || d.kyb_status === filter);

  return (
    <div className="space-y-6">
      <section className="bg-white rounded-2xl border border-[#E2E8F0] p-4 sm:p-6" data-testid="kyb-console">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <h2 className="font-heading font-semibold text-[#0B3A5C] text-base md:text-lg">Vérification des cabinets</h2>
          <div className="flex flex-wrap gap-2">{["ALL", "PENDING", "VALIDATED", "SUSPENDED"].map((k) => (
            <button key={k} onClick={() => setFilter(k)} className={`min-h-[40px] px-3 rounded-full text-xs font-semibold border ${filter === k ? "bg-[#1F5FD1] text-white border-[#1F5FD1]" : "border-[#E2E8F0] text-[#5B6B7A]"}`} data-testid={`kyb-filter-${k}`}>
              {k === "ALL" ? "Tous" : STATUS[k].label}
            </button>))}</div>
        </div>
        <div className="overflow-x-auto">
          <table className="min-w-[720px] w-full text-sm">
            <thead><tr className="text-left text-xs uppercase tracking-wider text-[#5B6B7A] border-b border-[#E2E8F0]">
              <th className="py-3 pr-4">Praticien</th><th className="py-3 pr-4">Tarif</th><th className="py-3 pr-4">Statut</th><th className="py-3 pr-4">Annuaire</th><th className="py-3">Actions</th>
            </tr></thead>
            <tbody>{shown.map((d) => (
              <tr key={d.id} className="border-b border-[#F1F4F8] last:border-0" data-testid={`kyb-row-${d.id}`}>
                <td className="py-3 pr-4"><div className="font-medium text-[#0B3A5C]">{titleName(d.name)}</div><div className="text-xs text-[#5B6B7A]">{d.specialty || "Spécialité non renseignée"} · {d.district || "Quartier non renseigné"}</div></td>
                <td className="py-3 pr-4 font-mono-num whitespace-nowrap">{formatGNF(d.consultation_fee_gnf || 0)}</td>
                <td className="py-3 pr-4"><span className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-semibold ${STATUS[d.kyb_status].cls}`} data-testid={`kyb-status-${d.id}`}>{STATUS[d.kyb_status].label}</span></td>
                <td className="py-3 pr-4 text-xs" data-testid={`kyb-missing-${d.id}`}>{d.visibility === "PENDING" ? <span className="text-[#B45309]">En attente de validation</span> : d.visibility === "VISIBLE" ? <span className="text-[#1F5FD1] font-semibold">Visible</span> : <span className="text-[#B45309]">Incomplet{d.missing.length ? ` : manque ${d.missing.join(", ")}` : ""}</span>}</td>
                <td className="py-3 flex flex-wrap gap-2">
                  {d.kyb_status === "PENDING" && <Button className="min-h-[48px] bg-[#1F5FD1] hover:bg-[#0B3A5C]" onClick={() => approve(d)} data-testid={`kyb-validate-${d.id}`}>Valider le compte</Button>}
                  {d.kyb_status === "SUSPENDED"
                    ? <Button variant="outline" className="min-h-[48px]" onClick={() => suspend(d, false)} data-testid={`kyb-reactivate-${d.id}`}>Réactiver</Button>
                    : <Button variant="outline" className="min-h-[48px] border-[#C92A2A] text-[#C92A2A]" onClick={() => suspend(d, true)} data-testid={`kyb-suspend-${d.id}`}>Suspendre</Button>}
                </td>
              </tr>))}</tbody>
          </table>
        </div>
        <p className="text-xs text-[#5B6B7A] mt-3">Les nouvelles demandes s'approuvent dans l'onglet « Inscriptions à vérifier ».</p>
      </section>
      <AdminReviewsPanel />
    </div>
  );
};
