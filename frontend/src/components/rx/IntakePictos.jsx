import { Sunrise, Sun, Sunset, Moon } from "lucide-react";
import { SLOTS } from "@/lib/posology";

const ICONS = { morning: [Sunrise, "#E0A100"], noon: [Sun, "#F0A000"], evening: [Sunset, "#E66E28"], bedtime: [Moon, "#283C78"] };

// Pictogrammes de prise pour les patients qui lisent peu.
export const IntakePictos = ({ intakes, testId }) => (
  <div className="grid grid-cols-4 gap-1 max-w-xs" data-testid={testId}>
    {SLOTS.map(({ k, label }) => {
      const [Icon, color] = ICONS[k];
      const n = Number(intakes?.[k]) || 0;
      return (
        <div key={k} className={`flex flex-col items-center rounded-lg py-1.5 ${n ? "bg-[#F6FAF7]" : "opacity-35"}`}>
          <Icon className="w-6 h-6" style={{ color: n ? color : "#9AA5A0" }} aria-hidden="true" />
          <span className="font-bold text-sm text-[#1A2E26]">{n ? String(n).replace(".", ",") : "0"}</span>
          <span className="flex gap-0.5 h-2">{Array.from({ length: Math.min(Math.ceil(n), 4) }).map((_, i) => <span key={i} className="w-2.5 h-1.5 rounded-sm bg-[#0A6E4F]" />)}</span>
          <span className="text-[10px] text-[#5A6E65]">{label}</span>
        </div>
      );
    })}
  </div>
);
