import { DoorOpen } from "lucide-react";
import { titleName, hFmt } from "@/lib/format";

const today = () => new Date().toISOString().slice(0, 10);

// Salle d'attente : patients du jour au statut « Arrivé » (dont les « Sans rendez-vous »).
export const WaitingRoom = ({ appts, onOpen, onSelect }) => {
  const list = appts.filter((a) => a.status === "ARRIVED" && a.date === today());
  if (list.length === 0) return <p className="text-sm text-[#5F7085] bg-[#F4F6F8] rounded-xl px-4 py-3 mb-3" data-testid="waiting-room-empty">Salle d&apos;attente : aucun patient</p>;
  return (
    <section className="bg-white rounded-2xl border border-[#1F5FD1]/30 p-4 mb-6" data-testid="waiting-room">
      <h3 className="font-heading font-semibold text-[#0B3A5C] flex items-center gap-2 mb-2"><DoorOpen className="w-4 h-4 text-[#1F5FD1]" />Salle d&apos;attente ({list.length})</h3>
      <ul className="space-y-1.5">
        {list.map((a) => (
          <li key={a.id} className="flex items-center gap-2 border-t border-[#F1F4F2] pt-1.5" data-testid={`waiting-${a.id}`}>
            <div className="flex-1 min-w-0">
              <p className="text-sm font-medium text-[#0B3A5C] truncate">{titleName(a.patient_name)}</p>
              <p className="text-xs text-[#5A6E65]">Arrivé à <span className="font-mono-num">{hFmt(a.start_time)}</span>{a.type === "WALK_IN" ? " · Sans rendez-vous" : ""} · {a.payment_status === "PAID" ? "Payé" : "À encaisser"}</p>
            </div>
            {onSelect && a.payment_status !== "PAID" && <button type="button" onClick={() => onSelect(a)} className="px-3 min-h-[44px] rounded-xl border border-[#E2E8F0] text-sm" data-testid={`waiting-pay-${a.id}`}>Encaisser</button>}
            {onOpen && <button type="button" onClick={() => onOpen(a)} className="px-3 min-h-[44px] rounded-xl bg-[#1F5FD1] text-white text-sm" data-testid={`waiting-open-${a.id}`}>Consultation</button>}
          </li>
        ))}
      </ul>
    </section>
  );
};
