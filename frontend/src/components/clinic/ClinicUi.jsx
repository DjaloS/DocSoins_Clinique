import { useCallback, useEffect, useRef, useState } from "react";
import { errText } from "@/lib/clinic";
import { AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle } from "@/components/ui/alert-dialog";

export const Card = ({ children, className = "", testId }) => (
  <div className={`bg-white rounded-2xl border border-[#E3E9F0] p-4 sm:p-5 ${className}`} data-testid={testId}>{children}</div>
);

export const ErrorText = ({ children, testId }) => children
  ? <p role="alert" className="text-sm text-[#0B3A5C] border border-[#7FA6F0] bg-[#EEF3FC] rounded-xl px-3 py-2" data-testid={testId}><b className="text-[#1F5FD1]">Attention : </b>{children}</p> : null;

export const Btn = ({ children, kind = "primary", className = "", ...p }) => (
  <button type="button" {...p}
    className={`min-h-[44px] px-4 rounded-xl text-sm font-semibold transition-colors disabled:opacity-50 disabled:cursor-not-allowed ${kind === "primary" ? "bg-[#1F5FD1] text-white hover:bg-[#1A52B8]" : "border-[1.5px] border-[#C4D2E4] bg-white text-[#0B3A5C] hover:border-[#1F5FD1]"} ${className}`}>{children}</button>
);

export const Field = ({ label, children }) => (
  <label className="block"><span className="block text-[13px] font-semibold text-[#34506B] mb-1">{label}</span>{children}</label>
);

export const INPUT = "w-full min-h-[44px] rounded-xl border border-[#C4D2E4] px-3 text-sm bg-white text-[#0B3A5C] placeholder:text-[#5F7085] focus:outline-none focus:border-[#1F5FD1]";
export const CHIP = "min-h-[44px] px-3.5 rounded-full border-[1.5px] border-[#C4D2E4] bg-white text-[13px] font-semibold text-[#0B3A5C] hover:border-[#1F5FD1] disabled:opacity-50";

export const RoleChip = ({ children }) => (
  <span className="inline-flex rounded-full px-2.5 py-0.5 text-[12px] font-semibold bg-[#E8EEF9] text-[#1A52B8]">{children}</span>
);

export const Skeleton = ({ rows = 3, testId = "clinic-skeleton" }) => (
  <div className="space-y-3" aria-busy="true" aria-label="Chargement en cours" data-testid={testId}>
    {Array.from({ length: rows }, (_, i) => <div key={i} className="h-20 rounded-2xl bg-[#E8EEF9] animate-pulse" />)}
  </div>
);

export const Empty = ({ title, hint, testId = "clinic-empty" }) => (
  <Card testId={testId}><p className="font-semibold text-[#0B3A5C]">{title}</p>{hint && <p className="text-sm text-[#34506B] mt-1">{hint}</p>}</Card>
);

export const NetError = ({ text, onRetry, testId = "clinic-net-error" }) => (
  <div role="alert" className="flex flex-wrap items-center gap-3 rounded-2xl border-2 border-[#1F5FD1] bg-[#EEF3FC] px-4 py-3" data-testid={testId}>
    <p className="flex-1 min-w-[200px] text-sm text-[#0B3A5C]"><b>Chargement impossible.</b> {text}</p>
    <Btn kind="ghost" onClick={onRetry} data-testid={`${testId}-retry`}>Réessayer</Btn>
  </div>
);

// Chargement d'une liste : données, erreur, rechargement (et rafraîchissement régulier si demandé).
export const useLoad = (fn, deps = [], every = 0) => {
  const [data, setData] = useState(null);
  const [err, setErr] = useState("");
  const load = useCallback(() => fn().then((d) => { setData(d); setErr(""); }).catch((e) => setErr(errText(e))), deps); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { load(); if (!every) return undefined; const t = setInterval(load, every); return () => clearInterval(t); }, [load, every]);
  return { data, err, load };
};

// Écran en attente : squelette au premier chargement, erreur réseau avec « Réessayer ».
export const Waiting = ({ data, err, load, rows }) => (data ? null : err ? <NetError text={err} onRetry={load} /> : <Skeleton rows={rows} />);

// Envoi protégé : un seul envoi à la fois, bouton désactivé pendant l'envoi.
export const useBusy = () => {
  const lock = useRef(false);
  const [busy, setBusy] = useState(false);
  const run = useCallback(async (fn) => {
    if (lock.current) return undefined;
    lock.current = true; setBusy(true);
    try { return await fn(); } finally { lock.current = false; setBusy(false); }
  }, []);
  return [busy, run];
};

export const Confirm = ({ open, title, text, ok = "Confirmer", onOk, onClose, testId }) => (
  <AlertDialog open={open} onOpenChange={(o) => !o && onClose()}>
    <AlertDialogContent data-testid={testId}>
      <AlertDialogHeader><AlertDialogTitle className="text-[#0B3A5C]">{title}</AlertDialogTitle>
        <AlertDialogDescription className="text-[#34506B]">{text}</AlertDialogDescription></AlertDialogHeader>
      <AlertDialogFooter>
        <AlertDialogCancel className="min-h-[44px]" data-testid={`${testId}-cancel`}>Annuler</AlertDialogCancel>
        <AlertDialogAction className="min-h-[44px] bg-[#1F5FD1] hover:bg-[#1A52B8]" onClick={onOk} data-testid={`${testId}-ok`}>{ok}</AlertDialogAction>
      </AlertDialogFooter>
    </AlertDialogContent>
  </AlertDialog>
);

// Bouton avec confirmation avant une action difficile à annuler.
export const ConfirmBtn = ({ title, text, ok, onConfirm, children, ...b }) => {
  const [open, setOpen] = useState(false);
  return <>
    <Btn {...b} onClick={() => setOpen(true)}>{children}</Btn>
    <Confirm open={open} title={title} text={text} ok={ok} onOk={() => { setOpen(false); onConfirm(); }} onClose={() => setOpen(false)} testId={`${b["data-testid"]}-confirm`} />
  </>;
};
