import { useNavigate } from "react-router-dom";
import { useUnread, useNavInfo, useStaffLogout } from "@/components/doctor/DoctorSideNav";

// Panneau « Plus » du médecin sur téléphone : monte du bas.
export const MoreSheet = ({ open, onClose }) => {
  const navigate = useNavigate();
  const unread = useUnread();
  const info = useNavInfo();
  const out = useStaffLogout();
  if (!open) return null;
  const go = (v) => { onClose(); navigate(`/medecin?v=${v}`); };
  const items = [
    ["Documents", () => go("docs"), info.todo ? `${info.todo} à signer` : "", "docs"],
    unread.enabled && ["Messages", () => go("messages"), unread.count ? `${unread.count} non lu${unread.count > 1 ? "s" : ""}` : "", "messages"],
    ["Statistiques", () => go("stats"), "", "stats"],
    ["Mon cabinet", () => go("cabinet"), "", "cabinet"],
    ["Aide et raccourcis", () => { onClose(); window.dispatchEvent(new Event("docsoins:help")); }, "", "help"],
    ["Déconnexion", () => { onClose(); out(); }, "", "logout"],
  ].filter(Boolean);
  return (
    <div className="fixed inset-0 z-50 bg-[#0B3A5C]/45 flex items-end md:hidden" onClick={onClose} data-testid="more-sheet">
      <div className="w-full bg-white rounded-t-[22px] px-[18px] pt-3.5 pb-[90px] flex flex-col gap-1 animate-in slide-in-from-bottom duration-200 text-[#0B3A5C]" onClick={(e) => e.stopPropagation()}>
        <div className="w-[42px] h-1 rounded bg-[#D5DEEA] mx-auto mb-2.5" />
        {items.map(([label, fn, badge, k]) => (
          <button key={k} type="button" onClick={fn} className="flex items-center gap-3 w-full text-left text-[15.5px] font-semibold px-1.5 py-3 min-h-[52px] border-b border-[#EEF2F6]" data-testid={`more-sheet-${k}`}>
            <span className="flex-1">{label}</span>
            {badge && <span className="rounded-full bg-[#FFF4DC] text-[#6E5110] text-[12.5px] font-semibold px-2.5 py-1" data-testid={`more-sheet-${k}-badge`}>{badge}</span>}
            <span className="text-[#5B6E85]">›</span>
          </button>
        ))}
        <button type="button" onClick={onClose} className="mt-2.5 min-h-[44px] rounded-xl border-[1.5px] border-[#C4D2E4] bg-white text-sm font-semibold" data-testid="more-sheet-close">Fermer</button>
      </div>
    </div>
  );
};
