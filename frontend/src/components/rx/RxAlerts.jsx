import { AlertTriangle, Info } from "lucide-react";

export const RxInteractionsNote = ({ configured }) => (configured ? null : (
  <p className="flex items-center gap-1.5 text-xs text-[#5F7085] mb-3" data-testid="rx-interactions-disabled">
    <Info className="w-3.5 h-3.5 shrink-0" />Vérification automatique des interactions bientôt disponible.
  </p>
));

// Alertes non bloquantes : le médecin coche « J'ai pris connaissance » pour continuer.
export const RxAlerts = ({ alerts, acked, onAck }) => (alerts.length ? (
  <div className="space-y-2 mb-4" data-testid="rx-alerts">
    {alerts.map((a) => (
      <div key={a.id} className="rounded-xl border border-[#F2C94C] bg-[#FFF8E6] p-3" data-testid={`rx-alert-${a.type}`}>
        <p className="flex gap-2 text-sm text-[#0B3A5C] font-medium"><AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-[#B45309]" />{a.message}</p>
        <label className="flex items-center gap-2 min-h-[44px] text-sm text-[#0B3A5C]">
          <input type="checkbox" className="w-5 h-5 accent-[#1F5FD1]" checked={acked.includes(a.id)} onChange={(e) => onAck(a.id, e.target.checked)} data-testid={`rx-alert-ack-${a.type}`} />
          J&apos;ai pris connaissance
        </label>
      </div>
    ))}
  </div>
) : null);
