import JSZip from "jszip";
import api from "@/lib/api";
import { setPdfSink } from "@/lib/pdfSink";
import { downloadPrescriptionPDF } from "@/lib/prescriptionPdf";
import { downloadDeliveredDoc } from "@/components/MyDocuments";

// Tous les documents du patient en PDF dans un seul ZIP.
export async function downloadAllDocsZip() {
  const zip = new JSZip();
  const names = new Set();
  setPdfSink((name, blob) => {
    let n = name, i = 2;
    while (names.has(n)) n = name.replace(/\.pdf$/, `_${i++}.pdf`);
    names.add(n);
    zip.file(n, blob);
  });
  try {
    const rx = (await api.get("/prescriptions/mine", { params: { limit: 100 } })).data.items;
    for (const p of rx) await downloadPrescriptionPDF((await api.get(`/prescriptions/${p.id}/document`)).data);
    const dl = (await api.get("/deliveries/mine")).data.items.filter((x) => x.type !== "rx");
    for (const x of dl) await downloadDeliveredDoc(x.type, (await api.get(`/deliveries/doc/${x.type}/${x.ref_id}`)).data.data);
  } finally { setPdfSink(null); }
  if (!names.size) return 0;
  const url = URL.createObjectURL(await zip.generateAsync({ type: "blob" }));
  const a = Object.assign(document.createElement("a"), { href: url, download: "DocSoins_mes_documents.zip" });
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
  return names.size;
}
