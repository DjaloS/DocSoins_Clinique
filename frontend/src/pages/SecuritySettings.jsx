import { useCallback, useEffect, useState } from "react";
import { MonitorSmartphone, Trash2, LogOut } from "lucide-react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import { formatDateFr } from "@/lib/format";
import { TwoFactorCard } from "@/components/TwoFactorCard";

// Paramètres du compte : appareils de confiance (30 jours sans code Google Authenticator).
export default function SecuritySettings({ noMfa = false }) {
  const [items, setItems] = useState(null);
  const load = useCallback(() => api.get("/auth/devices").then(({ data }) => setItems(data.items)).catch(() => setItems([])), []);
  useEffect(() => { load(); }, [load]);

  const remove = async (id) => {
    try { await api.delete(`/auth/devices/${id}`); toast.success("Appareil retiré"); load(); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
  };
  const revokeAll = async () => {
    if (!window.confirm("Retirer tous les appareils et vous déconnecter partout, y compris ici ?")) return;
    await api.post("/auth/devices/revoke-all");
    window.location.assign("/login");
  };

  return (
    <div className="max-w-xl space-y-4">
    {!noMfa && <TwoFactorCard />}
    <div className="bg-white rounded-2xl border border-[#E2E8F0] p-4 sm:p-6" data-testid="security-settings">
      <h1 className="font-heading font-bold text-xl text-[#0B3A5C] flex items-center gap-2"><MonitorSmartphone className="w-5 h-5 text-[#1F5FD1]" />Appareils de confiance</h1>
      <p className="text-sm text-[#5B6B7A] mt-1 mb-4">Sur ces appareils, le code Google Authenticator n&apos;est pas redemandé pendant 30 jours (si la double authentification est activée). Changer de mot de passe ou de téléphone les retire tous.</p>
      {items === null && <p className="text-sm text-[#5B6B7A]">Chargement…</p>}
      {items?.length === 0 && <p className="text-sm text-[#5B6B7A]" data-testid="devices-empty">Aucun appareil de confiance.</p>}
      <ul className="space-y-2 mb-4">
        {(items || []).map((d) => (
          <li key={d.id} className="flex items-center gap-3 rounded-xl border border-[#E2E8F0] p-3" data-testid={`device-${d.id}`}>
            <div className="flex-1 min-w-0 text-sm">
              <p className="font-medium text-[#0B3A5C]">{d.device} · {d.browser}{d.current && <span className="ml-2 inline-block whitespace-nowrap text-[11px] bg-[#E6F2EC] text-[#1F5FD1] rounded-full px-2 py-0.5">Cet appareil</span>}</p>
              <p className="text-xs text-[#5B6B7A]">Dernière connexion : {formatDateFr(d.last_used_at)} · expire le {formatDateFr(d.expires_at)}</p>
            </div>
            <button type="button" onClick={() => remove(d.id)} className="inline-flex items-center gap-1 px-3 min-h-[44px] rounded-xl border border-[#E2E8F0] text-sm text-[#C92A2A]" data-testid={`device-remove-${d.id}`}><Trash2 className="w-4 h-4" />Retirer</button>
          </li>
        ))}
      </ul>
      <button type="button" onClick={revokeAll} className="inline-flex items-center gap-2 px-4 min-h-[48px] rounded-xl bg-[#C92A2A] text-white text-sm" data-testid="devices-revoke-all"><LogOut className="w-4 h-4" />Déconnecter tous les appareils</button>
    </div>
    </div>
  );
}
