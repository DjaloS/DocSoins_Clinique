import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import api from "@/lib/api";
import { formatDateFr, titleName, hFmt } from "@/lib/format";
import { CalendarClock, MapPin, Video, Search, CalendarPlus } from "lucide-react";

const icsStamp = (date, time) => `${date.replace(/-/g, "")}T${time.replace(":", "")}00Z`;
const icsEscape = (s) => (s || "").replace(/([,;\\])/g, "\\$1");

const plus30 = (t) => {
  const m = Number(t.slice(0, 2)) * 60 + Number(t.slice(3)) + 30;
  return `${String(Math.floor(m / 60) % 24).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
};

// Fichier .ics ouvert par l'agenda du téléphone (Guinée = UTC+0), rappels 24 h et 2 h avant.
export const downloadIcs = (a) => {
  const end = a.end_time || plus30(a.start_time);
  const where = a.mode === "VIDEO" ? "Téléconsultation vidéo DocSoins" : [a.clinic_name, a.clinic_address].filter(Boolean).join(", ");
  const ics = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//DocSoins//RDV//FR", "BEGIN:VEVENT",
    `UID:${a.id}@docsoins.com`, `DTSTAMP:${new Date().toISOString().replace(/[-:]/g, "").split(".")[0]}Z`,
    `DTSTART:${icsStamp(a.date, a.start_time)}`, `DTEND:${icsStamp(a.date, end)}`,
    `SUMMARY:${icsEscape(`RDV ${a.doctor_name}`)}`, `LOCATION:${icsEscape(where)}`,
    `DESCRIPTION:${icsEscape(`${a.specialty || "Consultation"}, DocSoins`)}`,
    "BEGIN:VALARM", "TRIGGER:-PT24H", "ACTION:DISPLAY", "DESCRIPTION:Rappel RDV demain", "END:VALARM",
    "BEGIN:VALARM", "TRIGGER:-PT2H", "ACTION:DISPLAY", "DESCRIPTION:Rappel RDV dans 2 h", "END:VALARM",
    "END:VEVENT", "END:VCALENDAR"].join("\r\n");
  const url = URL.createObjectURL(new Blob([ics], { type: "text/calendar;charset=utf-8" }));
  const link = Object.assign(document.createElement("a"), { href: url, download: `rdv-docsoins-${a.date}.ics` });
  document.body.appendChild(link); link.click(); link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};

const dayDiff = (iso) => {
  const t = new Date(); t.setHours(0, 0, 0, 0);
  return Math.round((new Date(`${iso}T00:00:00`) - t) / 86400000);
};
const whenLabel = (iso) => {
  const d = dayDiff(iso);
  return d <= 0 ? "Aujourd'hui" : d === 1 ? "Demain" : `Dans ${d} jours`;
};

// Barre de recherche affichée quand aucun rendez-vous n'est à venir.
const QuickSearch = () => {
  const navigate = useNavigate();
  const [q, setQ] = useState("");
  const go = (e) => { e.preventDefault(); navigate(`/annuaire${q.trim() ? `?q=${encodeURIComponent(q.trim())}` : ""}`); };
  return (
    <form onSubmit={go} className="w-full sm:w-96 flex items-center gap-2 rounded-2xl bg-white border-2 border-[#0A6E4F]/30 focus-within:border-[#0A6E4F] p-1.5 transition-colors" data-testid="next-appt-empty">
      <Search className="w-5 h-5 text-[#0A6E4F] ml-2 shrink-0" />
      <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Médecin, spécialité, quartier…" aria-label="Rechercher un médecin"
        className="flex-1 min-w-0 h-11 bg-transparent outline-none text-sm text-[#1A2E26]" data-testid="home-search-input" />
      <button type="submit" className="h-11 px-4 rounded-xl bg-[#0A6E4F] text-white text-sm font-semibold hover:bg-[#00432A] transition-colors" data-testid="home-search-btn">Rechercher</button>
    </form>
  );
};

// Carte « Prochain rendez-vous » affichée à côté de l'avatar du patient.
export const NextAppointment = () => {
  const [next, setNext] = useState(undefined);

  useEffect(() => {
    api.get("/appointments/mine", { params: { scope: "upcoming", limit: 1 } })
      .then(({ data }) => setNext(data.items[0] || null)).catch(() => setNext(null));
  }, []);

  if (next === undefined) return <div className="h-[84px] w-full sm:w-80 rounded-2xl bg-[#EEF3F0] animate-pulse" data-testid="next-appt-loading" />;
  if (!next) return <QuickSearch />;
  return (
    <div className="w-full sm:w-80 rounded-2xl bg-[#0A6E4F] text-white px-4 py-3 shadow-sm" data-testid="next-appt-card">
      <div className="flex items-center justify-between text-[11px] uppercase tracking-wider text-white/70">
        <span className="flex items-center gap-1.5"><CalendarClock className="w-3.5 h-3.5" />Prochain rendez-vous</span>
        <span className="rounded-full bg-white/15 px-2 py-0.5 normal-case tracking-normal font-semibold text-white" data-testid="next-appt-when">{whenLabel(next.date)}</span>
      </div>
      <div className="font-heading font-bold mt-1.5" data-testid="next-appt-datetime">{formatDateFr(next.date)} · <span className="font-mono-num">{hFmt(next.start_time)}</span></div>
      <div className="text-sm text-white/90 truncate" data-testid="next-appt-doctor">{titleName(next.doctor_name)}{next.specialty ? ` · ${next.specialty}` : ""}</div>
      <div className="text-xs text-white/70 flex items-center gap-1 mt-0.5 truncate">
        {next.mode === "VIDEO" ? <><Video className="w-3 h-3 shrink-0" />Téléconsultation vidéo</> : <><MapPin className="w-3 h-3 shrink-0" />{next.clinic_name || next.clinic_address || "Au cabinet"}</>}
      </div>
      <button type="button" onClick={() => downloadIcs(next)} data-testid="next-appt-add-calendar"
        className="mt-3 w-full min-h-[44px] rounded-xl bg-white text-[#00432A] text-sm font-semibold flex items-center justify-center gap-2 transition-[background-color,transform] hover:bg-[#E6F4EE] active:scale-[0.98]">
        <CalendarPlus className="w-4 h-4" />Ajouter à mon calendrier
      </button>
    </div>
  );
};
