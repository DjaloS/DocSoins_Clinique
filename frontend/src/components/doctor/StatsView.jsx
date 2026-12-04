import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import api from "@/lib/api";
import { formatGNF, METHOD_LABELS } from "@/lib/format";

const card = "bg-white rounded-2xl border border-[#E3E9F0] shadow-[0_1px_2px_rgba(11,58,92,.04),0_6px_18px_rgba(11,58,92,.04)] p-5";
const short = (d) => new Date(`${d}T12:00:00`).toLocaleDateString("fr-FR", { day: "numeric", month: "short" });
const pct = (v) => `${v > 0 ? "+" : ""}${String(Math.round(v || 0)).replace(".", ",")} %`;

export const BackFromPlus = ({ base = "/medecin?v=plus" }) => {
  const [params] = useSearchParams();
  return params.get("from") === "plus" ? <Link to={base} className="lg:hidden inline-flex items-center min-h-[40px] text-sm font-semibold text-[#1F5FD1] mb-1" data-testid="back-from-plus">← Retour</Link> : null;
};

const Bars = ({ days }) => {
  const [tip, setTip] = useState(null);
  const max = Math.max(1, ...days.map((d) => d.n));
  const today = days[days.length - 1]?.date;
  return (
    <div className="overflow-x-auto no-scrollbar" data-testid="stats-bars">
      <div className="relative flex items-end gap-[3px] h-[200px] pt-6" style={{ minWidth: days.length * 5 }} onMouseLeave={() => setTip(null)}>
        {days.map((d, i) => (
          <button key={d.date} type="button" aria-label={`${short(d.date)} : ${d.n} consultation${d.n > 1 ? "s" : ""}`} onMouseEnter={() => setTip(i)} onClick={() => setTip(i)}
            className="flex-1 h-full flex items-end min-w-[6px]" data-testid={`stats-bar-${d.date}`}>
            {!d.closed && <span className={`w-full rounded-t-[4px] ${d.date === today ? "bg-[#0B3A5C]" : "bg-[#1F5FD1]"}`} style={{ height: `${Math.max(d.n ? (d.n / max) * 100 : 0, d.n ? 4 : 1.5)}%` }} />}
          </button>))}
        {tip !== null && days[tip] && <span className="absolute top-0 w-[160px] text-center whitespace-nowrap rounded-lg bg-[#0B3A5C] text-white text-[12px] font-semibold px-2 py-1 pointer-events-none"
          style={{ left: `clamp(0px, calc(${((tip + 0.5) / days.length) * 100}% - 80px), calc(100% - 160px))` }} data-testid="stats-tooltip">{short(days[tip].date)} : {days[tip].n} consultation{days[tip].n > 1 ? "s" : ""}</span>}
      </div>
    </div>
  );
};

const Reviews = ({ profile }) => {
  const [items, setItems] = useState([]);
  useEffect(() => { api.get("/reviews/mine-as-doctor").then(({ data }) => setItems(data.items || [])).catch(() => {}); }, []);
  const n = profile?.review_count || items.length;
  const avg = profile?.rating_avg || (items.length ? items.reduce((s, r) => s + r.rating, 0) / items.length : 0);
  const last = items.find((r) => !r.hidden && r.comment);
  return (
    <section className={card} data-testid="stats-reviews">
      <p className="font-semibold">Avis des patients</p>
      {n ? <>
        <p className="mt-2"><b className="text-[28px] font-semibold">{avg.toFixed(1).replace(".", ",")}</b> <span className="text-sm text-[#5B6E85]">sur 5, {n} avis</span></p>
        {last && <p className="text-sm mt-2">« {last.comment} »</p>}
        {last && <p className="text-[12.5px] text-[#5B6E85] mt-1">{last.patient_name}, {new Date(last.created_at).toLocaleDateString("fr-FR", { day: "numeric", month: "long" })}</p>}
      </> : <p className="text-sm text-[#5B6E85] mt-2" data-testid="stats-no-reviews">Pas encore d&apos;avis</p>}
    </section>
  );
};

const ByMethod = ({ s, methods }) => {
  if (!s.revenue_by_method) return null;
  const total = methods.reduce((t, m) => t + (s.revenue_by_method[m] || 0), 0);
  return (
    <section className={card} data-testid="stats-methods">
      <p className="font-semibold">Recettes par moyen de paiement</p>
      {methods.map((m) => { const p = total ? Math.round((100 * (s.revenue_by_method[m] || 0)) / total) : 0; return (
        <div key={m} className="mt-3" data-testid={`stats-method-${m}`}>
          <div className="flex justify-between text-sm"><span>{m === "CARD" ? "Carte" : METHOD_LABELS[m] || m}</span><b className="font-semibold">{p} %</b></div>
          <div className="h-2 rounded-full bg-[#EEF2F6] mt-1.5"><div className="h-full rounded-full bg-[#1F5FD1]" style={{ width: `${p}%` }} /></div>
        </div>); })}
    </section>
  );
};

// Statistiques (lot 6) : recettes, consultations, rendez-vous manqués, consultations par jour, avis, moyens de paiement.
export const StatsView = ({ profile, clinic }) => {
  const [days, setDays] = useState(30);
  const [s, setS] = useState(null);
  const [methods, setMethods] = useState(["CASH"]);
  useEffect(() => { api.get("/appointments/stats", { params: { days } }).then(({ data }) => setS(data)).catch(() => {}); }, [days]);
  useEffect(() => { if (profile?.id && !clinic) api.get(`/billing/methods/${profile.id}`).then(({ data }) => setMethods(data.active)).catch(() => {}); }, [profile?.id, clinic]);
  const list = s?.consultations_by_day || [];
  const empty = s && !s.total_consultations && !s.total_revenue;
  const tiles = [["Recettes", formatGNF(s?.total_revenue), `${pct(s?.revenue_change_pct)} par rapport à la période précédente`, "revenue"], ["Consultations", s?.total_consultations, pct(s?.consultations_change_pct), "consults"],
    ["Rendez-vous manqués", s?.missed, `${s?.missed_pct} % des rendez-vous`, "missed"]].filter(([, , , k]) => k !== "revenue" || (!clinic && s?.total_revenue !== undefined));
  return (
    <div className="text-[#0B3A5C]" data-testid="doctor-stats">
      <BackFromPlus />
      <div className="flex flex-wrap items-center gap-3 mb-4">
        <h1 className="text-2xl sm:text-[28px] font-semibold flex-1">Statistiques</h1>
        <div className="flex gap-2" data-testid="period-selector">{[7, 30, 90].map((p) => (
          <button key={p} type="button" onClick={() => setDays(p)} aria-pressed={days === p} className={`min-h-[40px] px-4 rounded-full text-sm font-semibold ${days === p ? "bg-[#0B3A5C] text-white" : "bg-white border border-[#E3E9F0]"}`} data-testid={`period-${p}`}>{p} jours</button>))}</div>
      </div>
      {s && <div className={`grid gap-4 mb-4 ${clinic ? "sm:grid-cols-2" : "sm:grid-cols-3"}`}>
        {tiles.map(([l, v, sub, k]) => (
          <div key={k} className={card} data-testid={`stats-${k}`}><p className="text-[13px] text-[#5B6E85]">{l}</p><p className="text-[26px] font-semibold leading-tight mt-1">{v}</p><p className="text-[12.5px] text-[#5B6E85] mt-0.5">{sub}</p></div>))}
      </div>}
      {empty && <p className={`${card} text-sm text-[#5B6E85]`} data-testid="stats-empty">Les statistiques apparaissent après vos premières consultations.</p>}
      {s && !empty && <div className="grid lg:grid-cols-[minmax(0,1fr)_300px] gap-4 items-start">
        <section className={`${card} min-w-0`} data-testid="stats-chart">
          <div className="flex flex-wrap items-baseline justify-between gap-2"><p className="font-semibold">Consultations par jour</p>
            {list.length > 0 && <p className="text-[12.5px] text-[#5B6E85]">{short(list[0].date)} au {short(list[list.length - 1].date)}</p>}</div>
          <Bars days={list} />
          <p className="text-[12.5px] text-[#5B6E85] mt-3">Les jours sans barre sont des jours de fermeture.</p>
        </section>
        <aside className="flex flex-col gap-4 min-w-0"><Reviews profile={profile} />{!clinic && <ByMethod s={s} methods={methods} />}</aside>
      </div>}
    </div>
  );
};
