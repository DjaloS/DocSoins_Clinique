import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { CloudOff, RefreshCw, AlertTriangle, X, WifiOff } from "lucide-react";
import { startSync, subscribe, retry, retryAll, discard, KIND_LABELS } from "@/lib/syncManager";
import { primeOfflineKey } from "@/lib/offlineQueue";
import { formatDateFr, hFmt } from "@/lib/format";
import { AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle } from "@/components/ui/alert-dialog";

const time = (t) => new Date(t).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
const small = "min-h-[36px] px-3 rounded-lg text-xs font-semibold whitespace-nowrap";

// Où corriger selon la cause du refus.
const fixTarget = (it) => (/ordre|signature|validation|abonnement|forfait/i.test(it.error || "") ? ["Mon cabinet", "/medecin?v=cabinet"] : ["Ouvrir le patient", "/medecin?v=patients"]);

const ActionRow = ({ it, onPick, onAskDiscard, onFix }) => {
  const [fixLabel, fixUrl] = fixTarget(it);
  return (
    <li className="py-2.5" data-testid={`pending-action-${it.ref}`}>
      <div className="flex items-center gap-2 text-sm flex-wrap">
        <span className="font-semibold text-[#0B3A5C]">{KIND_LABELS[it.kind]}</span>
        <span className="text-[#5F7085]">{time(it.createdAt || it.at)}</span>
        {it.sent ? <span className="ml-auto text-[#1F5FD1] font-medium" data-testid="action-status-sent">Envoyé</span>
          : it.failed ? <span className="ml-auto text-[#B42318] font-medium" data-testid="action-status-refused">Refusé{it.status ? ` (${it.status})` : ""}</span>
            : <span className="ml-auto whitespace-nowrap text-[#8A5A00]" data-testid="action-status-pending">En attente d&apos;envoi</span>}
      </div>
      {it.failed && it.error && <p className="text-xs text-[#B42318] mt-1" data-testid={`action-error-${it.ref}`}>{it.error}</p>}
      {it.failed && (
        <div className="flex flex-wrap gap-1.5 mt-2">
          <button type="button" onClick={() => onFix(fixUrl)} className={`${small} bg-[#1F5FD1] text-white`} data-testid={`action-fix-${it.ref}`}>{fixLabel}</button>
          <button type="button" onClick={() => retry(it.ref)} className={`${small} border border-[#1F5FD1] text-[#1F5FD1]`} data-testid={`action-retry-${it.ref}`}>Réessayer</button>
          <button type="button" onClick={() => onAskDiscard(it)} className={`${small} text-[#5F7085] hover:text-[#B42318]`} data-testid={`action-discard-${it.ref}`}>Supprimer</button>
        </div>
      )}
      {it.suggestions?.length > 0 && (
        <div className="mt-1.5 flex flex-wrap gap-1.5" data-testid="slot-suggestions">
          <span className="text-xs text-[#5F7085] w-full">Créneaux libres les plus proches :</span>
          {it.suggestions.map((s) => (
            <button key={s.id} type="button" onClick={() => { discard(it.ref); onPick(s); }} className="text-xs rounded-full border border-[#1F5FD1] text-[#1F5FD1] px-2 py-0.5"
              data-testid={`suggested-slot-${s.id}`}>{formatDateFr(s.date)} · {hFmt(s.start_time)}</button>
          ))}
        </div>
      )}
    </li>
  );
};

const plural = (n, w) => `${n} ${w}${n > 1 ? "s" : ""}`;

// Message de l'indicateur : rien si en ligne et tout est envoyé (une connexion lente seule n'affiche rien).
export const syncMessage = (s, online) => {
  if (!online) return [WifiOff, "Hors ligne : vos saisies seront envoyées au retour du réseau", s?.pending > 0 ? `Hors ligne · ${s.pending}` : "Hors ligne", "text-[#F5B81C]"];
  if (s?.pending > 0) return [s.syncing ? RefreshCw : CloudOff, `${plural(s.pending, "élément")} en attente d'envoi`, String(s.pending), "text-[#F5B81C]"];
  if (s?.failed > 0) return [AlertTriangle, `${plural(s.failed, "élément")} refusé${s.failed > 1 ? "s" : ""} : à corriger`, String(s.failed), "text-[#FF8A7A]"];
  return null;
};

const useSyncState = () => {
  const [s, setS] = useState(null);
  const [online, setOnline] = useState(navigator.onLine);
  useEffect(() => {
    const unsub = subscribe((st) => setS(st));
    const on = () => setOnline(true);
    const off = () => setOnline(false);
    window.addEventListener("online", on);
    window.addEventListener("offline", off);
    return () => { unsub(); window.removeEventListener("online", on); window.removeEventListener("offline", off); };
  }, []);
  return [s, online];
};

// Petit indicateur à côté de la cloche : hors ligne ou éléments en attente d'envoi.
export const SyncChip = () => {
  const [s, online] = useSyncState();
  const msg = syncMessage(s, online);
  if (!msg) return null;
  const [Icon, long, short, tone] = msg;
  return (
    <button type="button" onClick={() => window.dispatchEvent(new Event("docsoins:open-sync"))} title={long} aria-label={long}
      className="no-print inline-flex items-center justify-center gap-1.5 h-11 min-w-[44px] px-2 sm:h-9 sm:px-2.5 rounded-full bg-white/10 hover:bg-white/20 text-white text-xs font-medium max-w-[13rem] transition-colors" role="status" data-testid="sync-indicator">
      <Icon className={`w-4 h-4 shrink-0 ${tone} ${s?.syncing ? "animate-spin" : ""}`} />
      <span className="hidden sm:inline truncate" data-testid="sync-indicator-text">{short}</span>
    </button>
  );
};

// Actions faites hors ligne : envoi automatique au retour du réseau, statut et correction pour chacune.
export const OfflineSync = ({ userId, side }) => {
  const navigate = useNavigate();
  const [s, online] = useSyncState();
  const [open, setOpen] = useState(false);
  const [toDiscard, setToDiscard] = useState(null);

  useEffect(() => {
    primeOfflineKey();
    const stop = startSync(userId);
    const show = () => setOpen((o) => !o);
    window.addEventListener("docsoins:open-sync", show);
    return () => { stop(); window.removeEventListener("docsoins:open-sync", show); };
  }, [userId]);

  // Tout est envoyé : le panneau se ferme tout seul.
  useEffect(() => {
    if (s && !s.items.length && online) setOpen(false);
  }, [s, online]);

  const box = useRef(null);
  const [hold, setHold] = useState(false);
  // Bulle : fermeture après 5 s (sauf pointeur dessus) ou au toucher ailleurs.
  useEffect(() => {
    if (!open || hold || toDiscard) return undefined;
    const t = setTimeout(() => setOpen(false), 5000);
    const away = (e) => { if (!box.current?.contains(e.target) && !e.target.closest?.("[data-testid='sync-indicator']")) setOpen(false); };
    document.addEventListener("pointerdown", away);
    return () => { clearTimeout(t); document.removeEventListener("pointerdown", away); };
  }, [open, hold, toDiscard]);

  if (!s || !open) return null;
  const list = [...s.items, ...s.sent.map((x) => ({ ...x, sent: true }))];
  const msg = syncMessage(s, online);

  return (
    <div ref={box} onPointerEnter={(e) => e.pointerType === "mouse" && setHold(true)} onPointerLeave={() => setHold(false)}
      className={`no-print relative mx-3 mt-2 md:mx-0 md:mt-0 md:fixed md:z-50 ${side ? "md:left-[248px] md:bottom-6" : "md:right-4 md:top-[72px]"}`} data-testid="sync-dock">
      {open && (
        <div className="md:w-[22rem] max-h-[45vh] flex flex-col bg-white rounded-xl border border-[#E2E8F0] shadow-lg md:shadow-xl px-3 py-2 md:p-4" data-testid="pending-actions-panel">
          <div className="flex items-center justify-between gap-2">
            <p className="text-xs md:text-sm font-semibold text-[#0B3A5C]" data-testid="pending-actions-title">{msg ? msg[1] : "Tout est envoyé"}</p>
            <button type="button" onClick={() => setOpen(false)} aria-label="Fermer" className="w-9 h-9 flex items-center justify-center rounded-lg hover:bg-[#F4F6F8]" data-testid="pending-actions-close"><X className="w-4 h-4 text-[#5F7085]" /></button>
          </div>
          <ul className="divide-y divide-[#EEF1F5] overflow-y-auto">
            {list.map((it) => <ActionRow key={it.ref + (it.sent ? "-s" : "")} it={it} onAskDiscard={setToDiscard} onFix={(u) => { setOpen(false); navigate(u); }}
              onPick={(sl) => { setOpen(false); navigate(`/medecin/${sl.doctor_id}?slot=${sl.id}`); }} />)}
          </ul>
          {s.failed > 0 && <button type="button" onClick={() => retryAll()} className="mt-2 min-h-[44px] rounded-xl border border-[#1F5FD1] text-[#1F5FD1] text-sm font-semibold" data-testid="action-retry-all">Tout réessayer</button>}
        </div>
      )}
      <AlertDialog open={!!toDiscard} onOpenChange={(o) => !o && setToDiscard(null)}>
        <AlertDialogContent data-testid="discard-confirm">
          <AlertDialogHeader>
            <AlertDialogTitle>Supprimer cette action ?</AlertDialogTitle>
            <AlertDialogDescription>{toDiscard && `${KIND_LABELS[toDiscard.kind]} de ${time(toDiscard.createdAt)}`} ne sera jamais envoyée. Les informations saisies seront perdues.</AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel data-testid="discard-cancel">Garder</AlertDialogCancel>
            <AlertDialogAction className="bg-[#B42318] hover:bg-[#912018]" onClick={() => { discard(toDiscard.ref); setToDiscard(null); }} data-testid="discard-confirm-btn">Supprimer</AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
};
