import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Search, MapPin, LocateFixed, Plus, SlidersHorizontal } from "lucide-react";
import api from "@/lib/api";
import { formatGNF, titleName } from "@/lib/format";
import { SPECS, SPEC_GRID, SPEC_TILE, SpecTileInner } from "@/components/landing/Discover";
import { placeLabel } from "@/lib/seo";

const strip = (s) => (s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
// Lettres tapées en gras (insensible aux accents).
const Bold = ({ text, q }) => {
  const i = strip(text).indexOf(strip(q).trim());
  if (!q || i < 0) return <>{text}</>;
  const n = q.trim().length;
  return <>{text.slice(0, i)}<b className="font-bold text-[#0B3A5C]">{text.slice(i, i + n)}</b>{text.slice(i + n)}</>;
};
const ini = (n) => titleName(n || "").replace(/^Dr\.?\s+/, "").split(/\s+/).slice(0, 2).map((w) => w[0]).join("").toUpperCase();
const slotLabel = (s) => {
  if (!s) return null;
  const [d, t] = s.split("T"); const today = new Date().toISOString().slice(0, 10);
  const tom = new Date(Date.now() + 86400000).toISOString().slice(0, 10);
  return `${d === today ? "Aujourd'hui" : d === tom ? "Demain" : `${d.slice(8, 10)}/${d.slice(5, 7)}`} ${t}`;
};
const dist = (a, b) => Math.hypot(a.lat - b.lat, a.lng - b.lng);

const Suggestions = ({ data, q, active, onPick }) => {
  let idx = -1;
  const row = (key, content, item) => { idx += 1; const i = idx; return (
    <button key={key} type="button" onMouseDown={(e) => { e.preventDefault(); onPick(item); }} className={`w-full text-left flex items-center gap-3 px-4 min-h-[48px] ${active === i ? "bg-[#F5F8FE]" : ""}`} data-testid={`suggest-${item.kind}-${item.id}`}>{content}</button>); };
  const sec = (title) => <p className="px-4 pt-3 pb-1 text-[11px] font-bold tracking-wider text-[#5B6B7A]">{title}</p>;
  return (
    <div className="absolute z-30 left-0 right-0 top-full mt-2 bg-white rounded-2xl border border-[#E2E8F0] shadow-xl py-1 max-h-[60vh] overflow-y-auto" data-testid="search-suggestions">
      {data.specialties.length > 0 && <>{sec("SPÉCIALITÉS")}{data.specialties.map((s) => row(`s${s.id}`, <><span className="w-8 h-8 rounded-lg bg-[#E8EEF9] flex items-center justify-center shrink-0"><Search className="w-4 h-4 text-[#1F5FD1]" /></span>
        <span className="flex-1 text-[#0B3A5C]"><Bold text={s.label} q={q} /></span><span className="text-xs text-[#5B6B7A]">{s.count} {s.unit}{s.count > 1 ? "s" : ""}</span></>, { kind: "spec", ...s }))}</>}
      {data.doctors.length > 0 && <>{sec("PRATICIENS")}{data.doctors.map((d) => row(`d${d.id}`, <><span className="w-8 h-8 rounded-full bg-[#E8EEF9] text-[#1F5FD1] text-xs font-bold flex items-center justify-center shrink-0">{ini(d.name)}</span>
        <span className="flex-1 min-w-0"><span className="block text-[#0B3A5C]"><Bold text={titleName(d.name)} q={q} /></span><span className="block text-xs text-[#5B6B7A]">{d.specialty} · {placeLabel(d)}</span></span></>, { kind: "doctor", ...d }))}</>}
      {data.establishments.length > 0 && <>{sec("ÉTABLISSEMENTS")}{data.establishments.map((c) => row(`c${c.id}`, <><span className="w-8 h-8 rounded-lg bg-[#FFF4DC] text-[#0B3A5C] text-xs font-bold flex items-center justify-center shrink-0">{ini(c.name)}</span>
        <span className="flex-1 min-w-0"><span className="block text-[#0B3A5C]"><Bold text={c.name} q={q} /></span><span className="block text-xs text-[#5B6B7A]">{c.type} · {c.district}</span></span></>, { kind: "clinic", ...c }))}</>}
    </div>
  );
};

const flat = (d) => (d ? [...d.specialties.map((s) => ({ kind: "spec", ...s })), ...d.doctors.map((x) => ({ kind: "doctor", ...x })), ...d.establishments.map((x) => ({ kind: "clinic", ...x }))] : []);

// Icône de la tuile correspondant à la spécialité (cœur pour Cardiologue…).
const TILE_BY_SPEC = { "Médecin généraliste": 0, "Pédiatre": 1, "Gynécologue": 2, "Dentiste": 3, "Cardiologue": 4, "Dermatologue": 5, "Ophtalmologue": 6, "Sage-femme": 7, "ORL": 8 };
export const SpecIcon = ({ specialty, className = "w-3.5 h-3.5" }) => {
  const t = SPECS[TILE_BY_SPEC[specialty] ?? 0];
  const I = t[1];
  return <I className={`${className} shrink-0`} style={{ color: t[2] }} aria-hidden="true" />;
};

const DocCard = ({ d }) => {
  const navigate = useNavigate();
  return (
    <button type="button" onClick={() => navigate(`/medecin/${d.id}`)} className="w-full text-left bg-white rounded-2xl border border-[#E2E8F0] p-4 flex flex-wrap sm:flex-nowrap items-center gap-3" data-testid={`result-doctor-${d.id}`}>
      <span className="w-10 h-10 rounded-full bg-[#E8EEF9] text-[#1F5FD1] text-sm font-bold flex items-center justify-center shrink-0">{ini(d.name)}</span>
      <span className="flex-1 min-w-0"><b className="block text-[#0B3A5C]">{titleName(d.name)}</b><span className="flex items-center gap-1 text-sm text-[#5B6B7A]"><SpecIcon specialty={d.specialty} />{d.specialty} · {placeLabel(d)}{d.fee_gnf ? ` · ${formatGNF(d.fee_gnf)}` : ""}</span>{d.secondary && <span className="block text-xs font-semibold text-[#1F5FD1]" data-testid={`result-also-${d.id}`}>Pratique aussi : {d.also.join(", ")}</span>}</span>
      {d.next_slot && <span className="shrink-0 rounded-lg bg-[#1F5FD1] text-white text-xs font-semibold px-3 py-2" data-testid={`result-slot-${d.id}`}>{slotLabel(d.next_slot)}</span>}
    </button>
  );
};

const Available = ({ items, title, testId }) => (items?.length ? (
  <section data-testid={testId}><h2 className="font-heading font-semibold text-[#0B3A5C] mb-2">{title}</h2>
    <div className="space-y-2">{items.map((d) => <DocCard key={d.id} d={d} />)}</div></section>) : null);

const Results = ({ res, onSpec, onPlace }) => {
  const total = res.doctors.length + res.establishments.length + res.emergencies.length;
  const plural = res.specialty?.plural || "Médecins";
  const noneHere = res.place && res.specialty && res.specialty.id !== "urgences" && res.in_place === 0;
  const banner = (
    <div className="bg-white rounded-2xl border border-[#E2E8F0] p-5 space-y-3" data-testid="search-no-results">
      <p className="font-heading font-semibold text-[#0B3A5C]">Aucun {(res.specialty?.label || "résultat").split(" (")[0].toLowerCase()}{res.place ? ` à ${res.place}` : ""} pour l&apos;instant</p>
      <div className="flex flex-wrap gap-2">
        {res.neighbors.length > 0 && <button type="button" onClick={() => onPlace(res.neighbors)} className="min-h-[44px] px-4 rounded-xl border border-[#1F5FD1] text-[#1F5FD1] text-sm font-semibold" data-testid="search-neighbors">Voir les communes voisines ({res.neighbors.join(", ")})</button>}
        <button type="button" onClick={onSpec} className="min-h-[44px] px-4 rounded-xl border border-[#E2E8F0] text-sm font-semibold text-[#0B3A5C]" data-testid="search-all-specs">Voir toutes les spécialités</button>
      </div>
    </div>
  );
  if (!total) return <div className="space-y-5">{banner}<Available items={res.available} title="Médecins disponibles" testId="search-available" /></div>;
  return (
    <div className="space-y-5" data-testid="search-results">
      {noneHere && banner}
      <p className="text-sm text-[#5B6B7A]">Résultats pour « {res.generic ? "médecin" : res.specialty?.label.split(" (")[0].toLowerCase() || res.query} »{res.place ? ` · ${res.place}` : ""}</p>
      {res.doctors.length > 0 && <section data-testid="results-doctors"><h2 className="font-heading font-semibold text-[#0B3A5C] mb-2">{res.generic ? "Médecins disponibles" : res.specialty ? plural : "Praticiens"}{noneHere ? " · ailleurs en Guinée" : res.place ? ` à ${res.place}` : ""} ({noneHere || !res.place ? res.doctors.length : res.in_place})</h2>
        <div className="space-y-2">{(noneHere || !res.place ? res.doctors : res.doctors.slice(0, res.in_place)).map((d) => <DocCard key={d.id} d={d} />)}</div>
        {!noneHere && res.place && res.doctors.length > res.in_place && <><h2 className="font-heading font-semibold text-[#0B3A5C] mt-5 mb-2" data-testid="results-elsewhere">Ailleurs en Guinée ({res.doctors.length - res.in_place})</h2>
          <div className="space-y-2">{res.doctors.slice(res.in_place).map((d) => <DocCard key={d.id} d={d} />)}</div></>}</section>}
      {res.establishments.length > 0 && <section data-testid="results-establishments"><h2 className="font-heading font-semibold text-[#0B3A5C] mb-2">Cabinets et centres ({res.establishments.length})</h2>
        <div className="space-y-2">{res.establishments.map((c) => (
          <div key={c.id} className="bg-white rounded-2xl border border-[#E2E8F0] p-4 flex items-center gap-3" data-testid={`result-clinic-${c.id}`}>
            <span className="w-10 h-10 rounded-lg bg-[#FFF4DC] text-[#0B3A5C] text-sm font-bold flex items-center justify-center shrink-0">{ini(c.name)}</span>
            <span><b className="block text-[#0B3A5C]">{c.name}</b><span className="text-sm text-[#5B6B7A]">{c.type} · {c.district}{c.doctors ? ` · ${c.doctors} médecin${c.doctors > 1 ? "s" : ""}` : ""}</span></span></div>))}</div></section>}
      {res.emergencies.length > 0 && <section data-testid="results-emergencies"><h2 className="font-heading font-semibold text-[#0B3A5C] mb-2">Urgences et hôpitaux ({res.emergencies.length})</h2>
        <div className="space-y-2">{res.emergencies.map((c) => (
          <div key={c.id} className="bg-white rounded-2xl border border-[#E2E8F0] border-l-4 border-l-[#C92A2A] p-4 flex items-center gap-3" data-testid={`result-emergency-${c.id}`}>
            <span className="w-10 h-10 rounded-lg bg-[#FDECEA] flex items-center justify-center shrink-0"><Plus className="w-5 h-5 text-[#C92A2A]" /></span>
            <span><b className="block text-[#0B3A5C]">{c.name}</b><span className="text-sm text-[#5B6B7A]">Service d&apos;urgences 24 h/24 · {c.district}</span></span></div>))}</div></section>}
    </div>
  );
};

// Recherche intelligente (maquette Annuaire-Recherche) : suggestions dès 2 lettres, quartier, sections.
export const SmartSearch = ({ onResults, onFound = () => {}, onFilters }) => {
  const navigate = useNavigate();
  const [q, setQ] = useState("");
  const [where, setWhere] = useState("");
  const [sug, setSug] = useState(null);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const [places, setPlaces] = useState([]);
  const [placeOpen, setPlaceOpen] = useState(false);
  const [res, setRes] = useState(null);
  const timer = useRef(null);
  const [week, setWeek] = useState([]);
  useEffect(() => { api.get("/search/places").then(({ data }) => setPlaces(data.items)).catch(() => {}); api.get("/search/available").then(({ data }) => setWeek(data.items)).catch(() => {}); }, []);
  useEffect(() => {
    clearTimeout(timer.current);
    if (q.trim().length < 2) { setSug(null); return undefined; }
    timer.current = setTimeout(() => api.get("/search/suggest", { params: { q } }).then(({ data }) => { setSug(data); setActive(-1); }).catch(() => {}), 150);
    return () => clearTimeout(timer.current);
  }, [q]);
  const run = async (query = q, spec = null, w = where) => {
    setOpen(false);
    if (!query.trim()) { setRes(null); onResults(false); return; }
    try { const { data } = await api.get("/search", { params: { q: query, where: w || undefined, spec: spec || undefined } }); setRes(data); onResults(true); onFound(data); } catch { /* réseau */ }
  };
  const pick = (it) => {
    if (it.kind === "doctor") return navigate(`/medecin/${it.id}`);
    const label = it.kind === "spec" ? it.label.split(" (")[0] : it.name;
    setQ(label); return run(label, it.kind === "spec" ? it.id : null);
  };
  const items = flat(sug);
  const onKey = (e) => {
    if (e.key === "ArrowDown") { e.preventDefault(); setOpen(true); setActive((a) => Math.min(a + 1, items.length - 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setActive((a) => Math.max(a - 1, -1)); }
    else if (e.key === "Enter") { e.preventDefault(); if (active >= 0 && items[active]) pick(items[active]); else run(); }
    else if (e.key === "Escape") setOpen(false);
  };
  const aroundMe = () => navigator.geolocation?.getCurrentPosition((p) => {
    const me = { lat: p.coords.latitude, lng: p.coords.longitude };
    const best = places.slice().sort((a, b) => dist(a, me) - dist(b, me))[0];
    if (best) { setWhere(best.name); setPlaceOpen(false); if (q) run(q, null, best.name); }
  }, () => {});
  const shownPlaces = places.filter((p) => !where || strip(p.name).includes(strip(where)));
  const choosePlace = (name) => { setWhere(name); setPlaceOpen(false); if (q) run(q, null, name); };
  const placeBtn = (p) => <button key={p.name} type="button" onMouseDown={(e) => { e.preventDefault(); choosePlace(p.name); }} className="w-full text-left px-4 min-h-[44px] flex items-center gap-2 text-[#0B3A5C]" data-testid={`place-${p.name}`}><MapPin className="w-4 h-4 text-[#5B6B7A]" />{p.name}</button>;
  const towns = shownPlaces.filter((p) => p.kind === "city");
  const hoods = shownPlaces.filter((p) => p.kind !== "city");
  const grp = (t) => <p className="px-4 pt-3 pb-1 text-[11px] font-bold tracking-wider text-[#5B6B7A]">{t}</p>;
  return (
    <div className="grid lg:grid-cols-[minmax(0,1fr)_minmax(0,0.85fr)] gap-6 mb-6 items-start">
      <div>
        <div className="relative">
          <form onSubmit={(e) => { e.preventDefault(); run(); }} className="bg-white rounded-2xl border-2 border-[#1F5FD1] p-2 flex flex-col sm:flex-row gap-2" data-testid="smart-search">
            <label className="flex-1 px-3 py-1"><span className="block text-xs font-semibold text-[#5B6B7A] whitespace-nowrap">Spécialité ou médecin</span>
              <input value={q} onChange={(e) => { setQ(e.target.value); setOpen(true); }} onFocus={() => setOpen(true)} onBlur={() => setTimeout(() => setOpen(false), 150)} onKeyDown={onKey}
                placeholder="Ex. pédiatre" className="w-full min-w-0 text-base font-semibold text-[#0B3A5C] outline-none bg-transparent placeholder:font-normal" role="combobox" aria-expanded={open} data-testid="smart-search-q" /></label>
            <label className="relative sm:w-56 px-3 py-1 sm:border-l border-t sm:border-t-0 border-[#E2E8F0]"><span className="block text-xs font-semibold text-[#5B6B7A]">Quartier ou ville</span>
              <input value={where} onChange={(e) => { setWhere(e.target.value); setPlaceOpen(true); }} onFocus={() => setPlaceOpen(true)} onBlur={() => setTimeout(() => setPlaceOpen(false), 150)}
                placeholder="Ex. Ratoma" className="w-full text-base text-[#0B3A5C] outline-none bg-transparent" data-testid="smart-search-where" />
              {placeOpen && <div className="absolute z-30 left-0 right-0 top-full mt-2 bg-white rounded-xl border border-[#E2E8F0] shadow-xl py-1 max-h-72 overflow-y-auto" data-testid="place-suggestions">
                <button type="button" onMouseDown={(e) => { e.preventDefault(); aroundMe(); }} className="w-full text-left px-4 min-h-[44px] flex items-center gap-2 text-[#1F5FD1] font-semibold" data-testid="place-around-me"><LocateFixed className="w-4 h-4" />Autour de moi</button>
                {towns.length > 0 && <>{grp("VILLES")}{towns.map(placeBtn)}</>}
                {hoods.length > 0 && <>{grp("COMMUNES ET QUARTIERS DE CONAKRY")}{hoods.map(placeBtn)}</>}
              </div>}</label>
            <div className={`grid ${onFilters ? "grid-cols-2 sm:flex" : "grid-cols-1"} gap-2`}>
              {onFilters && <button type="button" onClick={onFilters} className="lg:hidden min-h-[48px] px-4 rounded-xl border border-[#E2E8F0] text-[#0B3A5C] font-semibold inline-flex items-center justify-center gap-1.5" data-testid="directory-filters-btn"><SlidersHorizontal className="w-4 h-4" />Filtres</button>}
              <button type="submit" className="min-h-[48px] px-6 rounded-xl bg-[#1F5FD1] text-white font-semibold" data-testid="smart-search-submit">Rechercher</button>
            </div>
          </form>
          {open && sug && items.length > 0 && <Suggestions data={sug} q={q} active={active} onPick={pick} />}
        </div>
        <p className="text-xs text-[#5B6B7A] mt-2">Astuce : les fautes et les synonymes sont compris (« gyneco », « mal de dents », « urgence »).</p>
        <div className={`${SPEC_GRID} mt-6`} data-testid="search-spec-tiles">
          {SPECS.map(([l, I, c, bg, , id]) => (
            <button key={l} type="button" onClick={() => { if (!id) { setQ(""); setRes(null); onResults(false); return; } const label = l === "Généraliste" ? "Médecin généraliste" : l; setQ(label); run(label, id); }}
              className={SPEC_TILE} data-testid={`search-tile-${id || "all"}`}>
              <SpecTileInner l={l} I={I} c={c} bg={bg} />
            </button>))}
        </div>
      </div>
      <div>{res ? <Results res={res} onSpec={() => { setQ(""); setRes(null); onResults(false); }} onPlace={(p) => { setWhere(p.join(", ")); run(q, null, p.join(",")); }} />
        : <div className="hidden lg:block"><Available items={week} title="Médecins disponibles cette semaine" testId="search-week" /></div>}</div>
    </div>
  );
};
