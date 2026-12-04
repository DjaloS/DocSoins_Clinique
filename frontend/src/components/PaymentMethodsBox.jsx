import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Eye, Wallet, CheckCircle2, AlertCircle } from "lucide-react";
import api from "@/lib/api";

// Encadré compact « Visibilité dans l'annuaire » : statut sur une ligne, ce qui manque en liens.
export const PaymentMethodsBox = ({ profile }) => {
  const [v, setV] = useState(null);
  useEffect(() => { api.get("/doctors/visibility/me").then(({ data }) => setV(data)).catch(() => {}); }, [profile]);
  if (!v) return null;
  return (
    <div className="bg-white rounded-2xl border border-[#E2E8F0] px-4 py-2.5 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm" data-testid="directory-visibility-box">
      <span className="inline-flex items-center gap-1.5 font-medium text-[#0B3A5C]"><Eye className="w-4 h-4 text-[#1F5FD1]" />Annuaire :</span>
      {v.visible ? <span className="inline-flex items-center gap-1.5 text-[#0B3A5C]" data-testid="visibility-ok"><CheckCircle2 className="w-4 h-4 text-[#1F5FD1]" />profil visible</span> : (
        <span className="inline-flex flex-wrap items-center gap-x-3 gap-y-1" data-testid="visibility-missing">
          {v.missing.map((m) => (
            <span key={m.key} className="inline-flex items-center gap-1 text-[#8A5A00]"><AlertCircle className="w-4 h-4 shrink-0" />
              {m.link ? <Link to={m.link} className="underline" data-testid={`visibility-fix-${m.key}`}>{m.label}</Link> : m.label}</span>
          ))}
        </span>
      )}
      {profile.is_verified_by_admin && (
        <Link to="/encaissement" className="inline-flex items-center gap-1.5 text-[#1F5FD1] underline min-h-[44px]" data-testid="visibility-payout-link"><Wallet className="w-4 h-4" />
          {v.payout_status === "COMPLETE" ? "Mes moyens d'encaissement" : "Ajoutez vos moyens d'encaissement"}</Link>
      )}
    </div>
  );
};
