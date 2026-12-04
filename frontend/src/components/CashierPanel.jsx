import { useEffect, useState } from "react";
import api, { formatApiErrorDetail, isNetworkError } from "@/lib/api";
import { enqueue } from "@/lib/offlineQueue";
import { useAuth } from "@/context/AuthContext";
import { usePersistentState } from "@/lib/persistentState";
import { formatGNF, METHOD_LABELS, titleName } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Loader2 } from "lucide-react";
import { toast } from "sonner";
import { PaymentMethodCards, PaymentSkeleton } from "@/components/PaymentMethodCards";

// Caisse virtuelle : enregistre les encaissements déclarés au cabinet. Aucun argent ne transite par DocSoins.
const digits = (s) => String(s || "").replace(/\D/g, "");
const grouped = (s) => (digits(s) ? new Intl.NumberFormat("fr-FR").format(Number(digits(s))).replace(/\u202f|\u00a0/g, " ") : "");
export default function CashierPanel({ doctorId, prefill, onPaid }) {
  const { user } = useAuth();
  const [method, setMethod] = useState("CASH");
  const key = `${doctorId}:${prefill?.appointmentId || prefill?.patientId || ""}`;
  const [amount, setAmount] = usePersistentState(`cash:amount:${key}`, prefill?.amount ? String(prefill.amount) : "");
  const [received, setReceived] = usePersistentState(`cash:recv:${key}`, "");
  const [patientName, setPatientName] = useState(prefill?.patientName || "");
  const [loading, setLoading] = useState(false);
  const [active, setActive] = useState(["CASH"]);
  useEffect(() => { if (doctorId) api.get(`/billing/methods/${doctorId}`).then(({ data }) => setActive(data.active)).catch(() => {}); }, [doctorId]);
  const cash = method === "CASH";
  const change = received && amount ? Number(received) - Number(amount) : 0;

  const reset = () => { setAmount(""); setReceived(""); setPatientName(prefill?.patientName || ""); };

  const record = async () => {
    if (!amount || (cash && Number(received) < Number(amount))) { toast.error(cash ? "Montant reçu insuffisant" : "Montant requis"); return; }
    setLoading(true);
    const payload = {
      doctor_id: doctorId, amount_gnf: Number(amount), amount_received_gnf: cash ? Number(received) : Number(amount), method,
      patient_name: patientName || "Patient", patient_id: prefill?.patientId || null, appointment_id: prefill?.appointmentId || null,
      client_ref: crypto.randomUUID(),
    };
    const queueIt = async () => {
      await enqueue("cash", user.id, payload);
      toast.success(`Hors ligne : encaissement en attente d'envoi. Monnaie à rendre : ${formatGNF(payload.amount_received_gnf - payload.amount_gnf)}`);
      reset();
    };
    try {
      if (!navigator.onLine) { await queueIt(); return; }
      const { data } = await api.post("/billing/cash", payload);
      toast.success(cash ? `Encaissé. Monnaie à rendre : ${formatGNF(data.change_gnf)}` : `Encaissement ${METHOD_LABELS[method]} enregistré`);
      reset(); onPaid && onPaid(data);
    } catch (e) { if (isNetworkError(e)) await queueIt(); else toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
    finally { setLoading(false); }
  };

  return (
    <div className="bg-white rounded-2xl border border-[#E2E8F0] p-5" data-testid="cashier-panel">
      <h3 className="font-heading font-bold text-[#0B3A5C] mb-1">Enregistrer un encaissement</h3>
      <p className="text-xs text-[#5A6E65] mb-4" data-testid="cashier-direct-note">Le patient paie directement le médecin. DocSoins enregistre seulement l&apos;encaissement déclaré, aucun argent ne transite par DocSoins.</p>
      {active.length > 1 ? <div className="mb-6"><PaymentMethodCards value={method} onChange={setMethod} methods={active} /></div>
        : <p className="mb-4 text-sm font-medium text-[#1F5FD1]" data-testid="cashier-cash-only">Moyen actif : Espèces</p>}
      {loading ? <PaymentSkeleton /> : !prefill?.appointmentId ? (
        <p className="rounded-xl bg-[#F4F6F8] p-4 text-sm text-[#0B3A5C]" data-testid="cashier-need-appt">Sélectionnez un rendez-vous ou une consultation à encaisser. Pour un patient sans rendez-vous, enregistrez d&apos;abord son arrivée.</p>
      ) : (
        <div className="space-y-3">
          <p className="text-sm text-[#0B3A5C]" data-testid="cashier-patient-name">Patient : <strong>{titleName(patientName || "Patient")}</strong></p>
          <div>
            <Label htmlFor="amt">Montant (GNF)</Label>
            <Input id="amt" type="text" inputMode="numeric" value={grouped(amount)} onChange={(e) => setAmount(digits(e.target.value))} placeholder="150 000" className="h-12 text-base" data-testid="cashier-amount-input" />
          </div>
          {cash ? (
            <>
              <div>
                <Label htmlFor="recv">Montant reçu (GNF)</Label>
                <Input id="recv" type="text" inputMode="numeric" value={grouped(received)} onChange={(e) => setReceived(digits(e.target.value))} placeholder="200 000" className="h-12 text-base" data-testid="cashier-received-input" />
              </div>
              {received && amount && (change >= 0 ? (
                <div className="rounded-xl p-4 bg-[#E8EEF9] text-[#0B3A5C]" data-testid="cashier-change">
                  <p className="text-sm">Monnaie à rendre</p>
                  <p className="text-3xl font-bold tracking-tight">{formatGNF(change)}</p>
                </div>
              ) : (
                <div className="rounded-xl p-4 bg-[#FDECEA] text-[#B42318]" data-testid="cashier-insufficient">
                  <p className="text-sm font-semibold">Montant reçu inférieur au montant dû</p>
                  <p className="text-2xl font-bold">Il manque {formatGNF(-change)}</p>
                </div>
              ))}
            </>
          ) : (
            <p className="text-xs text-[#9A6D00] bg-[#FEF7E6] rounded-lg p-2.5" data-testid="cashier-declared-note">Vérifiez la réception sur le téléphone ou le terminal du cabinet, puis déclarez l&apos;encaissement.</p>
          )}
          <Button className="w-full bg-[#1F5FD1] hover:bg-[#00432A] h-12" disabled={loading} onClick={record} data-testid={cash ? "cashier-pay-cash-btn" : "cashier-declare-btn"}>
            {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : cash ? "Valider l'encaissement espèces" : `Déclarer l'encaissement ${METHOD_LABELS[method]}`}
          </Button>
        </div>
      )}
    </div>
  );
}
