import { useEffect, useState } from "react";
import { ShieldCheck } from "lucide-react";
import { OtpField } from "@/components/MfaChallenge";
import { setStepUpHandler } from "@/lib/stepUp";
import api, { formatApiErrorDetail } from "@/lib/api";

// Demande le code Google Authenticator avant une action sensible, puis l'action reprend automatiquement.
export const StepUpDialog = () => {
  const [pending, setPending] = useState(null);
  const [code, setCode] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    setStepUpHandler(() => new Promise((resolve, reject) => { setCode(""); setError(""); setPending({ resolve, reject }); }));
    return () => setStepUpHandler(null);
  }, []);
  if (!pending) return null;
  const cancel = () => { pending.reject(new Error("cancel")); setPending(null); };
  const confirm = async () => {
    setBusy(true); setError("");
    try { await api.post("/auth/step-up", { code }); pending.resolve(); setPending(null); }
    catch (e) { setError(formatApiErrorDetail(e.response?.data?.detail)); setCode(""); }
    finally { setBusy(false); }
  };
  return (
    <div className="fixed inset-0 z-[100] bg-black/40 flex items-end sm:items-center justify-center p-3" data-testid="stepup-dialog">
      <form onSubmit={(e) => { e.preventDefault(); confirm(); }} className="bg-white rounded-2xl p-5 w-full max-w-sm space-y-4">
        <h3 className="font-heading font-semibold text-[#1A2E26] flex items-center gap-2"><ShieldCheck className="w-5 h-5 text-[#0A6E4F]" />Confirmation requise</h3>
        <p className="text-sm text-[#5A6E65]">Action sensible : saisissez le code à 6 chiffres de Google Authenticator.</p>
        <OtpField value={code} onChange={setCode} testId="stepup-code-input" />
        {error && <p className="text-sm text-[#C92A2A]" data-testid="stepup-error">{error}</p>}
        <div className="grid grid-cols-2 gap-2">
          <button type="button" onClick={cancel} className="min-h-[48px] rounded-xl border border-[#E2E8F0] text-sm" data-testid="stepup-cancel">Annuler</button>
          <button type="submit" disabled={busy || code.length !== 6} className="min-h-[48px] rounded-xl bg-[#0A6E4F] text-white text-sm disabled:opacity-40" data-testid="stepup-submit">Confirmer</button>
        </div>
      </form>
    </div>
  );
};
