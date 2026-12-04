import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { QRCodeSVG } from "qrcode.react";
import { ArrowLeft, Check, Download, Loader2 } from "lucide-react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import { putSecure, getSecure } from "@/lib/offlineQueue";
import { titleName } from "@/lib/format";
import { downloadPrescriptionPDF, rxTitle, rxDose, rxQty } from "@/lib/prescriptionPdf";

const dayMonth = (iso) => new Date(iso).toLocaleDateString("fr-FR", { day: "numeric", month: "short" });

// Écran ordonnance pour la pharmacie : QR de vérification, numéro, médicaments ; lisible sans réseau.
export default function RxScreen({ id }) {
  const [rx, setRx] = useState(undefined);
  const [cached, setCached] = useState(false);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    (async () => {
      const c = await getSecure(`rx:doc:${id}`);
      if (c) { setRx(c); setCached(true); }
      try {
        const { data } = await api.get(`/prescriptions/${id}/document`);
        await putSecure(`rx:doc:${id}`, data); setRx(data); setCached(true);
      } catch { if (!c) setRx(null); }
    })();
  }, [id]);
  const pdf = async () => {
    setBusy(true);
    try { await downloadPrescriptionPDF(rx); } catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); } finally { setBusy(false); }
  };
  const back = <Link to="/patient?tab=documents" className="inline-flex items-center gap-1.5 min-h-[44px] text-sm font-medium text-[#1F5FD1]" data-testid="rx-back"><ArrowLeft className="w-4 h-4" />Mes documents</Link>;
  if (rx === undefined) return <div className="h-64 rounded-2xl bg-[#EEF1F5] animate-pulse" data-testid="rx-loading" />;
  if (rx === null) return <div>{back}<p className="text-sm text-[#5F7085] mt-2" data-testid="rx-unavailable">Ordonnance indisponible sans réseau sur ce téléphone. Ouvrez-la une fois avec du réseau pour la garder.</p></div>;
  const short = (rx.code || "").replace(/^ORD-/, "").slice(0, 8);
  return (
    <div className="max-w-xl mx-auto" data-testid="rx-screen">
      {back}
      <h1 className="font-heading text-2xl font-bold text-[#0B3A5C] mt-1">Ordonnance du {dayMonth(rx.created_at)}</h1>
      <p className="text-sm text-[#5F7085]">{titleName(rx.doctor_name)}{rx.doctor?.specialty ? ` · ${rx.doctor.specialty}` : ""}</p>
      <div className="bg-white rounded-2xl border border-[#E2E8F0] p-5 mt-4 flex flex-col items-center text-center" data-testid="rx-qr-card">
        <QRCodeSVG value={`${process.env.REACT_APP_PUBLIC_SITE_URL}/verifier/${short}`} size={208} level="M" data-testid="rx-qr" />
        <p className="font-heading font-bold tracking-wider text-[#0B3A5C] mt-3" data-testid="rx-code">{rx.code}</p>
        <p className="text-xs text-[#5F7085] mt-1 max-w-xs">Le pharmacien scanne ce code pour vérifier que l&apos;ordonnance est authentique.</p>
      </div>
      <ul className="bg-white rounded-2xl border border-[#E2E8F0] mt-3 divide-y divide-[#EEF1F5]" data-testid="rx-items">
        {(rx.items || []).map((it, i) => (
          <li key={i} className="px-4 py-3 text-sm" data-testid={`rx-item-${i}`}>
            <p className="text-[#0B3A5C]"><b>{rxTitle(it)}</b>{rxQty(it) && <span> · {rxQty(it).replace(/^Qté : /, "")}</span>}</p>
            <p className="text-[#5F7085]">{rxDose(it)}</p>
          </li>))}
      </ul>
      {cached && <p className="text-xs font-semibold text-[#1F5FD1] mt-3 flex items-center gap-1" data-testid="rx-offline-ready"><Check className="w-3.5 h-3.5" />Disponible sans réseau sur ce téléphone</p>}
      <button type="button" onClick={pdf} disabled={busy} className="mt-3 w-full min-h-[48px] rounded-xl bg-[#1F5FD1] text-white font-semibold inline-flex items-center justify-center gap-2" data-testid="rx-download-pdf">
        {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <><Download className="w-4 h-4" />Télécharger le PDF</>}
      </button>
    </div>
  );
}
