import { useRef, useState } from "react";
import { Mic, Sparkles, Loader2, Square } from "lucide-react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import { useAiStatus, refreshAiStatus, AI_TERMS } from "@/lib/aiStatus";
import { MicDenied } from "@/components/rx/DictationPanel";

const SR = typeof window !== "undefined" ? window.SpeechRecognition || window.webkitSpeechRecognition : null;
const btn = "inline-flex items-center gap-1.5 px-3 min-h-[44px] rounded-xl border text-sm";

const AiTerms = ({ onAccept, onCancel }) => (
  <div className="w-full rounded-xl border border-[#CFE3D8] bg-[#F6FAF7] p-3 text-xs text-[#1A2E26] space-y-2" data-testid="ai-terms">
    <p>{AI_TERMS}</p>
    <div className="flex gap-2">
      <button type="button" onClick={onAccept} className="min-h-[44px] px-3 rounded-xl bg-[#0A6E4F] text-white text-sm" data-testid="ai-terms-accept">J&apos;accepte</button>
      <button type="button" onClick={onCancel} className="min-h-[44px] px-3 rounded-xl border border-[#E2E8F0] text-sm">Annuler</button>
    </div>
  </div>
);

// Dictée de la posologie : téléphone (gratuit, toujours disponible) ou dictée automatique (interrupteurs + quota).
export const VoiceDictation = ({ onText, idx }) => {
  const [busy, setBusy] = useState("");
  const [terms, setTerms] = useState(false);
  const [last, setLast] = useState("");
  const [denied, setDenied] = useState(false);
  const rec = useRef(null);
  const ai = useAiStatus();
  const emit = (t) => { setLast(t); setDenied(false); onText(t); };

  const phone = () => {
    if (!SR) { toast.error("La dictée du téléphone n'est pas disponible sur ce navigateur"); return; }
    const r = new SR();
    r.lang = "fr-FR"; r.interimResults = false;
    r.onresult = (e) => emit(e.results[0][0].transcript);
    r.onerror = (e) => { if (e.error === "not-allowed") setDenied(true); else toast.error("Dictée interrompue, réessayez"); };
    r.onend = () => setBusy("");
    setBusy("phone"); r.start();
  };

  const record = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mr = new MediaRecorder(stream);
      const chunks = [];
      mr.ondataavailable = (e) => chunks.push(e.data);
      mr.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        setBusy("sending");
        const type = mr.mimeType || "audio/webm";
        const fd = new FormData();
        fd.append("file", new Blob(chunks, { type }), type.includes("mp4") ? "dictee.mp4" : "dictee.webm");
        try { const { data } = await api.post("/drugs/transcribe", fd); emit(data.text); }
        catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
        finally { setBusy(""); refreshAiStatus(); }
      };
      rec.current = mr; mr.start(); setBusy("ai");
      setTimeout(() => { if (mr.state === "recording") mr.stop(); }, 20000);
    } catch { setDenied(true); }
  };

  const aiClick = () => {
    if (busy === "ai") { rec.current?.stop(); return; }
    if (!navigator.onLine) { toast.error("La dictée automatique nécessite du réseau : utilisez la dictée du téléphone"); return; }
    if (!ai.terms_accepted) { setTerms(true); return; }
    record();
  };

  const accept = async () => {
    await api.post("/ai/accept-terms"); await refreshAiStatus(); setTerms(false); record();
  };

  return (
    <div className="flex flex-wrap items-center gap-2">
      <button type="button" onClick={phone} disabled={!!busy} className={`${btn} border-[#E2E8F0] text-[#1A2E26]`} data-testid={`rx-dictate-phone-${idx}`}>
        {busy === "phone" ? <Loader2 className="w-4 h-4 animate-spin" /> : <Mic className="w-4 h-4" />}Dicter
      </button>
      {ai?.available && !ai.paused && (
        <button type="button" onClick={aiClick} disabled={busy === "phone" || busy === "sending"} className={`${btn} ${busy === "ai" ? "border-[#C92A2A] text-[#C92A2A]" : "border-[#E2E8F0] text-[#1A2E26]"}`} data-testid={`rx-dictate-ai-${idx}`}>
          {busy === "sending" ? <Loader2 className="w-4 h-4 animate-spin" /> : busy === "ai" ? <Square className="w-4 h-4" /> : <Sparkles className="w-4 h-4" />}
          {busy === "ai" ? "Arrêter" : "Dictée automatique"}
        </button>
      )}
      {ai?.available && (
        <span className={`text-xs ${ai.warning ? "text-[#8A5A00]" : "text-[#5A6E65]"}`} data-testid={`ai-counter-${idx}`}>
          {ai.paused ? "Quota mensuel atteint. Contactez l'administrateur pour l'augmenter." : `${ai.used} / ${ai.quota} brouillons automatiques ce mois-ci${ai.warning ? ". Bientôt atteint" : ""}`}
        </span>
      )}
      {terms && <AiTerms onAccept={accept} onCancel={() => setTerms(false)} />}
      {denied && <div className="w-full"><MicDenied /></div>}
      {last && <p className="w-full text-xs text-[#5B6B7A]" data-testid={`dictation-last-${idx}`}><mark className="bg-[#E8EEF9] text-[#0B3A5C] rounded px-1">{last}</mark>. Le texte dicté s&apos;ajoute à la fin, sans effacer l&apos;existant.</p>}
    </div>
  );
};
