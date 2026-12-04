import { useEffect, useState } from "react";
import { CalendarPlus, Sparkles, Loader2, CheckCircle2 } from "lucide-react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import { formatDateFr, formatGNF, hFmt } from "@/lib/format";
import { useAiStatus, refreshAiStatus, AI_TERMS } from "@/lib/aiStatus";
import { Input } from "@/components/ui/input";
import { DateField } from "@/components/DateField";

const QUICK = [["72 h", 3], ["1 semaine", 7], ["2 semaines", 14], ["1 mois", 30], ["3 mois", 90]];
const plus = (days) => new Date(Date.now() + days * 864e5).toISOString().slice(0, 10);
const chip = "shrink-0 px-3 min-h-[44px] rounded-xl border text-sm";

const Fee = ({ free, setFree, fee, setFee }) => (
  <div className="flex flex-wrap items-center gap-3 text-sm" data-testid="followup-fee">
    <label className="flex items-center gap-2 min-h-[44px]"><input type="radio" className="w-5 h-5 accent-[#1F5FD1]" checked={free} onChange={() => setFree(true)} data-testid="followup-fee-free" />Gratuit</label>
    <label className="flex items-center gap-2 min-h-[44px]"><input type="radio" className="w-5 h-5 accent-[#1F5FD1]" checked={!free} onChange={() => setFree(false)} data-testid="followup-fee-paid" />Montant</label>
    {!free && <Input className="h-11 w-36 font-mono-num" inputMode="numeric" value={fee} onChange={(e) => setFee(e.target.value.replace(/\D/g, ""))} data-testid="followup-fee-amount" />}
    <span className="text-xs text-[#5B6E85] basis-full">Le patient paie directement le cabinet : DocSoins n&apos;encaisse rien.</span>
  </div>
);

// Étape « Prochain rendez-vous » (facultative) : créneaux libres du médecin, réservation sur son seul clic.
export const FollowUpSection = ({ patientId, form, onBooked }) => {
  const ai = useAiStatus();
  const [date, setDate] = useState("");
  const [days, setDays] = useState(null);
  const [slot, setSlot] = useState(null);
  const [manualAt, setManualAt] = useState({ date: "", time: "" });
  const [free, setFree] = useState(true);
  const [fee, setFee] = useState("");
  const [hint, setHint] = useState(null);
  const [busy, setBusy] = useState("");
  const [booked, setBooked] = useState(null);
  const [terms, setTerms] = useState(false);
  const accept = async () => { await api.post("/ai/accept-terms"); await refreshAiStatus(); setTerms(false); toast.success("Conditions acceptées"); };

  useEffect(() => {
    if (!date) return;
    setSlot(null); setDays(null);
    api.get("/followup/slots", { params: { from_date: date } }).then(({ data }) => { setDays(data.days); setFee((f) => f || String(data.default_fee_gnf || "")); }).catch(() => setDays([]));
  }, [date]);

  const suggest = async () => {
    if (!ai.terms_accepted) { setTerms(true); return; }
    setBusy("ai");
    try { const { data } = await api.post("/followup/suggest", { note: form.note, motif: form.motif }); setHint(data); if (data.days) setDate(plus(data.days)); else toast.message("Aucune mention de contrôle trouvée dans les notes"); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); } finally { setBusy(""); refreshAiStatus(); }
  };
  const book = async (manual) => {
    setBusy("book");
    try {
      const target = manual ? { date: manualAt.date || date, start_time: manualAt.time } : { slot_id: slot.id };
      const { data } = await api.post("/followup/book", { patient_id: patientId, ...target, fee_gnf: free ? 0 : Number(fee || 0) });
      setBooked(data); onBooked(data); toast.success(`Contrôle réservé le ${formatDateFr(data.date)} à ${hFmt(data.start_time)}${data.sms === "simulated" ? ". Confirmation SMS simulée" : ""}`);
    } catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); } finally { setBusy(""); }
  };

  if (booked) return <p className="text-sm text-[#1F5FD1] flex items-center gap-2" data-testid="followup-booked"><CheckCircle2 className="w-4 h-4" />Contrôle réservé le {formatDateFr(booked.date)} à {hFmt(booked.start_time)} · {booked.fee_gnf ? formatGNF(booked.fee_gnf) : "gratuit"}. Le patient a reçu la confirmation avec un lien pour annuler ou déplacer.</p>;
  return (
    <div className="space-y-3" data-testid="followup-section">
      <p className="text-xs text-[#5B6E85]">Facultatif : vous pouvez terminer la consultation sans planifier de contrôle.</p>
      <div className="flex gap-2 overflow-x-auto pb-1">
        {QUICK.map(([l, d]) => <button key={d} type="button" onClick={() => { setHint(null); setDate(plus(d)); }} className={`${chip} ${date === plus(d) ? "bg-[#1F5FD1] text-white border-[#1F5FD1]" : "bg-white border-[#E2E8F0]"}`} data-testid={`followup-quick-${d}`}>{l}</button>)}
        <DateField min="today" value={date} onChange={setDate} testId="followup-date" className="w-48 shrink-0" />
      </div>
      {ai?.available && !ai.paused && (
        <button type="button" onClick={suggest} disabled={busy === "ai" || !(form.note || form.motif)} className={`${chip} inline-flex items-center gap-1.5 border-[#E2E8F0]`} data-testid="followup-ai-suggest">
          {busy === "ai" ? <Loader2 className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4" />}Repérer le délai dans les notes
        </button>
      )}
      {terms && (
        <div className="rounded-xl border border-[#C9D9F5] bg-[#F4F8FF] p-3 text-xs space-y-2" data-testid="followup-ai-terms">
          <p>{AI_TERMS}</p>
          <button type="button" onClick={accept} className="px-3 min-h-[44px] rounded-xl bg-[#1F5FD1] text-white text-sm" data-testid="followup-ai-terms-accept">J&apos;accepte</button>
        </div>
      )}
      {hint?.days && <p className="text-xs text-[#8A5A00] bg-[#FFF4DB] rounded-lg p-2" data-testid="followup-ai-hint">Suggestion automatique d&apos;après « {hint.quote} » : contrôle vers le {formatDateFr(plus(hint.days))}. Choisissez un créneau et confirmez vous-même.</p>}
      {date && days === null && <Loader2 className="w-4 h-4 animate-spin text-[#1F5FD1]" />}
      {days?.length === 0 && (
        <div className="rounded-xl border border-[#E2E8F0] p-3 space-y-2" data-testid="followup-no-slots">
          <p className="text-sm text-[#5F7085]">Aucun créneau libre sur les 14 jours suivants. Saisissez la date et l&apos;heure à la main :</p>
          <Fee free={free} setFree={setFree} fee={fee} setFee={setFee} />
          <div className="flex flex-wrap gap-2">
            <input type="date" min={new Date().toISOString().slice(0, 10)} value={manualAt.date || date} onChange={(e) => setManualAt({ ...manualAt, date: e.target.value })} className="h-11 rounded-xl border border-[#E2E8F0] px-3 text-[15px]" data-testid="followup-manual-date" />
            <input type="time" step="300" value={manualAt.time} onChange={(e) => setManualAt({ ...manualAt, time: e.target.value })} className="h-11 rounded-xl border border-[#E2E8F0] px-3 text-[15px]" data-testid="followup-manual-time" />
            <button type="button" disabled={!(manualAt.date || date) || !manualAt.time || busy === "book" || (!free && !Number(fee))} onClick={() => book(true)} className="min-h-[44px] px-4 rounded-xl bg-[#1F5FD1] text-white text-sm font-semibold disabled:opacity-40" data-testid="followup-manual-book">Réserver ce contrôle</button>
          </div>
        </div>
      )}
      {days?.map((d) => (
        <div key={d.date} data-testid={`followup-day-${d.date}`}>
          <p className="text-xs font-semibold text-[#0B3A5C] mb-1">{formatDateFr(d.date)}</p>
          <div className="flex flex-wrap gap-1.5">
            {d.slots.map((s) => <button key={s.id} type="button" onClick={() => setSlot(s)} className={`px-3 min-h-[44px] rounded-xl border font-mono-num text-sm ${slot?.id === s.id ? "bg-[#1F5FD1] text-white border-[#1F5FD1]" : "bg-white border-[#E2E8F0]"}`} data-testid={`followup-slot-${s.id}`}>{hFmt(s.start_time)}</button>)}
          </div>
        </div>
      ))}
      {slot && (
        <>
          <Fee free={free} setFree={setFree} fee={fee} setFee={setFee} />
          <button type="button" onClick={() => book(false)} disabled={busy === "book" || (!free && !Number(fee))} className="w-full inline-flex items-center justify-center gap-2 rounded-xl border-2 border-[#1F5FD1] text-[#1F5FD1] min-h-[48px] text-sm font-medium" data-testid="followup-book">
            {busy === "book" ? <Loader2 className="w-4 h-4 animate-spin" /> : <CalendarPlus className="w-4 h-4" />}Réserver le contrôle le {formatDateFr(slot.date)} à {hFmt(slot.start_time)}
          </button>
        </>
      )}
    </div>
  );
};
