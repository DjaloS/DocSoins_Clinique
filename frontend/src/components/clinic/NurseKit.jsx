export const ini = (n) => (n || "").split(/\s+/).filter((w) => w && !/^(dr|pr|mme|m)\.?$/i.test(w)).slice(0, 2).map((w) => w[0].toUpperCase()).join("");
const AV = [["#EEF3FC", "#1A52B8"], ["#E6F6EC", "#166534"], ["#FFF4DC", "#6E5110"], ["#F3E8FF", "#6B21A8"], ["#FDE8E8", "#B42318"], ["#E0F2F1", "#0F766E"]];
// Couleur d'avatar stable par personne : deux initiales identiques restent distinctes.
export const avColor = (s) => { let h = 0; for (const c of s || "") h = (h * 31 + c.charCodeAt(0)) % 997; const [bg, fg] = AV[h % AV.length]; return { backgroundColor: bg, color: fg }; };
export const sx = (s) => (!s ? null : /^f/i.test(s) ? "F" : "M");
export const hh = (t) => `${t.slice(0, 2)} h ${t.slice(3, 5)}`;
export const NAVY = "#0B3A5C";
export const BTN = "min-h-[44px] px-4 rounded-xl text-sm font-semibold transition-colors disabled:opacity-60";
export const BTN_BLUE = `${BTN} bg-[#1F5FD1] text-white hover:bg-[#1A52B8]`;
export const BTN_LINE = `${BTN} border-[1.5px] border-[#1F5FD1] text-[#1F5FD1] bg-white hover:bg-[#EEF3FC]`;
export const BTN_RED = `${BTN} border-[1.5px] border-[#E5484D] text-[#B42318] bg-white hover:bg-[#FDF0F0]`;

const TAG = { blue: "bg-[#E8EEF9] text-[#1A52B8]", orange: "bg-[#FDF1DC] text-[#9A5B00]", red: "bg-[#FDE8E8] text-[#B42318]", grey: "bg-[#EEF2F6] text-[#34506B]", green: "bg-[#E6F6EC] text-[#166534]" };
export const Tag = ({ c, children, testId }) => <span className={`inline-block rounded-lg px-2 py-0.5 text-[12.5px] font-semibold ${TAG[c]}`} data-testid={testId}>{children}</span>;
export const KIND_TAG = { prep_start: "blue", prep_done: "blue", care_done: "green", care_undone: "orange" };

export const days = () => [...Array(7)].map((_, i) => {
  const d = new Date(Date.now() - i * 864e5);
  const iso = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  return [iso, i === 0 ? "Aujourd'hui" : i === 1 ? "Hier" : d.toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" })];
});

export const DaySelect = ({ value, onChange, testId }) => (
  <select value={value} onChange={(e) => onChange(e.target.value)} className="min-h-[44px] rounded-xl border border-[#DCE4EE] bg-white px-3 text-sm font-semibold text-[#0B3A5C]" data-testid={testId}>
    {days().map(([k, l]) => <option key={k} value={k}>{l}</option>)}
  </select>
);

export const H1 = ({ children, sub }) => <div className="min-w-0"><h1 className="font-heading text-3xl font-bold text-[#0B3A5C]">{children}</h1>{sub && <p className="text-[#34506B]">{sub}</p>}</div>;
