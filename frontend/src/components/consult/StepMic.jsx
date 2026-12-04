import { useEffect, useRef, useState } from "react";
import { useListen, MicDenied, PendingNetwork } from "@/components/rx/DictationPanel";

// Micro en haut d'une étape : un toucher pour écouter, un second pour valider.
export const StepMic = ({ example, onText, step, compact = false, label = "Dicter" }) => {
  const { state, text, start, stop } = useListen(false);
  const want = useRef(false);
  const last = useRef("");
  const [added, setAdded] = useState(false);
  last.current = text;
  useEffect(() => {
    if (!want.current || state !== "done") return undefined;
    const t = setTimeout(() => {
      want.current = false;
      const v = last.current.trim();
      if (v) { onText(v); setAdded(true); }
    }, 450);
    return () => clearTimeout(t);
  }, [state]); // eslint-disable-line react-hooks/exhaustive-deps
  const listening = state === "listening";
  const toggle = () => {
    if (listening) { want.current = true; stop(); return; }
    setAdded(false); start();
  };
  if (compact) return (
    <div className="flex flex-col items-start md:items-end gap-1.5 basis-full md:basis-auto" data-testid={`step-mic-${step}`}>
      <button type="button" onClick={toggle} className={`inline-flex items-center gap-2 min-h-[40px] px-3.5 rounded-xl border-[1.5px] text-[13.5px] font-semibold transition-colors ${listening ? "bg-[#0B3A5C] border-[#0B3A5C] text-white" : "bg-white border-[#1F5FD1] text-[#1F5FD1] hover:bg-[#E8EEF9]"}`} data-testid={`step-mic-btn-${step}`}>
        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5 11a7 7 0 0 0 14 0M12 18v3" /></svg>
        {listening ? "Valider la dictée" : state === "sending" ? "Transcription…" : label}</button>
      {listening && <p className="text-[12.5px] text-[#34506B] max-w-[320px] md:text-right" data-testid={`step-mic-status-${step}`}>{text ? `« ${text} »` : `Exemple : « ${example} »`}</p>}
      {state === "denied" && <MicDenied />}
      {state === "pending" && <PendingNetwork />}
      {added && <p className="rounded-full bg-[#E8EEF9] text-[#1A52B8] text-[12px] font-semibold px-3 py-1" data-testid={`step-mic-added-${step}`}>Texte ajouté, vérifiez-le</p>}
    </div>
  );
  return (
    <div className="flex flex-col gap-2" data-testid={`step-mic-${step}`}>
      <div className="flex flex-wrap items-center gap-x-[30px] gap-y-3 bg-[#F4F8FF] rounded-[14px] px-6 py-[18px]">
        <button type="button" onClick={toggle} aria-label={listening ? "Valider la dictée" : "Dicter"} className={`w-16 h-16 rounded-full flex items-center justify-center shrink-0 transition-shadow ${listening ? "bg-[#0B3A5C] ring-8 ring-[#C9D9F5]" : "bg-[#1F5FD1]"}`} data-testid={`step-mic-btn-${step}`}>
          <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#fff" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5 11a7 7 0 0 0 14 0M12 18v3" /></svg></button>
        <div className="flex-[1_1_240px]">
          <p className="font-semibold" data-testid={`step-mic-status-${step}`}>{listening ? "Je vous écoute… touchez encore le micro pour valider" : state === "sending" ? "Transcription…" : "Touchez le micro et dictez"}</p>
          <p className="text-sm text-[#34506B] mt-0.5">{listening && text ? `« ${text} »` : `Exemple : « ${example} »`}</p>
        </div>
      </div>
      {state === "denied" && <MicDenied />}
      {state === "pending" && <PendingNetwork />}
      {added && <p className="self-start rounded-full bg-[#E8EEF9] text-[#1A52B8] text-[12.5px] font-semibold px-3 py-1" data-testid={`step-mic-added-${step}`}>Texte ajouté par la dictée, vérifiez-le</p>}
    </div>
  );
};

// Petite icône micro dans un champ : un toucher pour écouter, un second pour ajouter le texte.
export const FieldMic = ({ onText, testId, pos }) => {
  const { state, text, start, stop } = useListen(false);
  const want = useRef(false);
  const last = useRef("");
  last.current = text;
  useEffect(() => {
    if (!want.current || state !== "done") return undefined;
    const t = setTimeout(() => { want.current = false; const v = last.current.trim(); if (v) onText(v); }, 450);
    return () => clearTimeout(t);
  }, [state]); // eslint-disable-line react-hooks/exhaustive-deps
  const listening = state === "listening";
  return (
    <button type="button" onClick={() => { if (listening) { want.current = true; stop(); } else start(); }} aria-label={listening ? "Valider la dictée" : "Dicter"} title={state === "denied" ? "Micro refusé" : "Dicter"}
      className={`absolute right-1.5 ${pos === "top" ? "top-2" : "top-1/2 -translate-y-1/2"} w-8 h-8 rounded-full flex items-center justify-center transition-colors ${listening ? "bg-[#0B3A5C] text-white ring-4 ring-[#C9D9F5]" : "text-[#1F5FD1] hover:bg-[#E8EEF9]"}`} data-testid={testId}>
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5 11a7 7 0 0 0 14 0M12 18v3" /></svg></button>
  );
};
