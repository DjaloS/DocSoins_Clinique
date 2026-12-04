import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { subscribe } from "@/lib/syncManager";

const useOnline = () => {
  const [on, setOn] = useState(navigator.onLine);
  useEffect(() => {
    const a = () => setOn(true), b = () => setOn(false);
    window.addEventListener("online", a); window.addEventListener("offline", b);
    return () => { window.removeEventListener("online", a); window.removeEventListener("offline", b); };
  }, []);
  return on;
};

const saisies = (n) => `${n} saisie${n > 1 ? "s" : ""}`;

// Pastille « En ligne » (bleue) ou « Hors ligne » (jaune). Sur téléphone : le point seul.
export const NetPill = () => {
  const on = useOnline();
  return (
    <button type="button" onClick={() => window.dispatchEvent(new Event("docsoins:open-sync"))} title={on ? "En ligne" : "Hors ligne"} aria-label={on ? "En ligne" : "Hors ligne"}
      className={`inline-flex items-center justify-center gap-1.5 min-h-[34px] min-w-[34px] px-2 md:px-3 rounded-full text-[12.5px] font-semibold transition-colors ${on ? "bg-[#E8EEF9] text-[#1A52B8]" : "bg-[#FFF4DC] text-[#6E5110]"}`} data-testid="net-pill">
      <span className={`w-2 h-2 rounded-full ${on ? "bg-[#1F5FD1]" : "bg-[#F2A516]"}`} /><span className="hidden md:inline" data-testid="net-pill-label">{on ? "En ligne" : "Hors ligne"}</span>
    </button>
  );
};

// Bandeau hors ligne avec le nombre de saisies en attente, puis message au retour du réseau.
export const OfflineBanner = () => {
  const on = useOnline();
  const [pending, setPending] = useState(0);
  const back = useRef(null);
  useEffect(() => subscribe((st, ev) => {
    setPending(st.pending || 0);
    if (ev?.type === "synced" && back.current) { clearTimeout(back.current); back.current = null; toast.success(`Connexion revenue, ${saisies(ev.items.length)} envoyée${ev.items.length > 1 ? "s" : ""}`); }
  }), []);
  useEffect(() => {
    const up = () => { back.current = setTimeout(() => { back.current = null; toast.success("Connexion revenue, 0 saisie envoyée"); }, 4000); };
    window.addEventListener("online", up);
    return () => window.removeEventListener("online", up);
  }, []);
  if (on) return null;
  return (
    <div className="mt-3 flex flex-wrap items-center gap-3 rounded-2xl border border-[#F3DDA8] bg-[#FFFAEF] px-[18px] py-3" role="status" data-testid="offline-banner">
      <b className="flex-[1_1_300px] text-sm font-semibold text-[#0B3A5C]">Pas de connexion internet. Continuez à travailler : vos saisies sont gardées sur cet appareil et partiront dès le retour du réseau.</b>
      <span className="rounded-full bg-[#FFF4DC] text-[#6E5110] text-[12.5px] font-semibold px-2.5 py-1 whitespace-nowrap" data-testid="offline-pending">{saisies(pending)} en attente</span>
    </div>
  );
};
