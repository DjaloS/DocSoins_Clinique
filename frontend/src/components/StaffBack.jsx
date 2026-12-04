import { useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "@/context/AuthContext";

const MAIN = { doctor: ["/medecin", ["", "today", "agenda", "patients", "dmp", "caisse", "messages", "stats", "cabinet", "plus", "docs", "equipe", "aide", "conditions", "confidentialite", "mentions", "clinic-consult", "clinic-suivi", "clinic-echanges"], "v"],
  secretary: ["/caisse", ["", "today", "week", "patients", "caisse", "docs", "messages", "plus", "securite", "aide", "conditions", "confidentialite", "mentions"], "tab"] };

// « ← Retour » sur toute page de l'espace médecin ou secrétariat hors menu principal.
export const StaffBack = () => {
  const { user } = useAuth();
  const { pathname, search } = useLocation();
  const navigate = useNavigate();
  const m = MAIN[user?.role];
  if (!m) return null;
  const q = new URLSearchParams(search);
  if (q.get("apercu") === "1" || q.get("from") === "plus") return null;
  if (pathname === m[0] && m[1].includes(q.get(m[2]) || "")) return null;
  const back = () => (window.history.state?.idx > 0 ? navigate(-1) : navigate(m[0]));
  return <button type="button" onClick={back} className="inline-flex items-center min-h-[40px] text-sm font-semibold text-[#1F5FD1] mb-2" data-testid="staff-back">← Retour</button>;
};
