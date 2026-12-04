import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Loader2 } from "lucide-react";
import api, { formatApiErrorDetail } from "@/lib/api";
import { titleName, hFmt } from "@/lib/format";

const day = (iso) => new Date(`${iso}T00:00:00`).toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" });

// Lien « Prendre ce créneau » reçu par la liste d'attente : le premier qui clique l'obtient.
export default function ClaimSlot() {
  const [params] = useSearchParams();
  const slot = params.get("slot"), w = params.get("w");
  const [o, setO] = useState(null);
  const [state, setState] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    api.get(`/waitlist/offer/${slot}`, { params: { w } }).then(({ data }) => { setO(data); if (data.taken) setState("taken"); else if (!data.active) setState("closed"); })
      .catch((e) => setState(formatApiErrorDetail(e.response?.data?.detail)));
  }, [slot, w]);
  const take = async () => {
    setBusy(true);
    try { await api.post("/waitlist/claim", { slot_id: slot, entry_id: w }); setState("done"); }
    catch (e) { setState(e.response?.status === 409 ? "taken" : formatApiErrorDetail(e.response?.data?.detail)); }
    finally { setBusy(false); }
  };
  const msg = { done: "C'est fait : ce créneau est à vous. Votre ancien rendez-vous est libéré.", taken: "Ce créneau a déjà été pris.",
    closed: "Votre inscription sur la liste d'attente est terminée." }[state] || state;
  return (
    <div className="max-w-md bg-white rounded-2xl border border-[#E2E8F0] p-5 space-y-3" data-testid="claim-slot">
      <h1 className="font-heading font-bold text-xl text-[#0B3A5C]">Un créneau plus tôt s&apos;est libéré</h1>
      {o && <p className="text-[#0B3A5C]" data-testid="claim-slot-when">{titleName(o.doctor_name)}, {day(o.date)} à {hFmt(o.start_time)}</p>}
      {msg && <p className={`text-sm font-semibold ${state === "done" ? "text-[#0A6E4F]" : "text-[#B42318]"}`} data-testid="claim-slot-result">{msg}</p>}
      {o && !state && <button type="button" onClick={take} disabled={busy} className="w-full min-h-[48px] rounded-xl bg-[#1F5FD1] text-white font-semibold" data-testid="claim-slot-take">
        {busy ? <Loader2 className="w-4 h-4 animate-spin mx-auto" /> : "Prendre ce créneau"}</button>}
      <Link to="/patient?tab=appointments" className="inline-flex min-h-[44px] items-center text-sm font-semibold text-[#1F5FD1]" data-testid="claim-slot-appts">Voir mes rendez-vous</Link>
    </div>
  );
}
