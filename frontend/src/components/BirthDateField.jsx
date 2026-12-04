import { useEffect, useState } from "react";
import { CalendarDays, ChevronLeft, ChevronRight } from "lucide-react";

const MONTHS = ["Janv.", "Févr.", "Mars", "Avr.", "Mai", "Juin", "Juil.", "Août", "Sept.", "Oct.", "Nov.", "Déc."];
const MONTHS_FULL = ["Janvier", "Février", "Mars", "Avril", "Mai", "Juin", "Juillet", "Août", "Septembre", "Octobre", "Novembre", "Décembre"];
const pad = (n) => String(n).padStart(2, "0");
const toFr = (iso) => (iso ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}` : "");
const mask = (v) => { const d = v.replace(/\D/g, "").slice(0, 8); return d.length > 4 ? `${d.slice(0, 2)}/${d.slice(2, 4)}/${d.slice(4)}` : d.length > 2 ? `${d.slice(0, 2)}/${d.slice(2)}` : d; };
export const ageOf = (iso) => {
  if (!iso) return null;
  const [y, m, d] = iso.split("-").map(Number), t = new Date();
  return t.getFullYear() - y - (t.getMonth() + 1 < m || (t.getMonth() + 1 === m && t.getDate() < d) ? 1 : 0);
};
const ageText = (a) => (a === null ? "" : a < 1 ? "moins d'1 an" : `${a} an${a > 1 ? "s" : ""}`);

// Vérifie une date JJ/MM/AAAA : renvoie { iso } ou { error }.
const check = (fr) => {
  const [d, m, y] = fr.split("/").map(Number);
  const dt = new Date(y, m - 1, d);
  if (!d || !m || !y || dt.getFullYear() !== y || dt.getMonth() !== m - 1 || dt.getDate() !== d) return { error: "Date impossible. Vérifiez le jour et le mois." };
  if (dt > new Date()) return { error: "La date de naissance ne peut pas être dans le futur." };
  const iso = `${y}-${pad(m)}-${pad(d)}`;
  if (ageOf(iso) > 120) return { error: "Âge supérieur à 120 ans : vérifiez l'année." };
  return { iso };
};

const cell = (on) => `min-h-[44px] rounded-xl text-sm font-medium ${on ? "bg-[#1F5FD1] text-white" : "text-[#0B3A5C] hover:bg-[#E8EEF9]"}`;

// Calendrier en trois étapes : années (16 par page), puis mois, puis jours. Affiché dans la page (fonctionne dans les panneaux iPhone).
const Picker = ({ initial, onPick, testId }) => {
  const now = new Date();
  const [y, setY] = useState(initial ? Number(initial.slice(0, 4)) : null);
  const [m, setM] = useState(initial ? Number(initial.slice(5, 7)) - 1 : null);
  const [d, setD] = useState(initial ? Number(initial.slice(8, 10)) : null);
  const [step, setStep] = useState(initial ? "day" : "year");
  const [page, setPage] = useState(() => (initial ? Number(initial.slice(0, 4)) : now.getFullYear() - 30) - 8);
  const years = Array.from({ length: 16 }, (_, i) => page + i).filter((v) => v <= now.getFullYear() && v >= now.getFullYear() - 120);
  const first = y !== null && m !== null ? (new Date(y, m, 1).getDay() + 6) % 7 : 0;
  const count = y !== null && m !== null ? new Date(y, m + 1, 0).getDate() : 0;
  const future = (dd) => new Date(y, m, dd) > now;
  const Tab = ({ k, label, enabled }) => <button type="button" disabled={!enabled} onClick={() => setStep(k)} className={`min-h-[36px] px-3 rounded-full text-sm font-semibold ${step === k ? "bg-[#1F5FD1] text-white" : "bg-[#EEF1F5] text-[#0B3A5C] disabled:opacity-40"}`} data-testid={`${testId}-tab-${k}`}>{label}</button>;
  return (
    <div className="mt-2 rounded-2xl border border-[#E2E8F0] bg-white p-3 space-y-3" data-testid={`${testId}-picker`}>
      <div className="flex gap-2"><Tab k="year" label={y ?? "Année"} enabled /><Tab k="month" label={m !== null ? MONTHS[m] : "Mois"} enabled={y !== null} /><Tab k="day" label="Jour" enabled={m !== null} /></div>
      {step === "year" && <>
        <div className="flex items-center justify-between">
          <button type="button" onClick={() => setPage(page - 16)} disabled={page <= now.getFullYear() - 120} className="w-11 h-11 rounded-xl hover:bg-[#EEF1F5] flex items-center justify-center disabled:opacity-30" aria-label="Années précédentes" data-testid={`${testId}-years-prev`}><ChevronLeft className="w-5 h-5" /></button>
          <span className="font-heading font-semibold text-[#0B3A5C]">{years[0]} à {years[years.length - 1]}</span>
          <button type="button" onClick={() => setPage(page + 16)} disabled={page + 16 > now.getFullYear()} className="w-11 h-11 rounded-xl hover:bg-[#EEF1F5] flex items-center justify-center disabled:opacity-30" aria-label="Années suivantes" data-testid={`${testId}-years-next`}><ChevronRight className="w-5 h-5" /></button>
        </div>
        <div className="grid grid-cols-4 gap-1">{years.map((v) => <button key={v} type="button" onClick={() => { setY(v); setStep("month"); }} className={cell(v === y)} data-testid={`${testId}-year-${v}`}>{v}</button>)}</div>
      </>}
      {step === "month" && <div className="grid grid-cols-3 gap-1">{MONTHS.map((l, i) => <button key={l} type="button" disabled={y === now.getFullYear() && i > now.getMonth()} onClick={() => { setM(i); setD(null); setStep("day"); }} className={`${cell(i === m)} disabled:opacity-30`} data-testid={`${testId}-month-${i + 1}`}>{l}</button>)}</div>}
      {step === "day" && <>
        <p className="text-center font-heading font-semibold text-[#0B3A5C]">{MONTHS_FULL[m]} {y}</p>
        <div className="grid grid-cols-7 gap-1 text-center">
          {["L", "M", "M", "J", "V", "S", "D"].map((l, i) => <span key={i} className="text-xs text-[#5F7085]">{l}</span>)}
          {Array.from({ length: first }, (_, i) => <span key={`e${i}`} />)}
          {Array.from({ length: count }, (_, i) => i + 1).map((v) => <button key={v} type="button" disabled={future(v)} onClick={() => setD(v)} className={`${cell(v === d)} disabled:opacity-30`} data-testid={`${testId}-day-${v}`}>{v}</button>)}
        </div>
      </>}
      <button type="button" disabled={y === null || m === null || !d} onClick={() => onPick(`${y}-${pad(m + 1)}-${pad(d)}`)} className="w-full min-h-[48px] rounded-xl bg-[#1F5FD1] text-white font-semibold disabled:opacity-50" data-testid={`${testId}-validate`}>Valider</button>
    </div>
  );
};

const Approx = ({ value, onChange, testId }) => {
  const [mode, setMode] = useState("year");
  const [v, setV] = useState(value ? String(value.slice(0, 4)) : "");
  const year = new Date().getFullYear();
  const n = Number(v);
  const y = mode === "year" ? n : year - n;
  const err = !v ? "" : mode === "year" && v.length < 4 ? "" : y > year ? "L'année ne peut pas être dans le futur." : year - y > 120 ? "Âge supérieur à 120 ans : vérifiez." : "";
  const ok = v && !err && (mode === "age" || v.length === 4);
  useEffect(() => { onChange(ok ? `${y}-01-01` : ""); }, [v, mode]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <div className="space-y-2" data-testid={`${testId}-approx`}>
      <div className="grid grid-cols-2 gap-1 rounded-xl bg-[#EEF1F5] p-1">{[["year", "Année de naissance"], ["age", "Âge"]].map(([k, l]) => <button key={k} type="button" onClick={() => { setMode(k); setV(""); }} className={`min-h-[40px] rounded-lg text-sm font-semibold ${mode === k ? "bg-white text-[#0B3A5C] shadow-sm" : "text-[#5F7085]"}`} data-testid={`${testId}-approx-${k}`}>{l}</button>)}</div>
      <div className="relative"><input inputMode="numeric" value={v} onChange={(e) => setV(e.target.value.replace(/\D/g, "").slice(0, mode === "year" ? 4 : 3))} placeholder={mode === "year" ? "Ex. 1974" : "Ex. 52"} className="w-full h-11 rounded-xl border border-[#E2E8F0] bg-white px-3 pr-24 text-[16px]" data-testid={`${testId}-approx-input`} />
        {ok && <span className="absolute right-2 top-1/2 -translate-y-1/2 rounded-full bg-[#E8EEF9] text-[#1F5FD1] text-xs font-semibold px-2 py-1" data-testid={`${testId}-age`}>{ageText(year - y)}</span>}</div>
      {err && <p className="text-xs text-[#B42318]" data-testid={`${testId}-error`}>{err}</p>}
    </div>
  );
};

// Date de naissance : saisie JJ/MM/AAAA au clavier de chiffres ou calendrier, âge affiché, et option « date approximative ».
export const BirthDateField = ({ value, onChange, approx = false, onApprox, testId = "birth" }) => {
  const [text, setText] = useState(approx ? "" : toFr(value));
  const [error, setError] = useState("");
  const [open, setOpen] = useState(false);
  useEffect(() => { if (!approx && value && toFr(value) !== text) setText(toFr(value)); }, [value]); // eslint-disable-line react-hooks/exhaustive-deps
  const type = (raw) => {
    const t = mask(raw);
    setText(t);
    if (t.length < 10) { setError(""); if (value) onChange(""); return; }
    const r = check(t);
    setError(r.error || ""); onChange(r.iso || "");
  };
  const pick = (iso) => { setText(toFr(iso)); setError(""); onChange(iso); setOpen(false); };
  return (
    <div data-testid={testId}>
      {!approx && <>
        <div className="relative">
          <input value={text} onChange={(e) => type(e.target.value)} inputMode="numeric" autoComplete="bday" placeholder="JJ/MM/AAAA" aria-label="Date de naissance"
            className={`w-full h-11 rounded-xl border bg-white pl-3 pr-28 text-[16px] text-[#0B3A5C] outline-none focus:border-[#1F5FD1] ${error ? "border-[#B42318]" : "border-[#E2E8F0]"}`} data-testid={`${testId}-input`} />
          {value && !error && <span className="absolute right-12 top-1/2 -translate-y-1/2 rounded-full bg-[#E8EEF9] text-[#1F5FD1] text-xs font-semibold px-2 py-1 whitespace-nowrap" data-testid={`${testId}-age`}>{ageText(ageOf(value))}</span>}
          <button type="button" onClick={() => setOpen((o) => !o)} className="absolute right-1 top-1/2 -translate-y-1/2 w-10 h-10 rounded-lg flex items-center justify-center text-[#1F5FD1] hover:bg-[#E8EEF9]" aria-label="Ouvrir le calendrier" data-testid={`${testId}-calendar-btn`}><CalendarDays className="w-5 h-5" /></button>
        </div>
        {error ? <p className="text-xs text-[#B42318] mt-1" data-testid={`${testId}-error`}>{error}</p> : !value && <p className="text-xs text-[#5F7085] mt-1">Format JJ/MM/AAAA</p>}
        {open && <Picker initial={value} onPick={pick} testId={testId} />}
      </>}
      {onApprox && <label className="flex items-center gap-2 min-h-[44px] text-sm text-[#0B3A5C]"><input type="checkbox" checked={approx} onChange={(e) => { onApprox(e.target.checked); onChange(""); setText(""); setError(""); setOpen(false); }} className="w-4 h-4" data-testid={`${testId}-unknown`} />Je ne connais pas la date exacte</label>}
      {approx && <Approx value={value} onChange={onChange} testId={testId} />}
    </div>
  );
};
