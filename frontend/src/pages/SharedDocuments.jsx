import { useState } from "react";
import { useParams } from "react-router-dom";
import { Loader2, Download, ShieldCheck } from "lucide-react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import { downloadDeliveredDoc } from "@/components/MyDocuments";

// Lien envoyé au patient (/d/:token) : code de vérification puis téléchargement des PDF.
export default function SharedDocuments() {
  const { token } = useParams();
  const [code, setCode] = useState("");
  const [docs, setDocs] = useState(null);
  const [busy, setBusy] = useState(false);
  const open = async (e) => {
    e.preventDefault(); setBusy(true);
    try { const { data } = await api.post(`/deliveries/shared/${token}`, { code }); setDocs(data.documents); }
    catch (err) { toast.error(formatApiErrorDetail(err.response?.data?.detail)); }
    finally { setBusy(false); }
  };
  return (
    <div className="min-h-screen bg-[#F4F6F8] flex items-start justify-center p-4 pt-16">
      <div className="w-full max-w-md bg-white rounded-2xl border border-[#E2E8F0] p-6 space-y-4" data-testid="shared-docs">
        <h1 className="font-heading text-xl font-bold text-[#0B3A5C] flex items-center gap-2"><ShieldCheck className="w-5 h-5 text-[#1F5FD1]" />Vos documents DocSoins</h1>
        {!docs ? <form onSubmit={open} className="space-y-3">
          <label className="block text-sm font-semibold text-[#0B3A5C]">Code de vérification (6 chiffres, dans le message reçu)
            <input value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))} inputMode="numeric" className="mt-1 w-full h-12 rounded-xl border border-[#E2E8F0] px-3 text-lg tracking-widest" data-testid="shared-code" /></label>
          <button type="submit" disabled={busy || code.length !== 6} className="w-full min-h-[48px] rounded-xl bg-[#1F5FD1] text-white font-semibold disabled:opacity-50" data-testid="shared-open">{busy ? <Loader2 className="w-4 h-4 animate-spin mx-auto" /> : "Ouvrir mes documents"}</button>
          <p className="text-xs text-[#5B6B7A]">Lien valable 7 jours. Les documents sont aussi dans « Mes documents » de votre espace patient.</p>
        </form> : <div className="space-y-2">{docs.map((d, i) => (
          <button key={i} type="button" onClick={() => downloadDeliveredDoc(d.type, d.data)} className="w-full min-h-[52px] rounded-xl border border-[#E2E8F0] px-4 flex items-center justify-between text-[#0B3A5C] font-semibold" data-testid={`shared-doc-${d.type}`}>
            {d.label}<Download className="w-4 h-4 text-[#1F5FD1]" /></button>))}</div>}
      </div>
    </div>
  );
}
