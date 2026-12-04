import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { CheckCircle2, AlertTriangle, Info } from "lucide-react";
import api from "@/lib/api";

// Lien vers la rubrique de « Mon cabinet » : même si on y est déjà, on défile jusqu'à la rubrique.
const Chip = ({ m, prefix = "visibility-missing" }) => {
  const nav = useNavigate();
  const go = (e) => { e.preventDefault(); nav(m.link); const s = new URLSearchParams(m.link.split("?")[1]).get("s"); setTimeout(() => document.getElementById(s)?.scrollIntoView({ behavior: "smooth" }), 200); };
  const cls = `inline-flex items-center min-h-[44px] px-3 rounded-xl bg-white border ${m.blocking ? "border-[#F2A516]" : "border-[#E2E8F0]"}`;
  return m.link
    ? <a href={m.link} onClick={go} className={`${cls} text-[#1F5FD1] font-medium hover:border-[#1F5FD1]`} data-testid={`${prefix}-${m.key}`}>{m.label}</a>
    : <span className={cls} data-testid={`${prefix}-${m.key}`}>{m.label}</span>;
};
const Chips = ({ items, prefix }) => <ul className="mt-2 flex flex-wrap gap-2">{items.map((m) => <li key={m.key}><Chip m={m} prefix={prefix} /></li>)}</ul>;

// Jauge « Fiche complète à 80 % » : disparaît à 100 %.
const Gauge = ({ c }) => (!c || c.percent >= 100) ? null : (
  <div className="mt-3" data-testid="profile-gauge">
    <p className="font-semibold" data-testid="profile-gauge-label">Fiche complétée à {c.percent} %</p>
    <p className="text-[13px] text-[#5C4510]">Votre fiche apparaîtra dans l&apos;annuaire une fois complète.</p>
    <div className="mt-1.5 h-2.5 rounded-full bg-white border border-[#E2E8F0] overflow-hidden" role="progressbar" aria-valuenow={c.percent} aria-valuemin={0} aria-valuemax={100}>
      <div className="h-full bg-[#1F5FD1] rounded-full transition-[width] duration-500" style={{ width: `${c.percent}%` }} />
    </div>
    <Chips items={c.missing} prefix="gauge-missing" />
  </div>
);

// Encadré « fiche visible / il manque … » (Aujourd'hui et Mon cabinet).
export const VisibilityNotice = ({ doctorId, refreshKey }) => {
  const [v, setV] = useState(null);
  useEffect(() => { api.get("/doctors/visibility/me").then(({ data }) => setV(data)).catch(() => {}); }, [refreshKey]);
  if (!v) return null;
  if (v.demo) return (
    <div className="rounded-[14px] border border-[#1F5FD1]/30 bg-[#E8EEF9] p-4 flex items-center gap-2 text-sm text-[#0B3A5C]" data-testid="visibility-demo">
      <Info className="w-5 h-5 text-[#1F5FD1] shrink-0" />Compte de démonstration : il n&apos;apparaît pas dans l&apos;annuaire.
    </div>
  );
  const c = v.completion;
  // Une seule liste : la jauge (bloquants d'abord) + ce qui n'en fait pas partie (validation admin, suspension).
  const gaugeKeys = new Set((c?.missing || []).map((m) => m.key));
  const extra = v.missing.filter((m) => !["specialty", "district", "address", "phone", "fee", "slots"].includes(m.key) && !gaugeKeys.has(m.key));
  if (v.visible && !v.missing.length) return (
    <div className="rounded-[14px] border border-[#1F5FD1]/30 bg-[#E8EEF9] p-4 text-sm text-[#0B3A5C]" data-testid="visibility-ok">
      <p className="flex flex-wrap items-center gap-2"><CheckCircle2 className="w-5 h-5 text-[#1F5FD1]" />Votre fiche est visible par les patients.
        <Link to={`/medecin/${doctorId}`} className="font-semibold text-[#1F5FD1] underline min-h-[44px] inline-flex items-center" data-testid="visibility-see-card">Voir ma fiche</Link></p>
      <Gauge c={c} />
    </div>
  );
  if (!v.visible) return (
    <div className="flex flex-wrap items-center gap-4 rounded-2xl border border-[#F3DDA8] bg-[#FFFAEF] px-5 py-[18px] text-[#0B3A5C]" data-testid="visibility-missing">
      <div className="flex-[1_1_320px]"><p className="text-[15px] font-semibold">Votre fiche n&apos;est pas encore visible dans l&apos;annuaire</p>
        <p className="text-[13.5px] text-[#5B6E85]" data-testid="visibility-missing-list">Il manque : {(c?.missing?.length ? c.missing : v.missing).map((m) => m.label.toLowerCase()).join(", ")}</p>
        {c && <><div className="h-2 rounded bg-[#F3E6C6] mt-2.5 max-w-[420px]"><div className="h-2 rounded bg-[#F2A516]" style={{ width: `${c.percent}%` }} /></div>
          <p className="text-[12.5px] mt-1 text-[#6E5110]" data-testid="profile-gauge-label">Fiche complétée à {c.percent} %</p></>}</div>
      <Link to="/medecin?v=cabinet" className="inline-flex items-center min-h-[44px] px-4 rounded-xl bg-[#1F5FD1] text-white text-sm font-semibold shadow-[0_6px_14px_rgba(31,95,209,.25)]" data-testid="visibility-complete">Compléter ma fiche</Link>
    </div>
  );
  return (
    <div className="rounded-[14px] border border-[#F2A516]/50 bg-[#FFF4DC] p-4 text-sm text-[#0B3A5C]" data-testid="visibility-partial">
      <p className="flex items-center gap-2 font-semibold"><AlertTriangle className="w-5 h-5 text-[#B45309] shrink-0" />
        {v.visible ? "Votre fiche reste visible pour l'instant. Il manque :" : "Votre fiche n'est pas encore visible. Il manque :"}</p>
      <Chips items={c ? extra : v.missing} />
      <Gauge c={c} />
    </div>
  );
};
