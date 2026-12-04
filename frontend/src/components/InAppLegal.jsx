import { useNavigate } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { LEGAL_PAGES } from "@/lib/legalContent";
import { withTrial } from "@/lib/format";
import { useConfig } from "@/context/ConfigContext";

const PATHS = { aide: "/aide", conditions: "/conditions-utilisation", confidentialite: "/politique-confidentialite" };

// Aide et textes légaux affichés dans l'espace connecté (même en-tête, menu du bas, sans pied de page).
export const InAppLegal = ({ page, base }) => {
  const navigate = useNavigate();
  const { config } = useConfig();
  const p = LEGAL_PAGES[PATHS[page]];
  if (!p) return null;
  return (
    <div className="max-w-3xl" data-testid={`inapp-legal-${page}`}>
      <button type="button" onClick={() => (window.history.length > 1 ? navigate(-1) : navigate(base.replace(/[?&]\w+=$/, "")))} className="inline-flex items-center gap-1.5 min-h-[44px] text-sm font-medium text-[#1F5FD1]" data-testid="inapp-legal-back"><ArrowLeft className="w-4 h-4" />Retour</button>
      <h1 className="font-heading text-[21px] sm:text-3xl font-bold text-[#0B3A5C]" data-testid="inapp-legal-title">{p.title}</h1>
      <p className="mt-1 text-xs text-[#5B6B7A]">Dernière mise à jour : {p.updated}</p>
      {page !== "aide" && <div className="flex gap-2 mt-3">
        {[["conditions", "Conditions"], ["confidentialite", "Confidentialité"]].map(([k, l]) => (
          <button key={k} type="button" onClick={() => navigate(`${base}${k}`, { replace: true })} className={`min-h-[44px] px-4 rounded-xl text-sm font-semibold ${k === page ? "bg-[#1F5FD1] text-white" : "border border-[#E2E8F0] bg-white text-[#0B3A5C]"}`} data-testid={`inapp-legal-tab-${k}`}>{l}</button>))}
      </div>}
      <div className="mt-4 bg-white rounded-2xl border border-[#E2E8F0] p-4 sm:p-6 space-y-5">
        {p.sections.map(([h, body], i) => (
          <section key={h}><h2 className="font-heading font-semibold text-[#0B3A5C] text-base">{i + 1}. {h}</h2><p className="mt-1.5 text-sm text-[#5B6B7A] leading-relaxed">{withTrial(body, config.trial_days)}</p></section>
        ))}
      </div>
    </div>
  );
};

export const LEGAL_TABS = ["aide", "conditions", "confidentialite"];
