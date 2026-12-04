import { useEffect, useState } from "react";
import { jsPDF } from "jspdf";
import { saveDoc } from "@/lib/pdfSink";
import { toast } from "sonner";
import { FileDown } from "lucide-react";
import api from "@/lib/api";
import { formatGNF } from "@/lib/format";
import { drawPdfLogo } from "@/lib/prescriptionPdf";

const LABELS = { CASH: "Espèces", ORANGE_MONEY: "Orange Money", MTN_MOMO: "MTN MoMo", CARD: "Carte" };

export const receiptPdf = (r) => {
  const d = new jsPDF({ format: "a5" });
  drawPdfLogo(d, 12, 16, 16);
  d.setFontSize(13); d.text(`Reçu ${r.number}`, 12, 30);
  d.setFontSize(10);
  [["Émis par", r.doctor_name], ["Cabinet", r.clinic_address || "Non renseigné"], ["Date", new Date(r.date).toLocaleString("fr-FR")],
    ["Montant", `${r.amount_gnf.toLocaleString("fr-FR")} GNF`], ["Moyen de paiement", LABELS[r.method] || r.method],
    ...(r.amount_received_gnf && r.method === "CASH" ? [["Montant reçu", `${r.amount_received_gnf.toLocaleString("fr-FR")} GNF`], ["Monnaie rendue", `${(r.change_gnf || 0).toLocaleString("fr-FR")} GNF`]] : []),
    ...(r.due_gnf ? [["Reste à payer", `${(r.due_gnf - r.amount_gnf).toLocaleString("fr-FR")} GNF`]] : [])]
    .forEach(([k, v], i) => d.text(`${k} : ${v}`, 12, 42 + i * 8));
  d.setFontSize(8); d.setTextColor(120); d.text("Reçu généré via DocSoins, plateforme de gestion du cabinet", 12, 195);
  saveDoc(d, `recu_${r.number}.pdf`);
};

// Espace patient : reçus émis par le cabinet (aucune information médicale).
export const PatientReceipts = () => {
  const [items, setItems] = useState([]);
  useEffect(() => { api.get("/receipts/mine").then(({ data }) => setItems(data.items)).catch(() => {}); }, []);
  if (!items.length) return null;
  const dispute = async (r) => {
    if (!window.confirm("Signaler que vous n'avez pas effectué ce paiement ?")) return;
    await api.post(`/receipts/${r.id}/dispute`); toast.success("Signalement transmis à l'équipe DocSoins");
    setItems(items.map((x) => (x.id === r.id ? { ...x, disputed: true } : x)));
  };
  return (
    <section className="bg-white rounded-2xl border border-[#E2E8F0] p-4 mb-6" data-testid="patient-receipts">
      <h3 className="font-heading font-semibold mb-2">Mes reçus</h3>
      {items.map((r) => (
        <div key={r.id} className="flex flex-wrap items-center gap-2 py-2 border-t border-[#F1F4F2] text-sm" data-testid={`receipt-${r.id}`}>
          <span className="flex-1">{r.number} · {r.doctor_name} · {formatGNF(r.amount_gnf)}</span>
          <button type="button" onClick={() => receiptPdf(r)} className="px-3 min-h-[44px] rounded-xl border border-[#E2E8F0] inline-flex items-center gap-1" data-testid={`receipt-pdf-${r.id}`}><FileDown className="w-4 h-4" />PDF</button>
          {r.disputed ? <span className="text-xs text-[#8A5A00]">Signalé</span> :
            <button type="button" onClick={() => dispute(r)} className="px-3 min-h-[44px] rounded-xl text-xs text-[#C92A2A] underline" data-testid={`receipt-dispute-${r.id}`}>Je n&apos;ai pas effectué ce paiement</button>}
        </div>
      ))}
    </section>
  );
};
