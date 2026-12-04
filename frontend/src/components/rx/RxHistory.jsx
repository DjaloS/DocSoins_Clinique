import { useCallback, useEffect, useState } from "react";
import { FileDown, Repeat, PencilLine, Ban, MessageSquare, Send, Mail } from "lucide-react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import { formatDateFr, titleName } from "@/lib/format";
import { RX_STATUS } from "@/lib/posology";
import { downloadPrescriptionPDF } from "@/lib/prescriptionPdf";
import { useChannels } from "@/components/landing/Hero";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";

const act = "inline-flex items-center gap-1 px-2.5 min-h-[44px] rounded-xl border border-[#E2E8F0] text-xs text-[#0B3A5C] hover:border-[#1F5FD1]";

export const downloadRx = async (id, format) => {
  try { const { data } = await api.get(`/prescriptions/${id}/document`); await downloadPrescriptionPDF(data, format); }
  catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
};

export const shareRx = async (id, channel) => {
  const label = { EMAIL: "e-mail", SMS: "SMS", WHATSAPP: "WhatsApp" }[channel];
  try {
    const { data } = await api.post(`/prescriptions/${id}/share`, { channel });
    if (data.status === "sent" || data.status?.email) toast.success(`Lien sécurisé envoyé par ${label} (valable 72 h)`);
    else if (data.status === "simulated") toast.success(`Envoi par ${label} SIMULÉ`);
    else toast.error(`Échec de l'envoi par ${label}`);
  } catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
};

export const RxActions = ({ rx, onRenew, onRevise, onCancel }) => {
  const { labels } = useChannels();
  return (
  <div className="flex flex-wrap gap-1.5 mt-2">
    <button type="button" className={act} onClick={() => downloadRx(rx.id, "a4")} data-testid={`rx-pdf-a4-${rx.id}`}><FileDown className="w-3.5 h-3.5" />A4</button>
    <button type="button" className={act} onClick={() => downloadRx(rx.id, "a5")} data-testid={`rx-pdf-a5-${rx.id}`}><FileDown className="w-3.5 h-3.5" />A5</button>
    {onRenew && <button type="button" className={act} onClick={() => onRenew(rx)} data-testid={`rx-renew-${rx.id}`}><Repeat className="w-3.5 h-3.5" />Renouveler</button>}
    {rx.mine && rx.status === "ISSUED" && (
      <>
        {onRevise && <button type="button" className={act} onClick={() => onRevise(rx)} data-testid={`rx-revise-${rx.id}`}><PencilLine className="w-3.5 h-3.5" />Corriger</button>}
        {onCancel && <button type="button" className={`${act} text-[#C92A2A]`} onClick={() => onCancel(rx)} data-testid={`rx-cancel-${rx.id}`}><Ban className="w-3.5 h-3.5" />Annuler</button>}
      </>
    )}
    {rx.mine && rx.status !== "CANCELLED" && (
      <>
        <button type="button" className={act} onClick={() => shareRx(rx.id, "EMAIL")} data-testid={`rx-send-email-${rx.id}`}><Mail className="w-3.5 h-3.5" />Envoyer par e-mail</button>
        {labels.includes("SMS") && <button type="button" className={act} onClick={() => shareRx(rx.id, "SMS")} data-testid={`rx-send-sms-${rx.id}`}><MessageSquare className="w-3.5 h-3.5" />SMS</button>}
        {labels.includes("WhatsApp") && <button type="button" className={act} onClick={() => shareRx(rx.id, "WHATSAPP")} data-testid={`rx-send-wa-${rx.id}`}><Send className="w-3.5 h-3.5" />WhatsApp</button>}
      </>
    )}
  </div>
  );
};

export const RxStatusBadge = ({ status }) => {
  const s = RX_STATUS[status] || RX_STATUS.ISSUED;
  return <span className={`text-[11px] font-semibold rounded-full px-2 py-0.5 ${s.cls}`} data-testid="rx-status-badge">{s.label}</span>;
};

// Historique des ordonnances du patient : statuts, versions, renouvellement, correction.
export const RxHistory = ({ patientId, refreshKey, onRenew, onRevise, onCancelled }) => {
  const [items, setItems] = useState(null);
  const load = useCallback(() => {
    if (!patientId) return;
    api.get(`/prescriptions/patient/${patientId}`).then(({ data }) => setItems(data.items)).catch(() => setItems([]));
  }, [patientId]);
  useEffect(() => { load(); }, [load, refreshKey]);

  const [cancelling, setCancelling] = useState(null);
  const [reason, setReason] = useState("");
  const cancel = (rx) => { setReason(""); setCancelling(rx); };
  const confirmCancel = async () => {
    const rx = cancelling;
    try { await api.post(`/prescriptions/${rx.id}/cancel`, { reason }); toast.success("Ordonnance annulée"); setCancelling(null); onCancelled?.(rx.id); load(); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
  };

  if (!patientId) return null;
  return (
    <div className="mt-6" data-testid="rx-history">
      <Dialog open={!!cancelling} onOpenChange={(o) => !o && setCancelling(null)}>
        <DialogContent data-testid="rx-cancel-dialog">
          <DialogHeader><DialogTitle>Annuler l&apos;ordonnance {cancelling?.code} ?</DialogTitle></DialogHeader>
          <p className="text-sm text-[#5F7085]">Elle ne pourra plus être délivrée. Le motif est enregistré dans l&apos;historique de l&apos;ordonnance (il n&apos;est pas affiché publiquement).</p>
          <textarea value={reason} onChange={(e) => setReason(e.target.value)} rows={3} placeholder="Motif de l'annulation (5 caractères minimum)" className="w-full rounded-xl border border-[#E2E8F0] p-3 text-[15px]" data-testid="rx-cancel-reason" />
          <button type="button" disabled={reason.trim().length < 5} onClick={confirmCancel} className="min-h-[44px] rounded-xl bg-[#B42318] text-white font-semibold disabled:opacity-40" data-testid="rx-cancel-confirm">Annuler l&apos;ordonnance</button>
        </DialogContent>
      </Dialog>
      <h4 className="font-heading font-semibold text-[#1A2E26] mb-2">Ordonnances du patient</h4>
      {items === null && <p className="text-xs text-[#5A6E65]">Chargement…</p>}
      {items?.length === 0 && <p className="text-xs text-[#5A6E65]">Aucune ordonnance.</p>}
      <ul className="space-y-2">
        {(items || []).map((rx) => (
          <li key={rx.id} className="rounded-xl border border-[#E2E8F0] p-3 bg-white" data-testid={`rx-history-item-${rx.id}`}>
            <div className="flex flex-wrap items-center gap-2 text-sm">
              <span className="font-mono-num text-xs">{rx.code}</span>
              <RxStatusBadge status={rx.superseded_by ? "REPLACED" : rx.status} />
              {rx.version > 1 && <span className="text-[11px] text-[#5A6E65]">v{rx.version}</span>}
              <span className="text-xs text-[#5A6E65]">{formatDateFr(rx.created_at)} · {titleName(rx.doctor_name)}</span>
            </div>
            <p className="text-sm text-[#1A2E26] mt-1">{rx.items.map((i) => i.name).join(", ")}</p>
            {rx.cancel_reason && !rx.superseded_by && <p className="text-xs text-[#B42318] mt-1" data-testid={`rx-cancel-reason-${rx.id}`}>Motif d&apos;annulation : {rx.cancel_reason}</p>}
            <RxActions rx={rx} onRenew={onRenew} onRevise={onRevise} onCancel={cancel} />
          </li>
        ))}
      </ul>
    </div>
  );
};
