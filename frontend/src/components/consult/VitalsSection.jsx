import { useState } from "react";
import { ResponsiveContainer, LineChart, Line, XAxis, YAxis, Tooltip, CartesianGrid } from "recharts";
import { inp } from "@/components/consult/ConsultLayout";
import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet";

const FIELDS = [["tension", "Tension", "mmHg", "text"], ["temperature", "Température", "°C", "decimal"], ["pouls", "Pouls", "/min", "decimal"],
  ["poids", "Poids", "kg", "decimal"], ["taille", "Taille", "cm", "decimal"], ["spo2", "Saturation", "%", "decimal"], ["glycemie", "Glycémie", "g/L", "decimal"]];
const OTHER = [["perimetre_cranien", "Périmètre crânien", "cm", "decimal"], ["freq_resp", "Fréquence respiratoire", "/min", "decimal"]];
const num = (v) => { const n = parseFloat(String(v ?? "").replace(",", ".")); return Number.isFinite(n) ? n : null; };
export const bmi = (v = {}) => { const p = num(v.poids); const t = num(v.taille); return p && t ? Math.round((p / (t / 100) ** 2) * 10) / 10 : null; };
const METRICS = [["tension", "Tension (syst.)", (x) => num(String(x || "").split("/")[0])], ["poids", "Poids", num], ["temperature", "Température", num]];

const Curve = ({ history }) => {
  const [m, setM] = useState("tension");
  const [, , pick] = METRICS.find(([k]) => k === m);
  const data = history.map((h) => ({ date: (h.date || "").slice(5, 10).split("-").reverse().join("/"), v: pick(h[m]) })).filter((d) => d.v !== null);
  return (
    <div className="mt-4" data-testid="vitals-curve">
      <div className="flex flex-wrap gap-2">
        {METRICS.map(([k, l]) => <button key={k} type="button" onClick={() => setM(k)} className={`px-3 min-h-[40px] rounded-full border text-[13px] font-semibold ${m === k ? "bg-[#0B3A5C] text-white border-[#0B3A5C]" : "bg-white border-[#DCE4EE] text-[#0B3A5C]"}`} data-testid={`vitals-metric-${k}`}>{l}</button>)}
      </div>
      {data.length < 2 ? <p className="text-sm text-[#5B6E85] mt-3" data-testid="vitals-curve-empty">Pas encore assez de mesures pour tracer une courbe ({data.length}/2).</p> : (
        <div className="h-[220px] mt-3"><ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ left: -18, right: 8, top: 8 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#EEF2F6" />
            <XAxis dataKey="date" fontSize={11} />
            <YAxis fontSize={11} domain={["auto", "auto"]} />
            <Tooltip />
            <Line type="monotone" dataKey="v" stroke="#1F5FD1" strokeWidth={2} dot={{ r: 3 }} isAnimationActive={false} />
          </LineChart>
        </ResponsiveContainer></div>
      )}
    </div>
  );
};

const Field = ({ k, l, u, mode, vitals, onChange }) => (
  <label className="text-[13px] font-semibold">{l} <span className="font-normal text-[#8A9AAE]">{u}</span>
    <input className={`${inp} mt-1.5 font-semibold placeholder:font-normal placeholder:text-[#9AA9BA]`} inputMode={mode} placeholder="Non mesuré" value={vitals[k] || ""} onChange={(e) => onChange({ ...vitals, [k]: e.target.value })} data-testid={`dmp-vital-${k}`} /></label>
);

// Étape Constantes : grille de 3 colonnes, IMC calculé, autres mesures repliées, évolution dans un panneau.
export const VitalsSection = ({ vitals, history = [], onChange }) => {
  const imc = bmi(vitals);
  const [open, setOpen] = useState(false);
  return (
    <>
      <div className="grid grid-cols-2 md:grid-cols-3 gap-3" data-testid="consult-vitals">
        {FIELDS.map(([k, l, u, mode]) => <Field key={k} k={k} l={l} u={u} mode={mode} vitals={vitals} onChange={onChange} />)}
        <div className="text-[13px] font-semibold">IMC <span className="font-normal text-[#8A9AAE]">calculé</span>
          <div className={`${inp} mt-1.5 flex items-center !bg-[#EEF2F6] !border-[#E3E9F0]`} data-testid="dmp-bmi">{imc !== null ? String(imc).replace(".", ",") : <span className="text-[#9AA9BC] font-normal">Après poids et taille</span>}</div></div>
      </div>
      <details className="rounded-xl border border-[#E3E9F0] px-4 group" data-testid="vitals-other">
        <summary className="flex items-center justify-between gap-3 min-h-[46px] cursor-pointer list-none text-sm font-semibold">Autres mesures
          <span className="text-[13px] font-normal text-[#8A9AAE]">(périmètre crânien, fréquence respiratoire) <span className="inline-block group-open:rotate-180 transition-transform">▾</span></span></summary>
        <div className="grid grid-cols-2 md:grid-cols-3 gap-3 pb-4">{OTHER.map(([k, l, u, mode]) => <Field key={k} k={k} l={l} u={u} mode={mode} vitals={vitals} onChange={onChange} />)}</div>
      </details>
      <p className="text-[12.5px] text-[#5B6E85] rounded-xl bg-[#F4F8FF] px-4 py-2.5" data-testid="vitals-hint">Les champs non mesurés restent vides et n&apos;apparaissent ni dans le compte rendu ni sur la fiche.</p>
      <button type="button" onClick={() => setOpen(true)} className="self-start text-sm font-semibold text-[#1F5FD1] min-h-[40px]" data-testid="vitals-evolution-link">Voir l&apos;évolution</button>
      <Sheet open={open} onOpenChange={setOpen}>
        <SheetContent side="right" className="w-full sm:max-w-[520px] text-[#0B3A5C]" data-testid="vitals-evolution-sheet">
          <SheetTitle className="text-[#0B3A5C]">Évolution des constantes</SheetTitle>
          <Curve history={history} />
        </SheetContent>
      </Sheet>
    </>
  );
};
