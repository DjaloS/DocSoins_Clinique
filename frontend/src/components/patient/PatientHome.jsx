import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Plus, Search } from "lucide-react";
import api from "@/lib/api";
import { putSecure, getSecure } from "@/lib/offlineQueue";
import { titleName } from "@/lib/format";
import { useAuth } from "@/context/AuthContext";
import { NextApptCard, LatestDocs, DocStrip, QuickCards, SecureNote } from "@/components/patient/HomeCards";

const get = (url, params) => api.get(url, { params }).then((r) => r.data);

// Contrôle conseillé sans rendez-vous par le médecin, avec un bouton pour réserver.
const ControlAdvice = () => {
  const navigate = useNavigate();
  const [items, setItems] = useState([]);
  useEffect(() => { get("/consultations/mine/control-advice").then((d) => setItems(d.items)).catch(() => {}); }, []);
  return items.map((c) => (
    <div key={c.finished_at} className="rounded-[18px] border border-[#C9D9F5] bg-[#F4F8FF] p-4 flex flex-wrap items-center gap-3" data-testid="home-control-advice">
      <p className="flex-1 min-w-[12rem] text-sm text-[#0B3A5C]"><b>Contrôle conseillé dans {c.label}</b><br />par {titleName(c.doctor_name)}, sans rendez-vous pour l&apos;instant.</p>
      <button type="button" onClick={() => navigate(`/medecin/${c.doctor_id}`)} className="min-h-[44px] px-4 rounded-xl bg-[#1F5FD1] text-white text-sm font-semibold" data-testid="home-control-book">Réserver le contrôle</button>
    </div>
  ));
};

// Données de l'accueil, gardées chiffrées sur le téléphone pour l'affichage sans réseau.
const useHomeData = (uid) => {
  const [d, setD] = useState(null);
  const load = useCallback(async () => {
    try {
      const [ap, rx, dl, rb, sh] = await Promise.all([get("/appointments/mine"), get("/prescriptions/mine", { limit: 3 }), get("/deliveries/mine"),
        get("/appointments/mine/rebook"), get("/care/shares")]);
      const docs = [...rx.items.map((p) => ({ type: "rx", ref_id: p.id, date: p.created_at, doctor_name: p.doctor_name })),
        ...dl.items.filter((x) => x.type !== "rx").map((x) => ({ type: x.type, ref_id: x.ref_id, date: x.sent_at, doctor_name: x.doctor_name, detail: x.detail, label: x.label }))]
        .sort((x, y) => (y.date || "").localeCompare(x.date || "")).slice(0, 3);
      const up = ap.items.filter((a) => a.is_upcoming).sort((x, y) => `${x.date}${x.start_time}`.localeCompare(`${y.date}${y.start_time}`));
      const v = { next: up[0] || null, upcoming: up.length, past: ap.items.length - up.length, docs, rebook: rb.items, access: sh.items.filter((s) => s.level === "full").length };
      setD(v); putSecure(`home:${uid}`, v);
    } catch {
      setD((await getSecure(`home:${uid}`)) || { next: null, upcoming: 0, past: 0, docs: [], rebook: [], access: 0 });
    }
  }, [uid]);
  useEffect(() => { load(); }, [load]);
  return [d, load];
};

const SearchBar = () => {
  const navigate = useNavigate();
  const [q, setQ] = useState("");
  return (
    <form role="search" onSubmit={(e) => { e.preventDefault(); navigate(q.trim() ? `/annuaire?q=${encodeURIComponent(q.trim())}` : "/annuaire"); }}
      className="flex items-center gap-2 h-12 px-4 rounded-2xl border-2 border-[#1F5FD1]/70 bg-white focus-within:border-[#1F5FD1]" data-testid="home-search">
      <Search className="w-5 h-5 text-[#1F5FD1] shrink-0" />
      <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Médecin, spécialité, ville…" aria-label="Rechercher un médecin"
        className="flex-1 min-w-0 bg-transparent outline-none text-sm text-[#0B3A5C] placeholder:text-[#7A8A99]" data-testid="home-search-input" />
    </form>
  );
};

export default function PatientHome() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [d, reload] = useHomeData(user.id);
  const side = d && (d.docs.length > 0 || d.rebook.length > 0);
  return (
    <div className="space-y-4 md:space-y-5" data-testid="patient-home">
      <div className="flex items-center justify-between gap-4">
        <h1 className="font-heading text-[21px] md:text-3xl font-bold text-[#0B3A5C] min-w-0 truncate" data-testid="patient-hello">Bonjour {titleName(user.name).split(" ")[0]}</h1>
        <button type="button" onClick={() => navigate("/annuaire")} className="hidden md:inline-flex shrink-0 items-center gap-2 min-h-[48px] px-5 rounded-2xl bg-[#1F5FD1] hover:bg-[#174BB0] text-white font-semibold transition-colors" data-testid="home-book-btn"><Plus className="w-5 h-5" />Prendre rendez-vous</button>
      </div>
      <SearchBar />
      {!d ? <div className="h-48 rounded-[18px] bg-[#EEF1F5] animate-pulse" data-testid="home-loading" /> : (
        <div className={`grid grid-cols-1 gap-4 lg:gap-5 items-start ${side ? "lg:grid-cols-[minmax(0,1fr)_360px]" : ""}`}>
          <div className="space-y-4 min-w-0">
            <NextApptCard a={d.next} onChanged={reload} />
            <ControlAdvice />
            <DocStrip docs={d.docs} className="lg:hidden" />
            <QuickCards upcoming={d.upcoming} access={d.access} />
          </div>
          {side && <div className="hidden lg:block"><LatestDocs docs={d.docs} rebook={d.rebook} /></div>}
        </div>
      )}
      <SecureNote />
    </div>
  );
}
