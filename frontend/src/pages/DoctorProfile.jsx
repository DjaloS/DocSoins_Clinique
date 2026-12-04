import { useEffect, useState } from "react";
import { useParams, useNavigate, useSearchParams } from "react-router-dom";
import api, { formatApiErrorDetail, isNetworkError } from "@/lib/api";
import { cachedGet } from "@/lib/cache";
import { enqueue } from "@/lib/offlineQueue";
import { usePersistentState } from "@/lib/persistentState";
import { useAuth } from "@/context/AuthContext";
import { formatGNF, formatDateFr, isPastSlot, titleName, hFmt } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Textarea } from "@/components/ui/textarea";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Label } from "@/components/ui/label";
import { MapPin, Video, Stethoscope, Loader2, Languages, Clock, CheckCircle2, ArrowLeft } from "lucide-react";
import { RatingBadge, PublicReviews } from "@/components/Reviews";
import { toast } from "sonner";
import { WaitlistButton } from "@/components/WaitlistButton";
import { ShareRecordButton } from "@/components/CareAccess";
import { OnlinePayPanel } from "@/components/OnlinePayPanel";
import { usePageMeta, placeLabel } from "@/lib/seo";
import { ConsentCheck, useConsentState } from "@/components/ConsentCheck";

const PAY_LABELS = { CASH: "Espèces", ORANGE_MONEY: "Orange Money", MTN_MOMO: "MTN MoMo", CARD: "Carte au cabinet" };
const payText = (d) => {
  const m = d?.payment_methods?.length ? d.payment_methods : ["CASH"];
  return m.length === 1 && m[0] === "CASH" ? "Paiement en espèces au cabinet" : `Paiement directement auprès du médecin : ${m.map((x) => PAY_LABELS[x]).join(", ")}`;
};

export default function DoctorProfile() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { user } = useAuth();
  const [doctor, setDoctor] = useState(null);
  const [slots, setSlots] = useState([]);
  const [selectedDate, setSelectedDate] = useState(null);
  const [selectedSlot, setSelectedSlot] = useState(null);
  const [mode, setMode] = useState("IN_PERSON");
  const [reason, setReason, clearReason] = usePersistentState(`reason:${id}`, "");
  const [booking, setBooking] = useState(false);
  const [confirmed, setConfirmed] = useState(null);
  const consent = useConsentState(id, null, user?.role === "patient");
  const [consentOk, setConsentOk] = useState(true);
  useEffect(() => { if (consent) setConsentOk(consent.default_checked !== false); }, [consent]);
  const [notFound, setNotFound] = useState(false);

  const [searchParams] = useSearchParams();
  const wantedSlot = searchParams.get("slot");

  useEffect(() => {
    setConfirmed(null);
    cachedGet(`/doctors/${id}`, null, (data) => setDoctor(data)).catch(() => setNotFound(true));
    cachedGet("/slots", { doctor_id: id }, (data, fromCache) => {
      setSlots(data.items);
      const w = data.items.find((s) => s.id === wantedSlot);
      if (w) { setSelectedDate(w.date); setSelectedSlot(w); }
      else if (wantedSlot && !fromCache) toast.error("Ce créneau a déjà été réservé par un autre patient");
    }).catch(() => {});
  }, [id, wantedSlot]);
  usePageMeta(doctor ? `${titleName(doctor.name)}, ${doctor.specialty} à ${doctor.city || "Conakry"} | DocSoins` : undefined,
    doctor ? `Prenez rendez-vous en ligne avec ${titleName(doctor.name)}, ${doctor.specialty} à ${doctor.city || "Conakry"}${doctor.district && doctor.district !== doctor.city ? ` (${doctor.district})` : ""}. Tarif et créneaux disponibles sur DocSoins.` : undefined);

  if (!doctor && notFound) return (
    <div className="max-w-[420px] mx-auto text-center py-16 px-4 text-[#0B3A5C]" data-testid="doctor-not-found">
      <h1 className="text-xl font-semibold">Ce médecin n&apos;est pas disponible</h1>
      <p className="text-sm text-[#5B6E85] mt-2">Ce médecin est introuvable ou sa fiche n&apos;est pas disponible pour le moment.</p>
      <button type="button" onClick={() => navigate("/annuaire")} className="mt-5 min-h-[44px] px-5 rounded-xl bg-[#1F5FD1] text-white text-sm font-semibold" data-testid="doctor-not-found-back">← Retour à l&apos;annuaire</button>
    </div>);
  if (!doctor) return <div className="flex justify-center py-20"><Loader2 className="w-8 h-8 animate-spin text-[#1F5FD1]" /></div>;

  const dates = [...new Set(slots.map((s) => s.date))].sort();
  const daySlots = slots.filter((s) => s.date === (selectedDate || dates[0]));
  const activeDate = selectedDate || dates[0];

  const book = async () => {
    if (!user) { toast.error("Connectez-vous pour réserver"); navigate("/login"); return; }
    if (!selectedSlot) { toast.error("Choisissez un créneau"); return; }
    setBooking(true);
    const payload = { client_ref: crypto.randomUUID(), slot_id: selectedSlot.id, mode, reason, doctor_id: doctor.id, date: selectedSlot.date, start_time: selectedSlot.start_time };
    const queueIt = async () => {
      await enqueue("book", user.id, payload);
      clearReason();
      setConfirmed({ queued: true, doctor_name: doctor.name, date: selectedSlot.date, start_time: selectedSlot.start_time, mode, fee_gnf: doctor.consultation_fee_gnf });
      toast.success("Hors ligne : réservation en attente d'envoi");
    };
    try {
      if (!navigator.onLine) { await queueIt(); return; }
      const { data } = await api.post("/appointments/book", { slot_id: payload.slot_id, mode, reason, client_ref: payload.client_ref, record_consent: consent?.show ? consentOk : undefined });
      clearReason();
      setConfirmed(data);
      toast.success(data.online_payment_required ? "Créneau réservé. Réglez pour confirmer." : "Rendez-vous confirmé.");
    } catch (e) {
      if (isNetworkError(e)) await queueIt().catch(() => toast.error(formatApiErrorDetail()));
      else toast.error(formatApiErrorDetail(e.response?.data?.detail));
    } finally {
      setBooking(false);
    }
  };

  if (confirmed) {
    return (
      <div className="max-w-lg mx-auto text-center py-10" data-testid="booking-confirmation">
        <div className="w-16 h-16 rounded-full bg-[#E6F4EE] flex items-center justify-center mx-auto mb-4">
          <CheckCircle2 className="w-8 h-8 text-[#0A6E4F]" />
        </div>
        <h1 className="font-heading text-2xl font-bold text-[#1A2E26]">{confirmed.queued ? "Réservation en attente d'envoi" : confirmed.online_payment_required && confirmed.status === "PENDING" ? "Paiement requis" : "Rendez-vous confirmé"}</h1>
        {confirmed.queued && <p className="text-sm text-[#8A5A00] mt-2" data-testid="booking-queued">Vous êtes hors ligne. La réservation sera envoyée automatiquement dès le retour du réseau ; vous serez prévenu si le créneau n&apos;est plus libre.</p>}
        <div className="bg-white rounded-2xl border border-[#E2E8F0] p-6 mt-6 text-left space-y-2">
          <p className="text-sm"><span className="text-[#5A6E65]">Médecin :</span> <strong>{titleName(confirmed.doctor_name)}</strong></p>
          <p className="text-sm"><span className="text-[#5A6E65]">Date :</span> <strong>{formatDateFr(confirmed.date)} à {confirmed.start_time}</strong></p>
          <p className="text-sm"><span className="text-[#5A6E65]">Mode :</span> <strong>{confirmed.mode === "VIDEO" ? "Téléconsultation vidéo" : "Présentiel"}</strong></p>
          <p className="text-sm"><span className="text-[#5A6E65]">Tarif :</span> <strong className="font-mono-num text-[#0A6E4F]">{formatGNF(confirmed.fee_gnf)}</strong></p>
          {confirmed.online_payment_required
            ? <div className="pt-3 border-t border-[#E2E8F0]"><OnlinePayPanel appt={confirmed} onPaid={() => setConfirmed({ ...confirmed, status: "CONFIRMED" })} /></div>
            : <p className="text-xs text-[#1A2E26] bg-[#F3F6F4] rounded-lg p-2 mt-2" data-testid="confirmation-payment"><strong>{payText(doctor)}</strong></p>}
        </div>
        <Button className="mt-6 bg-[#0A6E4F] hover:bg-[#00432A]" onClick={() => navigate("/patient")} data-testid="goto-my-appointments">Voir mes rendez-vous</Button>
      </div>
    );
  }

  return (
    <div>
      <button onClick={() => navigate("/annuaire")} className="inline-flex items-center gap-1 min-h-[44px] text-sm text-[#5A6E65] mb-2 hover:text-[#0A6E4F]" data-testid="profile-back-directory">
        <ArrowLeft className="w-4 h-4" /> Annuaire
      </button>
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-1 min-w-0">
          <div className="bg-white rounded-2xl border border-[#E2E8F0] p-6 text-center">
            {doctor.photo_url ? <img src={doctor.photo_url} alt={titleName(doctor.name)} width={112} height={112} loading="lazy" decoding="async" className="w-28 h-28 rounded-2xl object-cover mx-auto bg-[#E8EEF9]" onError={(e) => { e.target.style.display = "none"; }} />
              : <span className="w-28 h-28 rounded-2xl mx-auto bg-[#E8EEF9] text-[#1F5FD1] font-heading font-bold text-3xl flex items-center justify-center" data-testid="doctor-profile-initials">{titleName(doctor.name).replace(/^Dr\s+/, "").split(" ").slice(0, 2).map((w) => w[0]).join("")}</span>}
            <h1 className="font-heading text-xl font-bold text-[#1A2E26] mt-4">{titleName(doctor.name)}</h1>
            <div className="flex items-center justify-center gap-1 text-sm text-[#0A6E4F] font-medium mt-1"><Stethoscope className="w-4 h-4" /><span data-testid="doctor-profile-specialty">{doctor.specialty} · {placeLabel(doctor)}{doctor.secondary_specialties?.length ? ` · Pratique aussi : ${doctor.secondary_specialties.join(", ")}` : ""}</span></div>
            <div className="flex items-center justify-center gap-1 text-sm text-[#5A6E65] mt-1"><MapPin className="w-3.5 h-3.5" />{doctor.address}</div>
            <div className="flex justify-center mt-2"><RatingBadge d={doctor} /></div>
            {doctor.video_available && <Badge className="bg-[#E6F4EE] text-[#0A6E4F] mt-3 hover:bg-[#E6F4EE]"><Video className="w-3 h-3 mr-1" />Téléconsultation disponible</Badge>}
            <div className="mt-4 pt-4 border-t border-[#E2E8F0] text-left">
              {doctor.languages?.length > 0 && <div className="flex items-start gap-1.5 text-xs text-[#5A6E65] mb-2" data-testid="doctor-profile-languages"><Languages className="w-3.5 h-3.5 mt-0.5 shrink-0" /><span>Langues de consultation : {[...doctor.languages].sort((a, b) => a.localeCompare(b, "fr", { sensitivity: "base" })).join(", ")}</span></div>}
              <p className="text-sm text-[#5A6E65] leading-relaxed">{doctor.bio}</p>
              <div className="font-mono-num font-bold text-[#0A6E4F] text-xl mt-3">{formatGNF(doctor.consultation_fee_gnf)}</div>
              <p className="text-xs text-[#5A6E65] mt-2" data-testid="doctor-payment-methods">
                {payText(doctor)}
              </p>
            </div>
          </div>
        </div>

        <div className="lg:col-span-2 min-w-0">
          <div className="bg-white rounded-2xl border border-[#E2E8F0] p-6">
            <h2 className="font-heading text-lg font-bold text-[#1A2E26] mb-4">Choisissez un créneau</h2>

            <div className="flex gap-2 overflow-x-auto pb-2 mb-4" data-testid="date-picker">
              {dates.map((d) => (
                <button key={d} onClick={() => { setSelectedDate(d); setSelectedSlot(null); }}
                  className={`min-h-[48px] px-4 py-2 rounded-xl text-xs font-medium whitespace-nowrap border transition-colors ${activeDate === d ? "bg-[#0A6E4F] text-white border-[#0A6E4F]" : "bg-white text-[#5A6E65] border-[#E2E8F0] hover:border-[#0A6E4F]"}`}
                  data-testid={`date-${d}`}>
                  {formatDateFr(d)}
                </button>
              ))}
            </div>

            <div className="grid grid-cols-3 sm:grid-cols-5 gap-3 mb-6" data-testid="slots-grid">
              {daySlots.map((s) => (
                <button key={s.id} onClick={() => !isPastSlot(s) && setSelectedSlot(s)} disabled={isPastSlot(s)} aria-disabled={isPastSlot(s)}
                  className={`min-h-[48px] flex items-center justify-center gap-1 py-2 rounded-lg text-sm font-mono-num border transition-colors ${isPastSlot(s) ? "bg-[#F3F6F4] text-[#B5C2BC] border-[#E2E8F0] line-through cursor-not-allowed pointer-events-none" : selectedSlot?.id === s.id ? "bg-[#0A6E4F] text-white border-[#0A6E4F]" : "bg-white text-[#1A2E26] border-[#E2E8F0] hover:border-[#0A6E4F]"}`}
                  data-testid={`slot-${s.start_time}`}>
                  <Clock className="w-3 h-3" />{hFmt(s.start_time)}
                </button>
              ))}
              {daySlots.length === 0 && <p className="col-span-full text-sm font-medium text-[#B45309] bg-[#FFF7E8] rounded-xl p-3" data-testid="no-slots">Aucun créneau disponible. Inscrivez-vous sur la liste d'attente ci-dessous pour être prévenu dès qu'une place se libère.</p>}
            </div>

            {doctor.video_available && (
            <div className="mb-4">
              <Label className="mb-2 block">Type de consultation</Label>
              <RadioGroup value={mode} onValueChange={setMode} className="flex gap-3">
                <label className={`flex-1 flex items-center gap-2 p-3 rounded-xl border cursor-pointer ${mode === "IN_PERSON" ? "border-[#0A6E4F] bg-[#E6F4EE]" : "border-[#E2E8F0]"}`}>
                  <RadioGroupItem value="IN_PERSON" data-testid="mode-in-person" /> <span className="text-sm font-medium">Présentiel</span>
                </label>
                <label className={`flex-1 flex items-center gap-2 p-3 rounded-xl border ${!doctor.video_available ? "opacity-40 cursor-not-allowed" : "cursor-pointer"} ${mode === "VIDEO" ? "border-[#0A6E4F] bg-[#E6F4EE]" : "border-[#E2E8F0]"}`}>
                  <RadioGroupItem value="VIDEO" disabled={!doctor.video_available} data-testid="mode-video" />
                  <span className="text-sm font-medium flex items-center gap-1"><Video className="w-3.5 h-3.5" />Vidéo</span>
                </label>
              </RadioGroup>
            </div>
            )}

            <div className="mb-4">
              <Label htmlFor="reason" className="mb-2 block">Motif (optionnel)</Label>
              <Textarea id="reason" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Décrivez brièvement le motif de consultation" data-testid="reason-input" />
            </div>
            <div className="mb-4"><ConsentCheck state={consent} doctorName={doctor.name} checked={consentOk} onChange={setConsentOk} /></div>

            <Button className="w-full bg-[#0A6E4F] hover:bg-[#00432A] h-11" disabled={booking || !selectedSlot} onClick={book} data-testid="confirm-booking-btn">
              {booking ? <Loader2 className="w-4 h-4 animate-spin" /> : selectedSlot ? `Confirmer le ${formatDateFr(activeDate)} à ${selectedSlot.start_time}` : "Sélectionnez un créneau"}
            </Button>
            <p className="text-xs text-[#5A6E65] mt-2" data-testid="booking-policy">Annulation gratuite à tout moment avant l'heure du rendez-vous. Déplacement jusqu'à 48 h avant. Le paiement se fait directement auprès du médecin, en espèces au cabinet.</p>
            <WaitlistButton doctorId={doctor.id} />
            <ShareRecordButton doctorId={doctor.id} />
            <PublicReviews doctorId={doctor.id} />
          </div>
        </div>
      </div>
    </div>
  );
}
