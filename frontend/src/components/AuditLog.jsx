import { useEffect, useState } from "react";
import api, { formatApiErrorDetail } from "@/lib/api";
import { ShieldAlert, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";

const ACTIONS = {
  ADD_TEAM: { label: "Ajout membre", cls: "bg-[#E8EEF9] text-[#1F5FD1]" },
  SECRETARIAT_OPTION: { label: "Option Secrétariat", cls: "bg-[#E8EEF9] text-[#1F5FD1]" },
  PLAN_UPDATE: { label: "Formule modifiée", cls: "bg-[#E8EEF9] text-[#1F5FD1]" },
  ONMG_REMINDER: { label: "Relance n° d'Ordre", cls: "bg-[#FFE7B0] text-[#0B3A5C]" },
  REVOKE_TEAM: { label: "Révocation", cls: "bg-[#FDE8E8] text-[#C92A2A]" },
  APPROVE_DOCTOR: { label: "Validation médecin", cls: "bg-[#E8EEF9] text-[#1F5FD1]" },
  CHANGE_PASSWORD: { label: "Mot de passe", cls: "bg-[#FFF1DC] text-[#B45309]" },
  PATIENT_SEARCH: { label: "Recherche patient", cls: "bg-[#EEF1F5] text-[#0B3A5C]" },
  SEARCH_LIMIT: { label: "Alerte : recherches en masse", cls: "bg-[#FDE8E8] text-[#C92A2A]" },
};
const fmt = (iso) => new Date(iso).toLocaleString("fr-FR", { dateStyle: "short", timeStyle: "medium" });

// Journal d'audit SecOps, visible uniquement par le Super Admin racine.
export const AuditLog = () => {
  const [items, setItems] = useState(null);
  const [error, setError] = useState("");
  const load = () => {
    setError("");
    api.get("/v1/admin/audit-logs").then(({ data }) => setItems(data.items))
      .catch((e) => { setItems([]); setError(formatApiErrorDetail(e.response?.data?.detail)); });
  };
  useEffect(load, []);

  return (
    <section className="bg-white rounded-2xl border border-[#E2E8F0] p-4 sm:p-6" data-testid="audit-log-section">
      <div className="flex items-center justify-between gap-3 mb-4">
        <h2 className="font-heading font-semibold text-[#0B3A5C] text-base md:text-lg flex items-center gap-2"><ShieldAlert className="w-5 h-5 text-[#C92A2A]" />Journal des actions sensibles</h2>
        <Button variant="outline" size="sm" onClick={load} data-testid="audit-refresh-btn"><RefreshCw className="w-4 h-4 sm:mr-1.5" /><span className="hidden sm:inline">Actualiser</span></Button>
      </div>
      {error && <p className="text-sm text-[#C92A2A] mb-3" data-testid="audit-error">{error}</p>}
      <div className="w-full overflow-x-auto -mx-1 px-1" data-testid="audit-table-scroll">
        <table className="min-w-[760px] w-full text-sm" data-testid="audit-table">
          <thead>
            <tr className="text-left text-xs uppercase tracking-wider text-[#5B6B7A] border-b border-[#E2E8F0]">
              <th className="py-3 pr-4 font-medium">Date &amp; Heure</th><th className="py-3 pr-4 font-medium">Acteur</th>
              <th className="py-3 pr-4 font-medium">Action</th><th className="py-3 pr-4 font-medium">Cible</th><th className="py-3 font-medium">Détails</th>
            </tr>
          </thead>
          <tbody>
            {items === null && <tr><td colSpan={5} className="py-6 text-center text-[#5B6B7A]">Chargement…</td></tr>}
            {items?.length === 0 && !error && <tr><td colSpan={5} className="py-6 text-center text-[#5B6B7A]" data-testid="audit-empty">Aucune action enregistrée.</td></tr>}
            {items?.map((l) => {
              const a = ACTIONS[l.action_type] || { label: l.action_type, cls: "bg-[#F4F6F8] text-[#5B6B7A]" };
              return (
                <tr key={l.id} className="border-b border-[#F1F4F8] last:border-0 align-top" data-testid={`audit-row-${l.id}`}>
                  <td className="py-3 pr-4 whitespace-nowrap font-mono-num text-xs text-[#0B3A5C]">{fmt(l.created_at)}</td>
                  <td className="py-3 pr-4"><div className="font-medium text-[#0B3A5C]">{l.actor_name || "Système"}</div><div className="text-xs text-[#5B6B7A]">{l.actor_email}</div></td>
                  <td className="py-3 pr-4 whitespace-nowrap"><span className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-semibold ${a.cls}`} data-testid={`audit-action-${l.id}`}>{a.label}</span></td>
                  <td className="py-3 pr-4 text-xs max-w-[200px]" title={l.target_id || ""}>{l.target_name && <div className="font-medium text-[#0B3A5C] text-sm" data-testid="audit-target-name">{l.target_name}</div>}<div className="font-mono-num text-[#5F7085] truncate">{l.target_id || "Aucune"}</div></td>
                  <td className="py-3 text-[#0B3A5C] min-w-[240px]">{l.details}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
};
