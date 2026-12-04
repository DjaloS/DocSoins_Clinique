import { useEffect, useRef, useState } from "react";
import { Mic, Square, Check, AlertTriangle, Hourglass } from "lucide-react";
import api from "@/lib/api";
import { toast } from "sonner";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { understand } from "@/lib/dictation";
import { MEALS } from "@/lib/posology";

const SR = typeof window !== "undefined" ? window.SpeechRecognition || window.webkitSpeechRecognition : null;
const PRISES = { "1 fois : matin": [1, 0, 0, 0], "2 fois : matin, soir": [1, 0, 1, 0], "3 fois : matin, midi, soir": [1, 1, 1, 0], "1 fois : soir": [0, 0, 1, 0] };
const toIntakes = (v) => ({ morning: v[0], noon: v[1], evening: v[2], bedtime: v[3] });
const head = "text-xs font-bold uppercase tracking-wide text-[#5B6B7A] mb-2";

export const MicDenied = () => (
  <div className="rounded-[14px] border border-[#E2E8F0] bg-white p-4 text-sm" data-testid="dictation-mic-denied">
    <p className="font-semibold text-[#0B3A5C] flex items-center gap-2"><AlertTriangle className="w-4 h-4 text-[#B42318]" />Micro non autorisé</p>
    <p className="text-[#5B6B7A] mt-1">Autorisez le micro dans votre navigateur pour dicter. Vous pouvez aussi écrire au clavier.</p>
    <details className="mt-1"><summary className="text-[#1F5FD1] font-medium cursor-pointer min-h-[44px] flex items-center">Comment autoriser le micro ?</summary>
      <p className="text-[#5B6B7A]">Touchez le cadenas à gauche de l&apos;adresse du site, puis « Micro » → « Autoriser ». Rechargez ensuite la page.</p></details>
  </div>
);

export const PendingNetwork = () => (
  <div className="rounded-[14px] border border-[#E2E8F0] bg-white p-4 text-sm" data-testid="dictation-pending">
    <p className="font-semibold text-[#0B3A5C] flex items-center gap-2"><Hourglass className="w-4 h-4 text-[#F2A516]" />Dictée en attente de connexion</p>
    <p className="text-[#5B6B7A] mt-1">Votre enregistrement est gardé. Il sera transcrit dès le retour du réseau.</p>
  </div>
);

// Écoute : reconnaissance du navigateur (texte en direct) ; hors réseau, enregistrement gardé puis transcrit.
export const useListen = (open) => {
  const [state, setState] = useState("idle");
  const [text, setText] = useState("");
  const [secs, setSecs] = useState(0);
  const ref = useRef(null), pending = useRef(null);
  useEffect(() => { if (state !== "listening") return undefined; const t = setInterval(() => setSecs((s) => s + 1), 1000); return () => clearInterval(t); }, [state]);
  const transcribe = async (blob) => {
    setState("sending");
    try { const fd = new FormData(); fd.append("file", blob, "dictee.webm"); const { data } = await api.post("/drugs/transcribe", fd); setText(data.text); setState("done"); }
    catch { pending.current = blob; setState("pending"); }
  };
  useEffect(() => {
    const on = () => { if (pending.current) { const b = pending.current; pending.current = null; transcribe(b); } };
    window.addEventListener("online", on); return () => window.removeEventListener("online", on);
  }, []);
  const record = async () => {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const mr = new MediaRecorder(stream); const chunks = [];
    mr.ondataavailable = (e) => chunks.push(e.data);
    mr.onstop = () => { stream.getTracks().forEach((t) => t.stop()); const b = new Blob(chunks, { type: mr.mimeType || "audio/webm" });
      if (navigator.onLine) transcribe(b); else { pending.current = b; setState("pending"); } };
    ref.current = { stop: () => mr.stop() }; mr.start(); setState("listening");
  };
  const start = async () => {
    setText(""); setSecs(0);
    try {
      if (!SR || !navigator.onLine) { await record(); return; }
      const r = new SR(); r.lang = "fr-FR"; r.interimResults = true; r.continuous = true;
      r.onresult = (e) => setText(Array.from(e.results).map((x) => x[0].transcript).join(" "));
      r.onerror = (e) => setState(e.error === "not-allowed" ? "denied" : "done");
      r.onend = () => setState((s) => (s === "listening" ? "done" : s));
      ref.current = r; r.start(); setState("listening");
    } catch { setState("denied"); }
  };
  const stop = () => { ref.current?.stop(); if (SR && navigator.onLine) setState("done"); };
  useEffect(() => { if (open) start(); else ref.current?.stop?.(); }, [open]); // eslint-disable-line react-hooks/exhaustive-deps
  return { state, text, setText, secs, start, stop };
};

const Wave = () => <div className="flex items-end justify-center gap-1 h-8" aria-hidden>{Array.from({ length: 16 }).map((_, i) => (
  <span key={i} className="w-1 rounded-full bg-[#1F5FD1] animate-pulse" style={{ height: `${30 + ((i * 37) % 70)}%`, animationDelay: `${(i % 5) * 120}ms` }} />))}</div>;

const FieldRow = ({ f, onEdit }) => {
  const [edit, setEdit] = useState(false);
  const [v, setV] = useState("");
  const commit = (val) => { onEdit(f.key, val); setEdit(false); };
  return (
    <div className="rounded-xl bg-[#F4F6F8] border border-[#E2E8F0] px-3 py-2 flex items-center gap-3 min-h-[56px]" data-testid={`dictation-field-${f.key}`}>
      <span className="w-28 shrink-0 text-sm text-[#5B6B7A]">{f.label}</span>
      {edit ? (f.key === "intakes" || f.key === "meal"
        ? <select autoFocus className="flex-1 min-h-[44px] rounded-xl border border-[#E2E8F0] px-2 text-sm" defaultValue="" onChange={(e) => commit(e.target.value)} data-testid={`dictation-edit-${f.key}`}>
            <option value="" disabled>Choisir…</option>{Object.keys(f.key === "meal" ? MEALS : PRISES).map((k) => <option key={k} value={k}>{f.key === "meal" ? MEALS[k] : k}</option>)}</select>
        : <form className="flex-1 flex gap-2" onSubmit={(e) => { e.preventDefault(); commit(v); }}><input autoFocus className="flex-1 min-h-[44px] rounded-xl border border-[#E2E8F0] px-2 text-sm" value={v} onChange={(e) => setV(e.target.value)} data-testid={`dictation-edit-${f.key}`} /><button type="submit" className="px-3 rounded-xl bg-[#1F5FD1] text-white text-sm">OK</button></form>)
        : <span className="flex-1 font-semibold text-[#0B3A5C] text-sm">{f.value}</span>}
      {!edit && <button type="button" onClick={() => { setV(""); setEdit(true); }} className="text-sm font-semibold text-[#1F5FD1] min-h-[44px]" data-testid={`dictation-modify-${f.key}`}>Modifier</button>}
    </div>
  );
};

// Panneau « Le médecin parle → DocSoins remplit, le médecin vérifie ».
export const DictationPanel = ({ open, onClose, line, catalog, onApply, title }) => {
  const { state, text, setText, secs, start, stop } = useListen(open);
  const [over, setOver] = useState({});
  useEffect(() => { setOver({}); }, [text]);
  const res = text ? understand(text, catalog, line) : { patch: {}, fields: [], unknown: [] };
  const editPatch = (key, val) => {
    if (key === "intakes") return { intakes: toIntakes(PRISES[val]) };
    if (key === "meal") return { meal: val };
    if (key === "name") return { name: val, off_catalog: true };
    return { [key]: parseInt(val, 10) || null, ...(key === "boxes" ? { boxes_edited: true } : {}) };
  };
  const edit = (key, val) => setOver((o) => ({ ...o, [key]: editPatch(key, val) }));
  const patch = Object.values(over).reduce((p, o) => ({ ...p, ...o }), res.patch);
  const fields = res.fields.map((f) => (over[f.key] ? { ...f, value: f.key === "intakes" ? Object.keys(PRISES).find((k) => PRISES[k].join() === Object.values(over.intakes.intakes).join()) : String(Object.values(over[f.key])[0]) } : f));
  const mm = `${Math.floor(secs / 60)}:${String(secs % 60).padStart(2, "0")}`;
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-4xl sm:max-w-4xl max-h-[92vh] overflow-y-auto" data-testid="dictation-panel">
        <DialogHeader><DialogTitle className="font-heading text-[#0B3A5C]">Dictée vocale</DialogTitle><DialogDescription>Parlez naturellement : DocSoins remplit, vous vérifiez avant d&apos;appliquer.</DialogDescription></DialogHeader>
        <div className="grid md:grid-cols-2 gap-5">
          <div className="rounded-[14px] border-2 border-[#1F5FD1] p-4 flex flex-col gap-3">
            <p className={head}>1 · Le médecin parle</p>
            <p className="font-heading font-semibold text-[#0B3A5C]">{title}</p>
            {state === "denied" ? <MicDenied /> : state === "pending" ? <PendingNetwork /> : <>
              <div className={`mx-auto w-20 h-20 rounded-full flex items-center justify-center ${state === "listening" ? "bg-[#B42318] ring-8 ring-[#FDECEA]" : "bg-[#1F5FD1]"}`}><Mic className="w-8 h-8 text-white" /></div>
              <p className={`text-center text-sm font-semibold ${state === "listening" ? "text-[#B42318]" : "text-[#5B6B7A]"}`} data-testid="dictation-status">{state === "listening" ? `J'écoute… ${mm}` : state === "sending" ? "Transcription…" : "Dictée terminée"}</p>
              {state === "listening" && <Wave />}
            </>}
            <textarea value={text} onChange={(e) => setText(e.target.value)} rows={3} placeholder="Exemple : « Amoxicilline un gramme, un comprimé matin, midi et soir pendant trois semaines, pendant le repas »"
              className="w-full rounded-xl bg-[#F4F6F8] border border-[#E2E8F0] p-3 text-[15px] text-[#0B3A5C]" data-testid="dictation-transcript" />
            {state === "listening"
              ? <button type="button" onClick={stop} className="mt-auto inline-flex items-center justify-center gap-2 min-h-[48px] rounded-xl bg-[#B42318] text-white font-semibold" data-testid="dictation-stop"><Square className="w-4 h-4" />Arrêter</button>
              : <button type="button" onClick={start} className="mt-auto inline-flex items-center justify-center gap-2 min-h-[48px] rounded-xl border border-[#E2E8F0] text-[#0B3A5C] font-semibold" data-testid="dictation-restart-mic"><Mic className="w-4 h-4" />Dicter à nouveau</button>}
          </div>
          <div className="rounded-[14px] border border-[#E2E8F0] p-4 flex flex-col gap-2">
            <p className={head}>2 · DocSoins remplit, le médecin vérifie</p>
            <p className="font-heading font-semibold text-[#0B3A5C] flex items-center gap-2"><span className="w-6 h-6 rounded-full bg-[#1F5FD1] flex items-center justify-center"><Check className="w-4 h-4 text-white" /></span>Ce que j&apos;ai compris</p>
            {fields.length === 0 && <p className="text-sm text-[#5B6B7A]">Rien de reconnu pour l&apos;instant.</p>}
            {fields.map((f) => <FieldRow key={f.key} f={f} onEdit={edit} />)}
            {res.unknown.length > 0 && <p className="rounded-xl bg-[#FFF4DC] p-3 text-sm text-[#0B3A5C]" data-testid="dictation-unknown">« {res.unknown.join(" ; ")} » n&apos;a pas été reconnu : ajouté dans <strong>Consignes particulières</strong>. Vérifiez la posologie avant d&apos;ajouter.</p>}
            <div className="mt-auto grid grid-cols-2 gap-2 pt-2">
              <button type="button" onClick={start} className="min-h-[48px] rounded-xl border border-[#E2E8F0] text-[#0B3A5C] font-semibold" data-testid="dictation-restart">Recommencer</button>
              <button type="button" onClick={() => { if (!fields.length && !res.unknown.length) { toast.info("Dictez ou saisissez la posologie, puis appliquez."); return; } onApply(patch); onClose(); }} className="min-h-[48px] rounded-xl bg-[#1F5FD1] text-white font-semibold" data-testid="dictation-apply">Appliquer</button>
            </div>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
};
