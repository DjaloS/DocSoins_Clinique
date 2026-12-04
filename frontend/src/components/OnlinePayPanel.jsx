import { useEffect, useRef, useState } from "react";
import api, { formatApiErrorDetail } from "@/lib/api";
import { formatGNF } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Loader2, CheckCircle2, XCircle, CreditCard } from "lucide-react";
import { toast } from "sonner";
import { PaymentMethodCards, PaymentSkeleton } from "@/components/PaymentMethodCards";

// Tunnel téléconsultation : paiement Mobile Money par le patient (lien de paiement sécurisé Djomy).
export const OnlinePayPanel = ({ appt, onPaid }) => {
  const [method, setMethod] = useState("ORANGE_MONEY");
  const [phone, setPhone] = useState(appt.patient_phone || "");
  const [inv, setInv] = useState(null);
  const [busy, setBusy] = useState(false);
  const timer = useRef(null);
  useEffect(() => () => clearInterval(timer.current), []);

  const poll = (id) => {
    let n = 0;
    timer.current = setInterval(async () => {
      n += 1;
      try {
        const { data } = await api.get(`/billing/online-pay/${id}`);
        if (data.status !== "PENDING" || n > 48) {
          clearInterval(timer.current);
          setInv(data);
          if (data.status === "SUCCESSFUL") { toast.success("Paiement reçu. Rendez-vous confirmé."); onPaid && onPaid(); }
        }
      } catch { /* réseau instable : on réessaie */ }
    }, 2500);
  };

  const pay = async () => {
    setBusy(true);
    try {
      const { data } = await api.post("/billing/online-pay", { appointment_id: appt.id, method, phone });
      setInv(data); poll(data.id);
      if (data.payment_url) window.open(data.payment_url, "_blank", "noopener");
    } catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
    finally { setBusy(false); }
  };

  if (inv?.status === "SUCCESSFUL") return <p className="flex items-center gap-2 text-sm text-[#0A6E4F] font-medium" data-testid="online-pay-success"><CheckCircle2 className="w-4 h-4" />Paiement reçu, rendez-vous confirmé.</p>;
  if (inv?.status === "FAILED") return (
    <div className="space-y-2" data-testid="online-pay-failed">
      <p className="flex items-center gap-2 text-sm text-[#C92A2A]"><XCircle className="w-4 h-4" />Paiement non confirmé.</p>
      <Button variant="outline" onClick={() => setInv(null)} data-testid="online-pay-retry-btn">Réessayer</Button>
    </div>
  );
  if (inv?.payment_url) return (
    <div className="space-y-2" data-testid="online-pay-link">
      <p className="flex items-center gap-2 text-sm text-[#1A2E26]"><Loader2 className="w-4 h-4 animate-spin" />Finalisez le paiement sur la page sécurisée…</p>
      <a href={inv.payment_url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center justify-center min-h-[48px] px-4 rounded-md bg-[#0A6E4F] text-white text-sm font-medium" data-testid="online-pay-link-btn">Ouvrir la page de paiement</a>
    </div>
  );
  if (inv) return <p className="flex items-center gap-2 text-sm text-[#1A2E26]" data-testid="online-pay-pending"><Loader2 className="w-4 h-4 animate-spin" />Validez le paiement sur votre téléphone ({inv.ussd_code})…</p>;

  if (busy) return <PaymentSkeleton />;
  const needsPhone = method !== "CARD";
  return (
    <div className="space-y-4" data-testid="online-pay-panel">
      <p className="text-sm text-[#5A6E65]">Réglez votre téléconsultation ({formatGNF(appt.fee_gnf)}) pour la confirmer.</p>
      <PaymentMethodCards value={method} onChange={setMethod} methods={["ORANGE_MONEY", "MTN_MOMO", "CARD"]} testPrefix="online-pay-method" />
      {needsPhone && <div><Label>Numéro Mobile Money</Label><Input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="6XX XX XX XX" inputMode="tel" data-testid="online-pay-phone-input" /></div>}
      <Button className="w-full min-h-[54px] bg-[#0A6E4F] hover:bg-[#00432A] active:scale-[0.98]" disabled={busy || (needsPhone && !phone)} onClick={pay} data-testid="online-pay-submit-btn">
        <CreditCard className="w-4 h-4" />Payer {formatGNF(appt.fee_gnf)}
      </Button>
    </div>
  );
};
