import { useEffect, useState } from "react";
import { KeyRound } from "lucide-react";
import api from "@/lib/api";

// Espace patient : code de présence demandé par l'accueil du cabinet.
export const PresenceCode = () => {
  const [items, setItems] = useState([]);
  useEffect(() => {
    const load = () => api.get("/walkin/my-code").then(({ data }) => setItems(data.items)).catch(() => {});
    load();
    const t = setInterval(load, 30000);
    return () => clearInterval(t);
  }, []);
  if (!items.length) return null;
  return (
    <div className="rounded-2xl border border-[#0A6E4F] bg-[#E6F4EE] p-4 mb-6" data-testid="presence-code">
      {items.map((c) => (
        <p key={c.expires_at} className="text-sm text-[#1A2E26] flex flex-wrap items-center gap-2">
          <KeyRound className="w-4 h-4 text-[#0A6E4F]" />Code de présence pour {c.doctor_name} :
          <span className="font-mono-num text-2xl font-bold tracking-[0.3em] text-[#0A6E4F]" data-testid="presence-code-value">{c.code}</span>
          <span className="text-xs text-[#5A6E65]">À donner uniquement à l&apos;accueil du cabinet. Valable jusqu&apos;à {new Date(c.expires_at).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" })}.</span>
        </p>
      ))}
    </div>
  );
};
