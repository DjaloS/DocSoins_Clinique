import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Loader2 } from "lucide-react";
import api, { formatApiErrorDetail } from "@/lib/api";
import { hFmt, titleName } from "@/lib/format";

const long = (d) => new Date(`${d}T12:00:00`).toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" });
const card = "bg-white rounded-2xl border border-[#E3E9F0] p-4";

// Lien personnel envoyé après une fermeture exceptionnelle : 3 créneaux, réservation en un toucher.
export default function Rebook() {
  const { token } = useParams();
  const [d, setD] = useState(null);
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");
  const [done, setDone] = useState(null);
  const [busy, setBusy] = useState("");
  const load = useCallback(() => api.get(`/rebook/${token}`).then(({ data }) => setD(data)).catch((e) => setErr(formatApiErrorDetail(e.response?.data?.detail))), [token]);
  useEffect(() => { load(); }, [load]);
  const pick = async (s) => {
    setBusy(s.id); setMsg("");
    try { const { data } = await api.post(`/rebook/${token}`, { slot_id: s.id }); setDone(data); }
    catch (e) { if (e.response?.status === 409) { setMsg("Ce créneau n'est plus libre"); load(); } else setMsg(formatApiErrorDetail(e.response?.data?.detail)); }
    finally { setBusy(""); }
  };
  const wrap = (c) => <div className="max-w-[440px] mx-auto px-4 py-8 text-[#0B3A5C]" data-testid="rebook-page">{c}</div>;
  if (err) return wrap(<p className={card} data-testid="rebook-error">{err}</p>);
  if (!d) return wrap(<Loader2 className="w-6 h-6 animate-spin text-[#1F5FD1]" />);
  if (done) return wrap(<p className={`${card} font-semibold`} data-testid="rebook-done">Rendez-vous confirmé : {long(done.date)} à {hFmt(done.start_time)}</p>);
  const n = titleName(d.doctor.name || "");
  return wrap(<>
    <h1 className="text-xl font-semibold">Choisir un nouveau créneau</h1>
    <p className="text-sm mt-2">Votre rendez-vous du {long(d.date)} à {hFmt(d.start_time)} est annulé : le cabinet est fermé ce jour-là.</p>
    <div className={`${card} flex items-center gap-3 mt-4`}>
      <span className="w-10 h-10 rounded-full bg-[#E8EEF9] text-[#1F5FD1] text-xs font-semibold flex items-center justify-center">{n.replace(/^Dr\s+/, "").split(" ").map((w) => w[0]).join("").slice(0, 2)}</span>
      <span><b className="block text-sm">{n}</b><span className="text-[12.5px] text-[#5B6E85]">{[d.doctor.specialty, d.doctor.district || d.doctor.city].filter(Boolean).join(", ")}</span></span>
    </div>
    {msg && <p className="mt-3 rounded-xl bg-[#FFF8E8] border border-[#F2A516] text-[#5C4510] text-sm px-3 py-2" role="alert" data-testid="rebook-msg">{msg}</p>}
    <div className="flex flex-col gap-2.5 mt-3">{d.slots.map((s) => (
      <div key={s.id} className={`${card} flex items-center justify-between gap-3`} data-testid={`rebook-slot-${s.id}`}>
        <span><b className="block text-sm first-letter:uppercase">{long(s.date)}</b><span className="text-[13px]">{hFmt(s.start_time)}</span></span>
        <button type="button" onClick={() => pick(s)} disabled={!!busy} className="min-h-[44px] px-4 rounded-xl bg-[#1F5FD1] text-white text-sm font-semibold" data-testid={`rebook-pick-${s.id}`}>{busy === s.id ? "…" : "Réserver"}</button>
      </div>))}
      {!d.slots.length && <p className="text-sm text-[#5B6E85]">Aucun créneau libre pour le moment.</p>}
    </div>
    <Link to={`/medecin/${d.doctor_id}`} className="block text-center text-sm text-[#1F5FD1] underline mt-4" data-testid="rebook-all">Voir tous les créneaux</Link>
  </>);
}
