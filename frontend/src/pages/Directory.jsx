import { useEffect, useState, useCallback } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { cachedGet, readCache } from "@/lib/cache";
import api from "@/lib/api";
import { Skeleton } from "@/components/ui/skeleton";
import { formatGNF, titleName } from "@/lib/format";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Search, MapPin, Video } from "lucide-react";
import { RatingBadge } from "@/components/Reviews";
import { SmartSearch, SpecIcon } from "@/components/SmartSearch";
import { usePageMeta, placeLabel } from "@/lib/seo";
import { Link } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { useAuth } from "@/context/AuthContext";

const SPACE = { doctor: "/medecin?v=today", secretary: "/caisse?tab=week", patient: "/patient" };

// Téléphone : filtres dans un panneau qui monte du bas.
const FiltersSheet = ({ open, onClose, children, onClear }) => (!open ? null : (
  <div className="lg:hidden fixed inset-0 z-[70] bg-black/40 flex items-end" onClick={onClose} data-testid="directory-filters-sheet">
    <div className="bg-white w-full rounded-t-3xl p-5 pb-[calc(1.25rem+env(safe-area-inset-bottom))] space-y-3 max-h-[85vh] overflow-y-auto" onClick={(e) => e.stopPropagation()}>
      <div className="flex items-center justify-between"><h2 className="font-heading font-bold text-lg text-[#0B3A5C]">Filtres</h2>
        <button type="button" onClick={onClear} className="min-h-[44px] px-2 text-sm font-semibold text-[#1F5FD1]" data-testid="directory-filters-clear">Effacer</button></div>
      {children}
      <button type="button" onClick={onClose} className="w-full min-h-[48px] rounded-xl bg-[#1F5FD1] text-white font-semibold" data-testid="directory-filters-apply">Voir les médecins</button>
    </div>
  </div>));

const strip = (s) => (s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();
const SHORT_SPEC = (l) => (l || "").split(" (")[0];

const PAGE = 10;

const DoctorSkeletons = () => (
  <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-5" data-testid="doctors-skeleton">
    {[0, 1, 2, 3, 4, 5].map((i) => (
      <div key={i} className="bg-white rounded-2xl border border-[#E2E8F0] p-4 space-y-4">
        <div className="flex gap-4">
          <Skeleton className="w-20 h-20 rounded-xl bg-[#E6F4EE]" />
          <div className="flex-1 space-y-2"><Skeleton className="h-4 w-3/4 bg-[#E6F4EE]" /><Skeleton className="h-3 w-1/2 bg-[#E6F4EE]" /><Skeleton className="h-3 w-1/3 bg-[#E6F4EE]" /></div>
        </div>
        <Skeleton className="h-12 w-full bg-[#E6F4EE]" />
      </div>
    ))}
  </div>
);

// Photo du médecin, ou ses initiales sur fond bleu clair (jamais un carré vide).
const DocAvatar = ({ d }) => {
  const [broken, setBroken] = useState(false);
  if (d.photo_url && !broken) return <img src={d.photo_url} alt={titleName(d.name)} width={80} height={80} decoding="async" loading="lazy" className="w-20 h-20 rounded-xl object-cover bg-[#E8EEF9]" onError={() => setBroken(true)} />;
  return <span className="w-20 h-20 shrink-0 rounded-xl bg-[#E8EEF9] text-[#1F5FD1] font-heading font-bold text-xl flex items-center justify-center" data-testid={`doctor-initials-${d.id}`}>{titleName(d.name).replace(/^Dr\s+/, "").split(" ").slice(0, 2).map((w) => w[0]).join("").toUpperCase()}</span>;
};

export default function Directory() {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [meta, setMeta] = useState(() => readCache("/doctors/meta") || { specialties: [], districts: [], cities: [] });
  const [filters, setFilters] = useState({ specialty: params.get("specialty") || "all", city: params.get("city") || (params.get("district") ? "Conakry" : "all"), district: params.get("district") || "all", mode: "all", q: params.get("q") || "" });
  const [found, setFound] = useState(null);
  useEffect(() => {
    const w = strip(params.get("where"));
    if (!w || !meta.cities?.length) return;
    const c = meta.cities.find((x) => strip(x) === w);
    const d = meta.districts.find((x) => strip(x) === w);
    if (c || d) setFilters((f) => ({ ...f, city: c || "Conakry", district: c ? "all" : d }));
  }, [meta.cities, meta.districts, params]);
  const spec = found?.specialty ? (found.generic ? "Médecins" : SHORT_SPEC(found.specialty.label)) : found?.generic ? "Médecins" : filters.specialty !== "all" ? filters.specialty : null;
  const where = found ? found.place : filters.district !== "all" ? `${filters.district}, Conakry` : filters.city !== "all" ? filters.city : null;
  const title = spec ? `${spec}${where ? ` à ${where}` : " en Guinée"} | DocSoins` : where ? `Médecins à ${where} | DocSoins` : "Annuaire des médecins en Guinée | DocSoins";
  const canon = new URLSearchParams(Object.entries({ specialty: found?.specialty && !found.generic ? SHORT_SPEC(found.specialty.label) : filters.specialty !== "all" ? filters.specialty : "", city: found?.place || (filters.city !== "all" ? filters.city : "") }).filter(([, v]) => v)).toString();
  usePageMeta(title, `${spec || "Médecins"} ${where ? `à ${where}` : "en Guinée"} : comparez les praticiens vérifiés, leurs tarifs et prenez rendez-vous en ligne sur DocSoins.`, `/annuaire${canon ? `?${canon}` : ""}`);
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [anyVideo, setAnyVideo] = useState(false);
  const [hasMore, setHasMore] = useState(false);
  const [more, setMore] = useState(false);
  const [searching, setSearching] = useState(false);
  const [noneAtAll, setNoneAtAll] = useState(false);
  const [sheet, setSheet] = useState(false);
  const { user } = useAuth();
  useEffect(() => { api.get("/doctors", { params: { limit: 1 } }).then(({ data }) => setNoneAtAll(!data.total)).catch(() => {}); }, []);

  useEffect(() => {
    cachedGet("/doctors/meta", null, setMeta).catch(() => {});
  }, []);

  const query = useCallback(() => {
    const params = { limit: PAGE };
    if (filters.specialty !== "all") params.specialty = filters.specialty;
    if (filters.city !== "all") params.city = filters.city;
    if (filters.district !== "all") params.district = filters.district;
    if (filters.mode !== "all") params.mode = filters.mode;
    if (filters.q) params.q = filters.q;
    return params;
  }, [filters]);

  const load = useCallback(async () => {
    const params = query();
    if (!readCache("/doctors", params)) setLoading(true);
    try {
      await cachedGet("/doctors", params, (data) => { setItems(data.items); setHasMore(data.total > data.items.length); setAnyVideo(!!data.any_video); setLoading(false); });
    } catch { setLoading(false); }
  }, [query]);

  // Annuaire chargé par groupes de 10 médecins.
  const loadMore = async () => {
    setMore(true);
    try {
      const { data } = await api.get("/doctors", { params: { ...query(), skip: items.length } });
      const next = [...items, ...data.items];
      setItems(next); setHasMore(data.total > next.length);
    } catch { /* réseau */ } finally { setMore(false); }
  };

  useEffect(() => {
    load();
  }, [filters.specialty, filters.city, filters.district, filters.mode]); // eslint-disable-line react-hooks/exhaustive-deps

  const filterFields = (cls) => (
      <div className={cls}>
        <div className="relative lg:col-span-1">
          <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-[#5A6E65]" />
          <Input placeholder="Nom du médecin" className="pl-9" value={filters.q}
            onChange={(e) => setFilters({ ...filters, q: e.target.value })}
            onKeyDown={(e) => e.key === "Enter" && load()} data-testid="search-name-input" />
        </div>
        <Select value={filters.specialty} onValueChange={(v) => setFilters({ ...filters, specialty: v })}>
          <SelectTrigger data-testid="filter-specialty"><SelectValue placeholder="Spécialité" /></SelectTrigger>
          <SelectContent>
            <SelectItem value="all">Toutes spécialités</SelectItem>
            {meta.specialties.map((s) => <SelectItem key={s} value={s}>{s}</SelectItem>)}
          </SelectContent>
        </Select>
        <Select value={filters.city} onValueChange={(v) => setFilters({ ...filters, city: v, district: "all" })}>
          <SelectTrigger data-testid="filter-city"><SelectValue placeholder="Ville" /></SelectTrigger>
          <SelectContent>
            <SelectItem value="all">Toutes les villes</SelectItem>
            {(meta.cities || []).map((c) => <SelectItem key={c} value={c}>{c}</SelectItem>)}
          </SelectContent>
        </Select>
        <Select value={filters.district} onValueChange={(v) => setFilters({ ...filters, district: v })} disabled={filters.city !== "Conakry"}>
          <SelectTrigger data-testid="filter-district"><SelectValue placeholder="Quartier" /></SelectTrigger>
          <SelectContent>
            <SelectItem value="all">{filters.city === "Conakry" ? "Tous les quartiers" : "Quartiers : choisir Conakry"}</SelectItem>
            {meta.districts.map((d) => <SelectItem key={d} value={d}>{d}</SelectItem>)}
          </SelectContent>
        </Select>
        {anyVideo && <Select value={filters.mode} onValueChange={(v) => setFilters({ ...filters, mode: v })}>
          <SelectTrigger data-testid="filter-mode"><SelectValue placeholder="Type" /></SelectTrigger>
          <SelectContent>
            <SelectItem value="all">Présentiel & Vidéo</SelectItem>
            <SelectItem value="VIDEO">Téléconsultation vidéo</SelectItem>
          </SelectContent>
        </Select>}
      </div>);

  return (
    <div>
      {user && SPACE[user.role] && <Link to={SPACE[user.role]} className="inline-flex items-center gap-1 min-h-[44px] text-sm font-semibold text-[#1F5FD1] mb-1" data-testid="directory-back-space"><ArrowLeft className="w-4 h-4" />Retour à mon espace</Link>}
      <h1 className="font-heading text-2xl sm:text-3xl font-bold text-[#1A2E26]">Annuaire des médecins</h1>
      <p className="text-[#5A6E65] mt-1 mb-6">Trouvez un praticien par spécialité, ville ou quartier.</p>
      <SmartSearch onResults={(on) => { setSearching(on); if (!on) setFound(null); }} onFound={setFound} onFilters={() => setSheet(true)} />
      {sheet && <FiltersSheet open onClose={() => { setSheet(false); setSearching(false); load(); }} onClear={() => setFilters({ specialty: "all", city: "all", district: "all", mode: "all", q: "" })}>{filterFields("grid grid-cols-1 gap-3")}</FiltersSheet>}
      {!searching && <>
      <p className="hidden lg:block text-sm font-semibold text-[#0B3A5C] mb-2">Ou parcourez tout l&apos;annuaire</p>

      {filterFields(`hidden lg:grid bg-white rounded-2xl border border-[#E2E8F0] p-4 mb-6 grid-cols-2 ${anyVideo ? "lg:grid-cols-5" : "lg:grid-cols-4"} gap-3`)}

      {loading ? (
        <DoctorSkeletons />
      ) : items.length === 0 && (noneAtAll || (filters.specialty === "all" && filters.city === "all" && filters.district === "all" && filters.mode === "all" && !filters.q)) ? (
        <div className="text-center py-16 text-[#5A6E65]" data-testid="directory-empty">
          <p className="font-heading font-semibold text-[#0B3A5C] text-lg">Aucun médecin pour l&apos;instant.</p>
          <p className="mt-1">Nos premiers médecins partenaires arrivent bientôt. Vous êtes médecin ?{" "}
          <button type="button" onClick={() => navigate("/inscription-pro")} className="text-[#0A6E4F] font-semibold underline" data-testid="directory-join-link">Rejoignez DocSoins.</button></p>
        </div>
      ) : items.length === 0 ? (
        <div className="text-center py-16 text-[#5A6E65]" data-testid="no-results">Aucun médecin ne correspond à votre recherche.</div>
      ) : (
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-5" data-testid="doctors-list">
          {items.map((d) => (
            <div key={d.id} className="bg-white rounded-2xl border border-[#E2E8F0] overflow-hidden hover:shadow-lg hover:border-[#0A6E4F] transition-all" data-testid={`doctor-card-${d.id}`}>
              <div className="flex gap-4 p-4">
                <DocAvatar d={d} />
                <div className="min-w-0 flex-1">
                  <h3 className="font-heading font-bold text-[#1A2E26] truncate">{titleName(d.name)}</h3>
                  <div className="flex items-center gap-1 text-sm text-[#0A6E4F] font-medium"><SpecIcon specialty={d.specialty} />{d.specialty}</div>
                  <div className="flex items-center gap-1 text-xs text-[#5A6E65] mt-0.5"><MapPin className="w-3 h-3" />{placeLabel(d)}</div>
                  <div className="mt-1"><RatingBadge d={d} small /></div>
                </div>
              </div>
              <div className="px-4 pb-4">
                <div className="flex items-center gap-2 mb-3 flex-wrap">
                  {d.video_available && <Badge className="bg-[#E6F4EE] text-[#0A6E4F] hover:bg-[#E6F4EE]"><Video className="w-3 h-3 mr-1" />Vidéo</Badge>}
                  <span className="font-mono-num font-bold text-[#0A6E4F] text-sm ml-auto">{formatGNF(d.consultation_fee_gnf)}</span>
                </div>
                <Button className="w-full h-12 bg-[#0A6E4F] hover:bg-[#00432A]" onClick={() => navigate(`/medecin/${d.id}`)} data-testid={`book-doctor-${d.id}`}>
                  Prendre rendez-vous
                </Button>
              </div>
            </div>
          ))}
        </div>
      )}
      {!loading && hasMore && (
        <div className="flex justify-center mt-6">
          <Button variant="outline" onClick={loadMore} disabled={more} data-testid="directory-load-more">{more ? "Chargement…" : "Voir plus de médecins"}</Button>
        </div>
      )}
      </>}
    </div>
  );
}
