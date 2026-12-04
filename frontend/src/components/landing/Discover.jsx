import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Stethoscope, Baby, Venus, HeartPulse, Droplet, Eye, HandHeart, Ear, LayoutGrid, ArrowRight, MapPin } from "lucide-react";
import api from "@/lib/api";
import { formatGNF, titleName, hFmt } from "@/lib/format";
import { placeLabel } from "@/lib/seo";
import { dirUrl, SearchBar } from "@/components/landing/Hero";

const wrap = "max-w-7xl mx-auto px-4";
const eyebrow = "text-xs font-bold uppercase tracking-[0.14em] text-[#1F5FD1]";
export const h2 = "font-heading font-bold text-[26px] sm:text-[32px] leading-tight text-[#0B3A5C] mt-2";

const Tooth = (p) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" {...p}><path d="M7 3c-2.5 0-4 2-4 4.5 0 3 1.5 4.5 2 7 .4 2.2.8 6.5 2.5 6.5 1.6 0 1.7-4 3-5.5.7-.8 2.3-.8 3 0 1.3 1.5 1.4 5.5 3 5.5 1.7 0 2.1-4.3 2.5-6.5.5-2.5 2-4 2-7C21 5 19.5 3 17 3c-2 0-3 1-5 1S9 3 7 3Z" /></svg>
);

// [libellé, icône, couleur, fond, filtre annuaire, id recherche intelligente]
export const SPECS = [
  ["Généraliste", Stethoscope, "#1F5FD1", "#E8EEF9", { specialty: "Médecin généraliste" }, "generaliste"], ["Pédiatre", Baby, "#D98B00", "#FFF4DC", { specialty: "Pédiatre" }, "pediatre"],
  ["Gynécologue", Venus, "#D6407A", "#FCE8F0", { specialty: "Gynécologue" }, "gyneco"], ["Dentiste", Tooth, "#0E8EC9", "#E3F4FB", { q: "dentiste" }, "dentiste"],
  ["Cardiologue", HeartPulse, "#D14343", "#FDECEC", { specialty: "Cardiologue" }, "cardiologue"], ["Dermatologue", Droplet, "#E06A1B", "#FDEEE3", { specialty: "Dermatologue" }, "dermatologue"],
  ["Ophtalmologue", Eye, "#6D4FD8", "#EEEAFD", { specialty: "Ophtalmologue" }, "ophtalmologue"], ["Sage-femme", HandHeart, "#B0479A", "#F7E8F4", { q: "sage-femme" }, "sagefemme"],
  ["ORL", Ear, "#3F51B5", "#E8EAF7", { q: "ORL" }, "orl"], ["Toutes les spécialités", LayoutGrid, "#0B3A5C", "#FFF4DC", null, null],
];

// Cartes de spécialité : icône au-dessus, nom en dessous, centrés ; 3 / 4 / 5 par ligne.
export const SPEC_GRID = "grid grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-2 sm:gap-4";
export const SPEC_TILE = "bg-white rounded-[14px] border border-[#E2E8F0] px-1.5 flex flex-col items-center justify-center text-center gap-2 h-[104px] lg:h-[140px] hover:border-[#1F5FD1] hover:-translate-y-0.5 transition-[transform,border-color] duration-200";
export const SpecTileInner = ({ l, I, c, bg }) => <>
  <span className="w-11 h-11 lg:w-[60px] lg:h-[60px] rounded-xl lg:rounded-2xl flex items-center justify-center shrink-0" style={{ background: bg, color: c }}><I className="w-5 h-5 lg:w-7 lg:h-7" strokeWidth={2} /></span>
  <span className="font-heading font-semibold text-xs sm:text-sm text-[#0B3A5C] leading-tight">{l === "Toutes les spécialités" ? <><span className="sm:hidden">Toutes</span><span className="hidden sm:inline">{l}</span></> : l}</span>
</>;

export const SpecialtyTiles = () => (
  <section className="bg-[#F4F6F8] py-16 sm:py-20" data-testid="specialties">
    <div className={wrap}>
      <p className={eyebrow}>Spécialités</p><h2 className={h2}>Trouvez votre spécialiste</h2>
      <div className={`${SPEC_GRID} mt-8`}>
        {SPECS.map(([l, I, c, bg, p]) => (
          <Link key={l} to={p ? dirUrl(p) : "/annuaire"} className={SPEC_TILE} data-testid={`spec-tile-${l.split(" ")[0].toLowerCase()}`}>
            <SpecTileInner l={l} I={I} c={c} bg={bg} />
          </Link>))}
      </div>
    </div>
  </section>
);

const COMMUNES = ["Kaloum", "Dixinn", "Matam", "Ratoma", "Matoto"];
const TOWNS = ["Conakry", "Kindia", "Boké", "Labé", "Mamou", "Kankan", "Faranah", "N'Zérékoré", "Coyah", "Dubréka"];
const chip = "inline-flex items-center gap-2 min-h-[44px] px-4 rounded-full border border-[#E2E8F0] bg-white text-sm font-medium text-[#0B3A5C] hover:border-[#1F5FD1] transition-colors";
export const Communes = () => (
  <section className="bg-white py-14 sm:py-16" data-testid="communes">
    <div className={`${wrap} flex flex-col lg:flex-row lg:items-center gap-5 lg:gap-10`}>
      <div className="shrink-0"><h2 className="font-heading font-bold text-[26px] sm:text-[32px] leading-tight text-[#0B3A5C]">Un médecin près de chez vous</h2><p className="text-sm text-[#5F7085] mt-1">Choisissez votre ville, ou votre commune à Conakry</p></div>
      <div className="space-y-3"><div className="flex flex-wrap gap-2">{TOWNS.map((c) => (
        <Link key={c} to={dirUrl({ city: c })} className={chip} data-testid={`city-${c.toLowerCase()}`}>
          <span className="w-2 h-2 rounded-full bg-[#1F5FD1]" />{c}</Link>))}</div>
      <div className="flex flex-wrap gap-2">{COMMUNES.map((c) => (
        <Link key={c} to={dirUrl({ city: "Conakry", district: c })} className={chip} data-testid={`commune-${c.toLowerCase()}`}>
          <span className="w-2 h-2 rounded-full bg-[#F2A516]" />{c}</Link>))}</div></div>
    </div>
  </section>
);

const PAYL = { CASH: "Espèces", ORANGE_MONEY: "Orange Money", MTN_MOMO: "MTN MoMo", PAYCARD: "PayCard" };
const fmtSlot = (s) => {
  if (!s) return null;
  const d = new Date(`${s.date}T${s.start_time || "00:00"}:00`);
  const today = new Date(); const tom = new Date(); tom.setDate(today.getDate() + 1);
  const day = d.toDateString() === today.toDateString() ? "Aujourd'hui" : d.toDateString() === tom.toDateString() ? "Demain" : d.toLocaleDateString("fr-FR", { weekday: "short", day: "2-digit", month: "2-digit" });
  return `${day} · ${hFmt(s.start_time)}`;
};

const DoctorCard = ({ d }) => {
  const [slot, setSlot] = useState(undefined);
  useEffect(() => { api.get("/slots", { params: { doctor_id: d.id } }).then(({ data }) => setSlot((data.items || data || []).find((x) => !x.is_booked) || null)).catch(() => setSlot(null)); }, [d.id]);
  const initials = (d.name || "").replace(/^Dr\.?\s*/i, "").split(" ").map((w) => w[0]).slice(0, 2).join("").toUpperCase();
  return (
    <div className="min-w-0 bg-white rounded-[14px] border border-[#E2E8F0] p-5 flex flex-col gap-3" data-testid={`week-doctor-${d.id}`}>
      <div className="flex gap-3 items-start">
        {d.photo_url ? <img src={d.photo_url} alt="" className="w-12 h-12 rounded-full object-cover" /> : <span className="w-12 h-12 rounded-full bg-[#E8EEF9] text-[#1F5FD1] font-heading font-bold flex items-center justify-center">{initials}</span>}
        <div className="flex-1 min-w-0"><p className="font-heading font-semibold text-[#0B3A5C] truncate">{titleName(d.name)}</p><p className="text-sm font-medium text-[#1F5FD1]">{d.specialty}</p>
          <p className="text-xs text-[#5F7085] flex items-center gap-1"><MapPin className="w-3 h-3" />{placeLabel(d)}</p></div>
        <span className="text-[11px] font-semibold text-[#1F5FD1] bg-[#E8EEF9] rounded-full px-2 py-0.5 whitespace-nowrap">✓ Vérifié</span>
      </div>
      <p className="text-sm text-[#0B3A5C]"><b>{formatGNF(d.consultation_fee_gnf)}</b> · {(d.payment_methods || ["CASH"]).map((m) => PAYL[m] || m).join(", ")}</p>
      <div className="flex flex-wrap items-end justify-between gap-3 mt-auto">
        <p className="text-xs text-[#5F7085]">Prochain créneau<br /><b className="text-sm text-[#0B3A5C]">{slot === undefined ? "…" : fmtSlot(slot) || "Voir l'agenda"}</b></p>
        <Link to={`/medecin/${d.id}`} className="min-h-[44px] px-4 rounded-xl bg-[#1F5FD1] text-white text-sm font-semibold inline-flex items-center" data-testid={`week-doctor-book-${d.id}`}>Prendre rendez-vous</Link>
      </div>
    </div>
  );
};

// Médecins visibles (vrais) ; section masquée s'il y en a moins de 3.
export const AvailableDoctors = () => {
  const [items, setItems] = useState([]);
  useEffect(() => { api.get("/doctors").then(({ data }) => setItems((data.items || data || []).slice(0, 6))).catch(() => {}); }, []);
  if (items.length < 3) return null;
  return (
    <section className="bg-white py-16 sm:py-20" data-testid="available-doctors">
      <div className={wrap}>
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div><p className={eyebrow}>Prenez rendez-vous</p><h2 className={h2}>Médecins disponibles cette semaine</h2></div>
          <Link to="/annuaire" className="text-sm font-semibold text-[#1F5FD1] inline-flex items-center gap-1 min-h-[44px]" data-testid="all-doctors-link">Voir tous les médecins<ArrowRight className="w-4 h-4" /></Link>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 mt-8">{items.map((d) => <DoctorCard key={d.id} d={d} />)}</div>
      </div>
    </section>
  );
};

export const FinalCta = () => (
  <section className={`${wrap} py-6 sm:py-20`} data-testid="final-cta">
    <div className="rounded-[28px] bg-gradient-to-r from-[#1F5FD1] to-[#0B3A5C] px-5 py-10 sm:px-12 sm:py-14">
      <h2 className="font-heading font-bold text-[26px] sm:text-[32px] text-white">Besoin d&apos;un médecin&nbsp;?</h2>
      <p className="text-[#E8EEF9] mt-2">Trouvez un créneau en quelques secondes, gratuitement.</p>
      <div className="mt-6 max-w-3xl"><SearchBar dark testId="final-search" /></div>
    </div>
  </section>
);

// Mobile : bouton fixe qui apparaît une fois l'en-tête dépassé.
export const StickyBookCta = () => {
  const [show, setShow] = useState(false);
  useEffect(() => {
    const on = () => { const h = document.querySelector("[data-testid=hero]"); setShow(!!h && h.getBoundingClientRect().bottom < 0); };
    window.addEventListener("scroll", on, { passive: true }); on();
    return () => window.removeEventListener("scroll", on);
  }, []);
  if (!show) return null;
  return (
    <div className="md:hidden fixed bottom-0 inset-x-0 z-40 p-3 bg-white/95 backdrop-blur border-t border-[#E2E8F0]" data-testid="sticky-book-cta">
      <Link to="/annuaire" className="w-full min-h-[48px] rounded-xl bg-[#1F5FD1] text-white font-semibold inline-flex items-center justify-center">Prendre rendez-vous</Link>
    </div>
  );
};
