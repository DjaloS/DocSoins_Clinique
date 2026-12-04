import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { MapPin, Video, FileText, Receipt, CalendarDays, ClipboardList, ShieldCheck, ArrowRight, Lock } from "lucide-react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import { titleName, formatGNF, hFmt } from "@/lib/format";
import { downloadIcs } from "@/components/NextAppointment";
import { downloadDeliveredDoc } from "@/components/MyDocuments";
import { downloadPrescriptionPDF } from "@/lib/prescriptionPdf";
import { RescheduleDialog } from "@/components/RescheduleDialog";
import { AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle } from "@/components/ui/alert-dialog";
import { LiveDay } from "@/components/patient/LiveDay";
import { WaitlistToggle } from "@/components/patient/WaitlistToggle";

const navy = "rounded-[18px] bg-[#0B3A5C] text-white p-4 sm:p-6";
const white = "bg-white rounded-[18px] border border-[#E2E8F0] p-5";
const ghostBtn = "min-h-[44px] px-4 rounded-xl border border-white/40 text-sm font-semibold hover:bg-white/10 transition-colors";
const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const longDate = (iso) => cap(new Date(`${iso}T00:00:00`).toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" }));
const shortDate = (iso) => new Date(iso).toLocaleDateString("fr-FR", { day: "numeric", month: "short" });
const hhmm = (t) => hFmt(t);
const shortDay = (iso) => cap(new Date(`${iso}T00:00:00`).toLocaleDateString("fr-FR", { weekday: "short", day: "numeric", month: "short" }));
const inDays = (iso) => {
  const t = new Date(); t.setHours(0, 0, 0, 0);
  const d = Math.round((new Date(`${iso}T00:00:00`) - t) / 86400000);
  return d <= 0 ? "aujourd'hui" : d === 1 ? "demain" : `dans ${d} jours`;
};
export const initialsOf = (n) => titleName(n).replace(/^Dr\s+/, "").split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join("");

const Tile = ({ big, small, testId, wide }) => (
  <div className={`rounded-xl bg-white/10 px-3 sm:px-4 py-3 min-w-0 ${wide ? "col-span-2 sm:col-span-1" : ""}`} data-testid={testId}><p className="font-heading font-bold text-base sm:text-lg leading-tight">{big}</p><p className="text-sm text-white/75">{small}</p></div>
);

const Address = ({ a }) => {
  if (a.mode === "VIDEO") return <div className="rounded-xl bg-white/10 px-4 py-3 flex items-center gap-2 text-sm" data-testid="next-appt-address"><Video className="w-4 h-4 text-[#F2A516]" />Téléconsultation vidéo</div>;
  const city = (a.clinic_city || "").trim().toLowerCase(), dist = (a.clinic_district || "").trim().toLowerCase(), name = (a.clinic_name || "").trim().toLowerCase();
  const street = (a.clinic_street || "").split(",").map((x) => x.trim()).filter((x) => x && ![city, dist, name, "guinée"].includes(x.toLowerCase()));
  const line = [...street, a.clinic_district, a.clinic_city].filter((x) => x && x.trim()).join(", ");
  return (
    <div className="rounded-xl bg-white/10 px-4 py-3 flex items-start gap-2.5" data-testid="next-appt-address">
      <MapPin className="w-4 h-4 text-[#F2A516] mt-0.5 shrink-0" />
      <div className="min-w-0 text-sm"><p className="font-semibold">{a.clinic_name || "Cabinet"}</p>{line && <p className="text-white/80">{line}</p>}</div>
    </div>
  );
};

// Carte bleu marine « Mon prochain rendez-vous » (ou rien de prévu).
export const NextApptCard = ({ a, onChanged }) => {
  const navigate = useNavigate();
  const [moving, setMoving] = useState(null);
  const [cancel, setCancel] = useState(false);
  if (!a) return (
    <section className="bg-white rounded-2xl border border-[#E2E8F0] p-3 sm:p-4 flex items-center gap-3" data-testid="next-appt-none">
      <span className="w-10 h-10 rounded-xl bg-[#E8EEF9] hidden sm:flex items-center justify-center shrink-0"><CalendarDays className="w-5 h-5 text-[#1F5FD1]" /></span>
      <span className="flex-1 min-w-0"><b className="block font-heading text-[13px] sm:text-base text-[#0B3A5C] whitespace-nowrap">Aucun rendez-vous à venir</b><span className="block text-xs text-[#5F7085]">Réservez en quelques clics.</span></span>
      <button type="button" onClick={() => navigate("/annuaire")} className="min-h-[44px] px-2 text-sm font-semibold text-[#1F5FD1]" data-testid="next-appt-none-book">Réserver</button>
    </section>
  );
  const doCancel = async () => {
    try { await api.post(`/appointments/${a.id}/cancel`, { reason: "" }); toast.success("Rendez-vous annulé, le créneau a été libéré"); onChanged(); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
  };
  return (
    <section className={navy} data-testid="next-appt-card">
      <p className="text-xs font-bold uppercase tracking-wider text-[#F2A516]">Mon prochain rendez-vous</p>
      <p className="font-heading text-xl sm:text-2xl font-bold mt-2" data-testid="next-appt-doctor">{titleName(a.doctor_name)}</p>
      <p className="text-sm text-white/75">{[a.specialty, a.clinic_name].filter(Boolean).join(" · ")}</p>
      <div className="sm:hidden mt-3" data-testid="next-appt-when-mobile">
        <p className="font-heading font-bold text-lg">{shortDay(a.date)} · {hhmm(a.start_time)}</p>
        <p className="text-xs text-white/75">Arrivez 10 min avant{a.fee_gnf > 0 ? ` · ${formatGNF(a.fee_gnf)} ${a.payment_status === "PAID" ? "déjà réglé" : "au cabinet"}` : " · tarif au cabinet"}</p>
      </div>
      <div className="hidden sm:grid grid-cols-3 gap-2.5 mt-4">
        <Tile big={longDate(a.date)} small={inDays(a.date)} testId="next-appt-date" />
        <Tile big={hhmm(a.start_time)} small="arrivez 10 min avant" testId="next-appt-time" />
        {a.fee_gnf > 0 && <Tile wide big={formatGNF(a.fee_gnf)} small={a.payment_status === "PAID" ? "déjà réglé" : "à régler au cabinet"} testId="next-appt-fee" />}
      </div>
      <div className="mt-2.5"><Address a={a} /></div>
      {a.date === new Date().toISOString().slice(0, 10) && <LiveDay a={a} />}
      <div className="grid grid-cols-3 sm:flex sm:flex-wrap items-center gap-2 mt-3 sm:mt-4">
        <button type="button" onClick={() => downloadIcs(a)} className="min-h-[44px] px-2 sm:px-4 rounded-xl bg-white text-[#0B3A5C] text-sm font-semibold" data-testid="next-appt-add-calendar"><span className="sm:hidden">Agenda</span><span className="hidden sm:inline">Ajouter à mon agenda</span></button>
        <button type="button" onClick={() => setMoving(a)} disabled={!a.can_move} className={`${ghostBtn} px-2 disabled:opacity-40 disabled:cursor-not-allowed`} data-testid="next-appt-move">Déplacer</button>
        <button type="button" onClick={() => setCancel(true)} disabled={!a.can_cancel} className={`${ghostBtn} px-2 disabled:opacity-40`} data-testid="next-appt-cancel">Annuler</button>
      </div>
      {!a.can_move && <p className="text-xs text-white/65 mt-1" data-testid="next-appt-move-reason">Déplacement possible jusqu&apos;à 48 h avant</p>}
      <WaitlistToggle a={a} />
      {a.date !== new Date().toISOString().slice(0, 10) && <p className="hidden sm:block text-xs text-white/65 mt-1">Rappel par e-mail la veille. Annulation gratuite avant l&apos;heure.</p>}
      <RescheduleDialog appt={moving} onClose={() => setMoving(null)} onDone={() => { setMoving(null); onChanged(); }} />
      <AlertDialog open={cancel} onOpenChange={setCancel}>
        <AlertDialogContent data-testid="home-cancel-dialog">
          <AlertDialogHeader><AlertDialogTitle>Annuler ce rendez-vous ?</AlertDialogTitle>
            <AlertDialogDescription>{titleName(a.doctor_name)}, {longDate(a.date)} à {hhmm(a.start_time)}. Le créneau sera libéré et le médecin prévenu.</AlertDialogDescription></AlertDialogHeader>
          <AlertDialogFooter><AlertDialogCancel data-testid="home-cancel-keep">Garder</AlertDialogCancel>
            <AlertDialogAction className="bg-[#B42318] hover:bg-[#912018]" onClick={doCancel} data-testid="home-cancel-confirm">Annuler le rendez-vous</AlertDialogAction></AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </section>
  );
};

const DOC_LABEL = { rx: "Ordonnance", report: "Compte rendu", receipt: "Reçu" };
const useDocActions = (d) => {
  const navigate = useNavigate();
  const dl = async () => {
    try { const { data } = await api.get(`/deliveries/doc/${d.type}/${d.ref_id}`); await downloadDeliveredDoc(d.type, data.data); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
  };
  const pdf = async () => {
    try { const { data } = await api.get(`/prescriptions/${d.ref_id}/document`); await downloadPrescriptionPDF(data); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
  };
  const view = () => navigate(`/patient?tab=documents&rx=${d.ref_id}`);
  return { dl, pdf, view };
};
const docWho = (d) => (d.type === "receipt" && d.detail ? d.detail : `Dr ${titleName(d.doctor_name).replace(/^Dr\s+/, "").split(/\s+/).pop()}`);

// Petite carte document (défilement horizontal sur téléphone).
const DocMini = ({ d }) => {
  const { dl, view } = useDocActions(d);
  const Icon = d.type === "receipt" ? Receipt : FileText;
  const l = "min-h-[44px] min-w-[44px] inline-flex items-center justify-center text-sm font-semibold text-[#1F5FD1]";
  return (
    <li className="snap-start shrink-0 w-[156px] bg-white rounded-2xl border border-[#E2E8F0] p-3" data-testid={`home-docmini-${d.type}-${d.ref_id}`}>
      <p className="flex items-center gap-1.5 font-heading font-bold text-sm text-[#0B3A5C]"><Icon className="w-4 h-4 text-[#1F5FD1]" />{DOC_LABEL[d.type] || d.label}</p>
      <p className="text-xs text-[#5F7085] truncate mt-0.5">{shortDate(d.date)} · {docWho(d)}</p>
      <p className="mt-1 flex items-center gap-1"><button type="button" onClick={d.type === "rx" ? view : dl} className={l} data-testid={`home-docmini-view-${d.ref_id}`}>Voir</button>
        {d.type === "rx" && <><span className="text-[#94A3B8]">·</span><button type="button" onClick={view} className={l} data-testid={`home-docmini-qr-${d.ref_id}`}>QR</button></>}</p>
    </li>
  );
};

export const DocStrip = ({ docs, className = "" }) => (docs.length === 0 ? null : (
  <section className={className} data-testid="home-doc-strip">
    <div className="flex items-center justify-between mb-2"><p className="text-xs font-bold uppercase tracking-wider text-[#5F7085]">Mes derniers documents</p>
      <Link to="/patient?tab=documents" className="min-h-[44px] inline-flex items-center text-sm font-semibold text-[#1F5FD1]" data-testid="home-doc-strip-all">Tout voir</Link></div>
    <ul className="flex gap-3 overflow-x-auto snap-x pb-1 -mx-4 px-4">{docs.map((d) => <DocMini key={`${d.type}-${d.ref_id}`} d={d} />)}</ul>
  </section>
));

const DocRow = ({ d }) => {
  const { dl, pdf, view } = useDocActions(d);
  const pill = "min-h-[36px] px-3 rounded-lg border border-[#E2E8F0] text-xs font-semibold text-[#1F5FD1] hover:bg-[#E8EEF9] whitespace-nowrap";
  const Icon = d.type === "receipt" ? Receipt : FileText;
  return (
    <li className="py-2.5 space-y-2" data-testid={`home-doc-${d.type}-${d.ref_id}`}>
      <div className="flex items-center gap-2.5 min-w-0">
        <span className={`w-8 h-8 rounded-lg flex items-center justify-center shrink-0 ${d.type === "receipt" ? "bg-[#FFF4DC]" : "bg-[#E8EEF9]"}`}><Icon className={`w-4 h-4 ${d.type === "receipt" ? "text-[#8A5A00]" : "text-[#1F5FD1]"}`} /></span>
        <b className="text-sm text-[#0B3A5C] shrink-0">{DOC_LABEL[d.type] || d.label}</b>
        <span className="text-xs text-[#5F7085] truncate">{shortDate(d.date)} · {docWho(d)}</span>
      </div>
      <div className="flex gap-2 pl-[42px]">
        <button type="button" onClick={d.type === "rx" ? view : dl} className={pill} data-testid={`home-doc-view-${d.ref_id}`}>Voir</button>
        <button type="button" onClick={d.type === "rx" ? pdf : dl} className={pill} data-testid={`home-doc-dl-${d.ref_id}`}>Télécharger</button>
        {d.type === "rx" && <button type="button" onClick={view} className={pill} data-testid={`home-doc-qr-${d.ref_id}`}>QR</button>}
      </div>
    </li>
  );
};

export const LatestDocs = ({ docs, rebook }) => (
  <section className={white} data-testid="home-latest-docs">
    <h2 className="font-heading font-bold text-[#0B3A5C] text-lg">Mes derniers documents</h2>
    {docs.length === 0 ? <p className="text-sm text-[#5F7085] mt-2" data-testid="home-docs-empty">Vos documents apparaîtront ici après votre consultation.</p>
      : <ul className="divide-y divide-[#EEF1F5] mt-1">{docs.map((d) => <DocRow key={`${d.type}-${d.ref_id}`} d={d} />)}</ul>}
    <Link to="/patient?tab=documents" className="inline-flex items-center gap-1 min-h-[44px] text-sm font-semibold text-[#1F5FD1]" data-testid="home-all-docs">Tous mes documents<ArrowRight className="w-4 h-4" /></Link>
    <p className="text-xs text-[#5F7085] bg-[#F4F6F8] rounded-xl px-3 py-2.5">Vos ordonnances restent consultables même sans réseau.</p>
    {rebook.length > 0 && <div className="mt-4" data-testid="home-rebook">
      <p className="font-heading font-bold text-[#0B3A5C]">Reprendre rendez-vous</p>
      <ul className="mt-1">{rebook.map((r) => (
        <li key={r.doctor_id} className="flex items-center gap-3 py-2" data-testid={`rebook-${r.doctor_id}`}>
          <span className="w-10 h-10 rounded-full bg-[#E8EEF9] text-[#0B3A5C] text-xs font-bold flex items-center justify-center shrink-0">{initialsOf(r.doctor_name)}</span>
          <span className="flex-1 min-w-0"><b className="block text-sm text-[#0B3A5C] truncate">{titleName(r.doctor_name)}</b>
            <span className="block text-xs text-[#5F7085]">{r.next_slot ? `Prochain créneau : ${inDays(r.next_slot.date)} ${hFmt(r.next_slot.start_time)}` : "Aucun créneau libre pour l'instant"}</span></span>
          <Link to={r.next_slot ? `/medecin/${r.doctor_id}?slot=${r.next_slot.id}` : `/medecin/${r.doctor_id}`} className="min-h-[44px] inline-flex items-center px-2 text-sm font-semibold text-[#1F5FD1]" data-testid={`rebook-btn-${r.doctor_id}`}>Réserver</Link>
        </li>))}</ul>
    </div>}
  </section>
);

// « Accès rapide » : 4 petites tuiles en 2 × 2.
export const QuickCards = ({ upcoming, access }) => {
  const cards = [
    [CalendarDays, "Rendez-vous", upcoming ? `${upcoming} à venir` : "Aucun à venir", "/patient?tab=appointments", "home-card-appts"],
    [FileText, "Documents", "Ordonnances, reçus", "/patient?tab=documents", "home-card-docs"],
    [ClipboardList, "Mon dossier", "Allergies, antécédents", "/patient?tab=dmp", "home-card-dmp"],
    [ShieldCheck, "Accès au dossier", access ? `${access} médecin${access > 1 ? "s" : ""}` : "Aucun médecin", "/patient?tab=access", "home-card-access"],
  ];
  return (
    <section data-testid="home-quick-cards">
      <p className="text-xs font-bold uppercase tracking-wider text-[#5F7085] mb-2">Accès rapide</p>
      <div className="grid grid-cols-2 gap-3">
        {cards.map(([Icon, t, s, to, tid]) => (
          <Link key={tid} to={to} className="bg-white rounded-2xl border border-[#E2E8F0] p-3 sm:p-4 min-h-[96px] flex flex-col gap-1.5 hover:border-[#1F5FD1] transition-colors" data-testid={tid}>
            <span className="w-8 h-8 rounded-lg bg-[#E8EEF9] flex items-center justify-center"><Icon className="w-4 h-4 text-[#1F5FD1]" /></span>
            <b className="font-heading text-sm text-[#0B3A5C] leading-tight whitespace-nowrap">{t}</b><span className="text-xs text-[#5F7085] leading-snug">{s}</span>
          </Link>))}
      </div>
    </section>
  );
};

export const SecureNote = () => (
  <p className="flex items-center gap-2 text-xs text-[#5F7085] px-1" data-testid="home-secure-note"><Lock className="w-3.5 h-3.5 shrink-0" />Votre dossier est protégé et chiffré.</p>
);
