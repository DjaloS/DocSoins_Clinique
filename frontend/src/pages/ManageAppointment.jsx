import { useCallback, useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { Loader2, CalendarX2, CalendarClock } from "lucide-react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import { formatDateFr, formatGNF, STATUS_LABELS, hFmt } from "@/lib/format";
import { DocSoinsLogo } from "@/components/DocSoinsLogo";

// Lien reçu par e-mail : le patient annule ou déplace son rendez-vous sans se connecter.
export default function ManageAppointment() {
  const { token } = useParams();
  const [a, setA] = useState(null);
  const [error, setError] = useState("");
  const [moving, setMoving] = useState(false);
  const [busy, setBusy] = useState(false);
  const load = useCallback(() => api.get(`/followup/manage/${token}`).then(({ data }) => setA(data)).catch((e) => setError(formatApiErrorDetail(e.response?.data?.detail))), [token]);
  useEffect(() => { load(); }, [load]);
  const run = async (fn, msg) => { setBusy(true); try { await fn(); toast.success(msg); setMoving(false); await load(); } catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); } finally { setBusy(false); } };
  const cancel = () => { if (window.confirm("Annuler ce rendez-vous ?")) run(() => api.post(`/followup/manage/${token}/cancel`), "Rendez-vous annulé"); };
  const move = (slotId) => run(() => api.post(`/followup/manage/${token}/move`, { slot_id: slotId }), "Rendez-vous déplacé");

  return (
    <div className="min-h-screen bg-[#F6FAF7] px-4 py-6">
      <div className="max-w-md mx-auto space-y-4">
        <DocSoinsLogo size={28} />
        {error && <p className="text-sm text-[#C92A2A]" data-testid="manage-error">{error}</p>}
        {!a && !error && <Loader2 className="w-5 h-5 animate-spin text-[#0A6E4F]" />}
        {a && (
          <div className="bg-white rounded-2xl border border-[#E2E8F0] p-4 space-y-3" data-testid="manage-appt">
            <h1 className="font-heading text-xl font-bold text-[#1A2E26]">Votre rendez-vous</h1>
            <p className="text-sm">{a.doctor_name}<br /><b>{formatDateFr(a.date)} à <span className="font-mono-num">{hFmt(a.start_time)}</span></b></p>
            <p className="text-sm" data-testid="manage-status">Statut : {STATUS_LABELS[a.status] || a.status}{a.status === "CANCELLED" ? "" : ` · ${a.fee_gnf ? `${formatGNF(a.fee_gnf)} à régler au cabinet` : "gratuit"}`}</p>
            {a.status !== "CANCELLED" && (
              <div className="flex flex-wrap gap-2">
                <button type="button" onClick={cancel} disabled={busy || !!a.cancel_block} className="inline-flex items-center gap-1.5 px-4 min-h-[48px] rounded-xl border border-[#C92A2A] text-[#C92A2A] text-sm disabled:opacity-40" data-testid="manage-cancel"><CalendarX2 className="w-4 h-4" />Annuler</button>
                <button type="button" onClick={() => setMoving(!moving)} disabled={busy || !!a.move_block} className="inline-flex items-center gap-1.5 px-4 min-h-[48px] rounded-xl border border-[#0A6E4F] text-[#0A6E4F] text-sm disabled:opacity-40" data-testid="manage-move"><CalendarClock className="w-4 h-4" />Déplacer</button>
              </div>
            )}
            {a.status !== "CANCELLED" && (a.cancel_block || a.move_block) && <p className="text-xs text-[#8A5A00]" data-testid="manage-block">{a.move_block || a.cancel_block}</p>}
            {moving && (
              <div className="grid grid-cols-2 gap-1.5" data-testid="manage-slots">
                {a.slots.map((s) => <button key={s.id} type="button" onClick={() => move(s.id)} disabled={busy} className="min-h-[44px] rounded-xl border border-[#E2E8F0] text-xs" data-testid={`manage-slot-${s.id}`}>{formatDateFr(s.date)} · <span className="font-mono-num">{s.start_time}</span></button>)}
                {a.slots.length === 0 && <p className="text-sm text-[#5A6E65] col-span-2">Aucun créneau libre : contactez le cabinet.</p>}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
