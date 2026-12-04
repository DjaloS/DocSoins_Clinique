import { useEffect, useState } from "react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";

const link = "inline-flex items-center min-h-[44px] text-sm font-semibold text-[#F2A516] hover:underline";

// « Me prévenir si un créneau plus tôt se libère » pour ce rendez-vous (inscription / désinscription).
export const WaitlistToggle = ({ a }) => {
  const [entry, setEntry] = useState(undefined);
  useEffect(() => {
    api.get("/waitlist/mine").then(({ data }) => setEntry(data.items.find((e) => e.appointment_id === a.id) || null)).catch(() => setEntry(null));
  }, [a.id]);
  const join = async () => {
    try { const { data } = await api.post("/waitlist", { doctor_id: a.doctor_id, appointment_id: a.id }); setEntry(data); toast.success("Vous serez prévenu si un créneau plus tôt se libère"); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
  };
  const leave = async () => {
    try { await api.delete(`/waitlist/${entry.id}`); setEntry(null); toast.success("Vous êtes retiré de la liste d'attente"); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
  };
  if (entry === undefined) return null;
  if (entry) return (
    <p className="text-sm text-white/85 flex flex-wrap items-center gap-x-2" data-testid="waitlist-joined">
      Vous serez prévenu si un créneau plus tôt se libère.
      <button type="button" onClick={leave} className={link} data-testid="waitlist-leave">Me désinscrire</button>
    </p>
  );
  return <button type="button" onClick={join} className={link} data-testid="next-appt-waitlist">Me prévenir si un créneau plus tôt se libère</button>;
};
