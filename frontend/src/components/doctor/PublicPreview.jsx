import { useEffect, useState } from "react";
import api from "@/lib/api";
import { titleName, formatGNF, hFmt } from "@/lib/format";
import { RatingBadge } from "@/components/Reviews";

const initials = (n) => titleName(n).replace(/^Dr\s+/, "").split(" ").filter(Boolean).slice(0, 2).map((w) => w[0]).join("");
const Row = ({ k, children }) => <div className="grid grid-cols-[110px_1fr] gap-3 py-2.5 border-t border-[#EEF2F6] text-sm"><span className="text-[#5B6E85]">{k}</span><b className="font-semibold">{children}</b></div>;

const LANG_FR = { Pular: "Poular", "Guerzé (Kpèlè)": "Guerzé" };
const place = (d) => { const a = d.address || ""; return [a, ...[d.district, d.city].filter((x) => x && !a.toLowerCase().includes(x.toLowerCase()))].filter(Boolean).join(", "); };

// Aperçu de la fiche publique, telle que la voient les patients (sans quitter l'espace médecin).
export const PublicPreview = ({ doctorId, profile, onBack, onEdit }) => {
  const [pub, setD] = useState(null);
  const d = pub || profile;
  const [slots, setSlots] = useState([]);
  const [vis, setVis] = useState(null);
  useEffect(() => {
    api.get(`/doctors/${doctorId}`).then(({ data }) => setD(data)).catch(() => {});
    api.get("/slots", { params: { doctor_id: doctorId } }).then(({ data }) => setSlots(data.items || [])).catch(() => {});
    api.get("/doctors/visibility/me").then(({ data }) => setVis(data)).catch(() => {});
  }, [doctorId]);
  useEffect(() => {
    const k = (e) => { if (e.key === "Escape") onBack(); };
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [onBack]);
  const day = slots[0]?.date;
  const daySlots = slots.filter((s) => s.date === day).slice(0, 12);
  const missing = vis && !vis.visible ? (vis.completion?.missing || vis.missing || []).map((m) => (m.label || "").toLowerCase()).filter(Boolean) : [];
  return (
    <div className="text-[#0B3A5C]" data-testid="public-preview">
      <div className="sticky top-0 z-30 bg-[#0B3A5C] text-white rounded-2xl px-4 py-3 flex flex-wrap items-center gap-3 mb-4" data-testid="public-preview-bar">
        <button type="button" onClick={onBack} className="min-h-[44px] px-4 rounded-xl border border-white/40 text-sm font-semibold" data-testid="public-preview-back">← Retour<span className="hidden sm:inline"> à Mon cabinet</span></button>
        <div className="flex-1 min-w-[12rem]">
          <p className="font-semibold text-sm">Aperçu de votre fiche publique, telle que la voient les patients</p>
          {missing.length > 0 && <p className="text-[12.5px] text-[#C9D9F5]" data-testid="public-preview-missing">Votre fiche n&apos;est pas encore visible : il manque {missing.join(", ")}</p>}
        </div>
        <button type="button" onClick={onEdit} className="min-h-[44px] px-4 rounded-xl bg-[#F2A516] text-[#0B3A5C] text-sm font-semibold" data-testid="public-preview-edit">Modifier ma fiche</button>
      </div>
      {d && (
        <div className="grid lg:grid-cols-[minmax(0,1fr)_320px] gap-4 items-start" data-testid="public-preview-body">
          <div className="min-w-0 bg-white border border-[#E3E9F0] rounded-2xl p-5">
            <div className="flex items-center gap-4">
              {d.photo_url ? <img src={d.photo_url} alt={titleName(d.name)} className="w-20 h-20 rounded-full object-cover" />
                : <span className="w-20 h-20 rounded-full bg-[#E8EEF9] text-[#1F5FD1] text-2xl font-semibold flex items-center justify-center">{initials(d.name)}</span>}
              <div className="min-w-0">
                <p className="text-xl font-semibold" data-testid="public-preview-name">{titleName(d.name)}</p>
                <p className="text-sm text-[#5B6E85]">{d.specialty}</p>
                <div className="flex flex-wrap items-center gap-2 mt-1.5">
                  {d.is_verified !== false && <span className="rounded-full bg-[#E8EEF9] text-[#1A52B8] text-[12px] font-semibold px-2.5 py-0.5" data-testid="public-preview-verified">Médecin vérifié par DocSoins</span>}
                  <RatingBadge d={d} />
                </div>
              </div>
            </div>
            <div className="mt-4">
              <Row k="Adresse">{place(d) || "Non renseignée"}</Row>
              <Row k="Consultation">{d.consultation_fee_gnf ? `${formatGNF(d.consultation_fee_gnf)}, payée au cabinet` : "Tarif non renseigné"}</Row>
              <Row k="Langues">{d.languages?.length ? d.languages.map((l) => LANG_FR[l] || l).join(", ") : "Non renseignées"}</Row>
              {d.secondary_specialties?.length > 0 && <Row k="Aussi">{d.secondary_specialties.join(", ")}</Row>}
            </div>
          </div>
          <div className="min-w-0 bg-white border border-[#E3E9F0] rounded-2xl p-5" data-testid="public-preview-slots">
            <p className="font-semibold">Prendre rendez-vous</p>
            {day && <p className="text-[13px] text-[#5B6E85] mt-1 first-letter:uppercase">{new Date(`${day}T12:00:00`).toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" })}</p>}
            <div className="grid grid-cols-3 gap-2 mt-3">{daySlots.map((s) => <span key={s.id} aria-disabled className="min-h-[40px] rounded-xl border border-[#E3E9F0] bg-[#F4F6F8] text-[#9AA9BC] text-sm flex items-center justify-center cursor-not-allowed">{hFmt(s.start_time)}</span>)}</div>
            {!daySlots.length && <p className="text-sm text-[#5B6E85] mt-2">Aucun créneau publié.</p>}
            <p className="text-[12.5px] text-[#5B6E85] mt-3">Aperçu : la réservation est désactivée pour vous.</p>
          </div>
        </div>
      )}
    </div>
  );
};
