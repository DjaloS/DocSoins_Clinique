import { useState } from "react";
import { formatGNF } from "@/lib/format";

// Positions relatives approximatives des quartiers sur la presqu'île de Conakry.
const COORDS = {
  Kaloum: { x: 14, y: 80 },
  Dixinn: { x: 28, y: 68 },
  Matam: { x: 34, y: 76 },
  "Landréah": { x: 40, y: 60 },
  Ratoma: { x: 52, y: 50 },
  "Kipé": { x: 58, y: 42 },
  Nongo: { x: 64, y: 34 },
  Matoto: { x: 68, y: 62 },
  "Dubréka": { x: 82, y: 26 },
  Coyah: { x: 86, y: 72 },
};

export default function DistrictMap({ data = [] }) {
  const [active, setActive] = useState(null);
  const mapped = data.filter((d) => COORDS[d.quartier]);
  const others = data.filter((d) => !COORDS[d.quartier]);
  const max = Math.max(1, ...mapped.map((d) => d.montant));
  const radius = (m) => 3 + 9 * Math.sqrt(m / max);
  const activeItem = data.find((d) => d.quartier === active);

  return (
    <div data-testid="district-map">
      <div className="relative rounded-xl overflow-hidden border border-[#E2E8F0]">
        <svg viewBox="0 0 100 100" className="w-full h-auto" style={{ aspectRatio: "1 / 1" }}>
          <rect x="0" y="0" width="100" height="100" fill="#E3F0FB" />
          {/* Silhouette stylisée de la presqu'île */}
          <path
            d="M6 86 Q20 64 34 70 Q46 54 56 46 Q68 34 80 20 Q92 24 92 40 Q88 70 70 82 Q40 96 6 86 Z"
            fill="#E8EFFC" stroke="#C9D7F2" strokeWidth="0.6"
          />
          {mapped.map((d) => {
            const c = COORDS[d.quartier];
            const r = radius(d.montant);
            const isActive = active === d.quartier;
            return (
              <g key={d.quartier}
                 onMouseEnter={() => setActive(d.quartier)}
                 onMouseLeave={() => setActive(null)}
                 onClick={() => setActive(d.quartier)}
                 style={{ cursor: "pointer" }}
                 data-testid={`district-bubble-${d.quartier}`}>
                <circle cx={c.x} cy={c.y} r={r + (isActive ? 2 : 0)} fill="#1F5FD1"
                        fillOpacity={isActive ? 0.92 : 0.6} stroke="#fff" strokeWidth="0.8" />
                <text x={c.x} y={c.y - r - 1.5} textAnchor="middle" fontSize="3.1" fill="#0B3A5C" fontWeight="600">
                  {d.quartier}
                </text>
              </g>
            );
          })}
        </svg>
        {activeItem && (
          <div className="absolute top-2 left-2 bg-white/95 backdrop-blur rounded-lg px-3 py-1.5 shadow border border-[#E2E8F0]" data-testid="district-tooltip">
            <div className="text-xs text-[#5A6E65]">{activeItem.quartier}</div>
            <div className="font-mono-num font-bold text-[#0A6E4F] text-sm">{formatGNF(activeItem.montant)}</div>
          </div>
        )}
      </div>
      <p className="text-[10px] text-[#5A6E65] mt-2">Survolez un quartier. La taille de la bulle est proportionnelle aux revenus.</p>
      {others.length > 0 && (
        <p className="text-[10px] text-[#9A6D00] mt-1">
          Non géolocalisé : {others.map((o) => `${o.quartier} (${formatGNF(o.montant)})`).join(", ")}
        </p>
      )}
    </div>
  );
}
