import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import api, { formatApiErrorDetail } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { formatDateFr } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { BellRing, BellOff, Plus, X, Loader2 } from "lucide-react";
import { toast } from "sonner";
import { DateField } from "@/components/DateField";

export const WaitlistButton = ({ doctorId }) => {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [entry, setEntry] = useState(null);
  const [dates, setDates] = useState([]);
  const [newDate, setNewDate] = useState("");
  const [busy, setBusy] = useState(false);
  const isPatient = user && user.role === "patient";

  const load = useCallback(() => {
    if (!isPatient) return;
    api.get("/waitlist/mine").then(({ data }) => setEntry(data.items.find((e) => e.doctor_id === doctorId) || null));
  }, [isPatient, doctorId]);
  useEffect(() => { load(); }, [load]);

  const join = async () => {
    if (!user) { navigate("/login"); return; }
    setBusy(true);
    try { const { data } = await api.post("/waitlist", { doctor_id: doctorId, preferred_dates: dates }); setEntry(data); toast.success("Inscrit sur la liste d'attente : vous serez prévenu par e-mail"); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
    finally { setBusy(false); }
  };
  const leave = async () => {
    setBusy(true);
    try { await api.delete(`/waitlist/${entry.id}`); setEntry(null); toast.success("Retiré de la liste d'attente"); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
    finally { setBusy(false); }
  };

  if (user && !isPatient) return null;
  return (
    <div className="mt-4 rounded-xl border border-dashed border-[#0A6E4F]/40 bg-[#F7FBF9] p-4" data-testid="waitlist-box">
      <p className="text-sm font-medium text-[#1A2E26] flex items-center gap-2"><BellRing className="w-4 h-4 text-[#0A6E4F]" />Aucun créneau ne vous convient ?</p>
      {entry ? (
        <div className="mt-2">
          <p className="text-xs text-[#0A6E4F]" data-testid="waitlist-joined">Vous êtes sur la liste d'attente{entry.preferred_dates.length ? ` (${entry.preferred_dates.map(formatDateFr).join(", ")})` : " (toutes dates)"}. Un e-mail vous préviendra dès qu'un créneau se libère.</p>
          <Button size="sm" variant="ghost" className="mt-1 text-[#C92A2A]" disabled={busy} onClick={leave} data-testid="waitlist-leave-btn"><BellOff className="w-4 h-4 mr-1" />Quitter la liste</Button>
        </div>
      ) : (
        <div className="mt-2 space-y-2">
          <p className="text-xs text-[#5A6E65]">Inscrivez-vous : dès qu'un patient annule, tous les inscrits sont prévenus par e-mail et le premier qui réserve obtient le créneau.</p>
          <div className="flex gap-2">
            <DateField min="today" value={newDate} onChange={setNewDate} testId="waitlist-date-input" className="flex-1" />
            <Button type="button" variant="outline" className="h-11 w-11 rounded-xl border-[#E2E8F0] shrink-0" aria-label="Ajouter la date" onClick={() => { if (newDate && !dates.includes(newDate)) setDates([...dates, newDate].sort()); setNewDate(""); }} data-testid="waitlist-date-add"><Plus className="w-4 h-4" /></Button>
          </div>
          {dates.length > 0 && (
            <div className="flex flex-wrap gap-1">
              {dates.map((d) => <span key={d} className="text-xs bg-[#E6F4EE] text-[#0A6E4F] rounded-full px-2 py-0.5 inline-flex items-center gap-1">{formatDateFr(d)}<button onClick={() => setDates(dates.filter((x) => x !== d))} aria-label="Retirer"><X className="w-3 h-3" /></button></span>)}
            </div>
          )}
          <Button size="sm" className="bg-[#0A6E4F] hover:bg-[#00432A] h-auto min-h-[40px] whitespace-normal text-left max-w-full" disabled={busy} onClick={join} data-testid="waitlist-join-btn">
            {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <><BellRing className="w-4 h-4 mr-1 shrink-0" />M'inscrire sur la liste d'attente {dates.length ? "(dates choisies)" : "(toutes dates)"}</>}
          </Button>
        </div>
      )}
    </div>
  );
};
