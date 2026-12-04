import { useCallback, useEffect, useState } from "react";
import { Check, Loader2 } from "lucide-react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { VersionBadge, VersionHistoryLink, EditConsultButton } from "@/components/consult/ConsultVersions";

const CH = { portal: "dans l'espace patient", email: "par e-mail", whatsapp: "par WhatsApp", sms: "par SMS" };
const ST = { sent: "envoyé", delivered: "délivré", failed: "échec", skipped: "non envoyé" };
const pad = (n) => String(n).padStart(2, "0");
const at = (iso) => { const d = new Date(iso); return `${pad(d.getDate())}/${pad(d.getMonth() + 1)} à ${pad(d.getHours())}:${pad(d.getMinutes())}`; };
const hourH = (iso) => { const d = new Date(iso); return `${d.getHours()} h ${pad(d.getMinutes())}`; };
const dayFr = (ymd) => new Date(`${ymd}T12:00:00`).toLocaleDateString("fr-FR", { day: "numeric", month: "long" });

const useOptions = (appointmentId, onFail) => {
  const [opt, setOpt] = useState(null);
  const load = useCallback(() => api.get(`/deliveries/appointment/${appointmentId}`).then(({ data }) => { setOpt(data); return data; })
    .catch((e) => { onFail?.(e); return null; }), [appointmentId, onFail]);
  return [opt, load, setOpt];
};

// Suivi des envois : « Envoyé par e-mail le JJ/MM à HH:MM · délivré », Renvoyer.
const History = ({ items, onResend, busy }) => (
  <div className="space-y-1" data-testid="send-history">
    {items.map((h) => (
      <div key={h.id} className="text-sm text-[#5B6B7A]" data-testid={`send-history-${h.id}`}>
        {h.channels.map((c) => <p key={c.channel}>Envoyé {CH[c.channel]} le {at(c.at)} · <span className={c.status === "failed" ? "text-[#B42318]" : ""}>{ST[c.status] || c.status}</span> <span className="text-xs">({h.documents.map((d) => d.label).join(", ")})</span></p>)}
        {h.open_status === "opened" && <p className="text-[#1F5FD1]" data-testid={`send-opened-${h.id}`}>Ouvert par le patient le {at(h.opened_at)}</p>}
        {h.open_status === "not_opened" && <p data-testid={`send-not-opened-${h.id}`}>Pas encore ouvert</p>}
        {h.open_status === "expired" && items.some((x) => x.resent_of === h.id)
          ? <p data-testid={`send-resent-${h.id}`}>Lien expiré · renvoyé le {at(items.find((x) => x.resent_of === h.id).sent_at)}</p>
          : h.open_status === "expired"
          ? <button type="button" onClick={() => onResend(h.id)} disabled={busy} className="font-semibold text-[#B45309] min-h-[32px] underline" data-testid={`send-expired-${h.id}`}>Lien expiré, renvoyer</button>
          : <button type="button" onClick={() => onResend(h.id)} disabled={busy} className="text-xs font-semibold text-[#1F5FD1] min-h-[32px]" data-testid={`send-resend-${h.id}`}>Renvoyer</button>}
      </div>))}
  </div>
);

const Tick = ({ on }) => <span className={`w-5 h-5 rounded border flex items-center justify-center shrink-0 ${on ? "bg-[#1F5FD1] border-[#1F5FD1]" : "border-[#C9D3DD]"}`}>{on && <Check className="w-3.5 h-3.5 text-white" />}</span>;

export const SendToPatientDialog = ({ appointmentId, open, onOpenChange, onSent }) => {
  const fail = useCallback((e) => { toast.error(formatApiErrorDetail(e.response?.data?.detail)); onOpenChange(false); }, [onOpenChange]);
  const [opt, load, setOpt] = useOptions(appointmentId, fail);
  const [docs, setDocs] = useState([]);
  const [chans, setChans] = useState(["portal"]);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!open) return;
    setOpt(null);
    load().then((d) => { if (!d) return;
      setDocs(d.documents.filter((x) => x.type !== "receipt").map((x) => x.id).concat(d.documents.length === 1 ? [d.documents[0].id] : []));
      setChans(d.channels.filter((c) => c.available && ["portal", "email"].includes(c.id)).map((c) => c.id)); });
  }, [open, load, setOpt]);
  const toggle = (list, set, id) => set(list.includes(id) ? list.filter((x) => x !== id) : [...list, id]);
  const send = async () => {
    setBusy(true);
    try { await api.post(`/deliveries/appointment/${appointmentId}`, { documents: docs, channels: chans }); toast.success("Envoyé au patient"); onSent?.(); onOpenChange(false); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); } finally { setBusy(false); }
  };
  const box = (on, dis) => `w-full text-left rounded-xl border px-3 py-2.5 min-h-[48px] ${dis ? "border-[#EEF1F5] bg-[#F7F9FB] text-[#9AA8B5] cursor-not-allowed" : on ? "border-[#1F5FD1] bg-[#F5F8FE] text-[#0B3A5C]" : "border-[#E2E8F0] text-[#0B3A5C]"}`;
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-md max-h-[92vh] overflow-y-auto rounded-2xl" data-testid="send-dialog">
        <DialogHeader><DialogTitle className="font-heading text-xl text-[#0B3A5C] text-left">Envoyer au patient</DialogTitle><DialogDescription className="sr-only">Documents et canal</DialogDescription></DialogHeader>
        {!opt ? <Loader2 className="w-5 h-5 animate-spin text-[#1F5FD1]" /> : <>
          <p className="text-sm font-semibold text-[#0B3A5C]">Documents (dernière version signée)</p>
          {opt.documents.length === 0 && <p className="text-sm text-[#5B6B7A]" data-testid="send-no-docs">Aucun document signé pour cette consultation.</p>}
          <div className="space-y-2">{opt.documents.map((d) => (
            <button key={d.id} type="button" onClick={() => toggle(docs, setDocs, d.id)} className={`${box(docs.includes(d.id))} flex items-center gap-3`} data-testid={`send-doc-${d.type}`}>
              <Tick on={docs.includes(d.id)} /><span className="flex-1 font-semibold">{d.label}</span><span className="text-xs text-[#5B6B7A]">{d.detail}</span></button>))}</div>
          <p className="text-sm font-semibold text-[#0B3A5C]">Envoyer par</p>
          <div className="grid grid-cols-2 gap-2">{opt.channels.map((c) => (
            <button key={c.id} type="button" disabled={!c.available} onClick={() => toggle(chans, setChans, c.id)} className={box(chans.includes(c.id), !c.available)} data-testid={`send-channel-${c.id}`}>
              <span className="block text-sm font-semibold">{chans.includes(c.id) && "✓ "}{c.label}</span><span className="block text-xs truncate" data-testid={`send-channel-${c.id}-detail`}>{c.detail}</span></button>))}</div>
          <p className="text-sm text-[#5B6B7A]" data-testid="send-privacy">Le patient reçoit un lien sécurisé valable 7 jours. Aucune information médicale dans le message.</p>
          <button type="button" onClick={send} disabled={busy || !docs.length || !chans.length} className="min-h-[48px] rounded-xl bg-[#1F5FD1] text-white font-semibold inline-flex items-center justify-center gap-2 disabled:opacity-50" data-testid="send-submit">
            {busy && <Loader2 className="w-4 h-4 animate-spin" />}Envoyer {docs.length} document{docs.length > 1 ? "s" : ""}</button>
        </>}
      </DialogContent>
    </Dialog>
  );
};

export const SendToPatientButton = ({ appointmentId, label = "Envoyer au patient", className = "", onSent, primary = false, testId }) => {
  const [open, setOpen] = useState(false);
  return <>
    <button type="button" onClick={() => setOpen(true)} className={`min-h-[44px] px-4 rounded-xl border border-[#1F5FD1] ${primary ? "bg-[#1F5FD1] text-white" : "text-[#1F5FD1] bg-white"} text-sm font-semibold whitespace-nowrap ${className}`} data-testid={testId || `send-open-${appointmentId}`}>{label}</button>
    {open && <SendToPatientDialog appointmentId={appointmentId} open={open} onOpenChange={setOpen} onSent={onSent} />}
  </>;
};

// Carte « Consultation du 6 novembre · 10 h 30 » du dossier (maquette Medecin-Envoi) : badges, documents, actions, envois.
export const ConsultCard = ({ appointmentId, onEdit }) => {
  const [opt, load] = useOptions(appointmentId);
  const [busy, setBusy] = useState(false);
  useEffect(() => { load(); }, [load]);
  if (!opt) return null;
  const resend = async (id) => { setBusy(true); try { await api.post(`/deliveries/${id}/resend`); toast.success("Renvoyé au patient"); await load(); } catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); } finally { setBusy(false); } };
  const c = opt.consultation;
  return (
    <section className="bg-white rounded-[14px] border border-[#E2E8F0] p-4 sm:p-5 space-y-3" data-testid={`consult-card-${appointmentId}`}>
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="font-heading font-bold text-[#0B3A5C] text-base sm:text-lg mr-1" data-testid="consult-card-title">Consultation du {dayFr(opt.date)} · {opt.start_time?.replace(":", " h ")}</h3>
        {opt.completed_at && <span className="text-xs font-semibold rounded-full bg-[#E8EEF9] text-[#0B3A5C] px-2.5 py-1" data-testid="consult-card-done">✓ Terminé à {hourH(opt.completed_at)}</span>}
        {c && <VersionBadge version={c.version} modifiedAt={c.modified_at} testId="consult-card-version" />}
        {c?.version > 1 && <span className="sm:ml-auto"><VersionHistoryLink consultId={c.id} /></span>}
      </div>
      {opt.documents.length > 0 && <div className="grid sm:grid-cols-3 gap-2">{opt.documents.map((d) => (
        <div key={d.id} className="rounded-xl border border-[#E2E8F0] px-3 py-2.5 min-w-0" data-testid={`consult-card-doc-${d.type}`}>
          <p className="font-semibold text-sm text-[#0B3A5C] truncate">{d.label.replace(/\s*\((v\d+)\)/, " $1")}</p><p className="text-xs text-[#5B6B7A] truncate">{d.card || d.detail}</p></div>))}</div>}
      <div className="flex flex-wrap gap-2">
        {onEdit && <EditConsultButton appointmentId={appointmentId} onEdit={onEdit} className="border-[#0B3A5C] text-[#0B3A5C]" />}
        <SendToPatientButton appointmentId={appointmentId} onSent={load} primary />
      </div>
      {opt.history.length > 0 && <History items={opt.history} onResend={resend} busy={busy} />}
    </section>
  );
};
