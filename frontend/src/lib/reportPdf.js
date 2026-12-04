import { jsPDF } from "jspdf";
import { saveDoc } from "@/lib/pdfSink";
import QRCode from "qrcode";
import { drawPdfLogo, doctorHeader, signedFooter, rxTitle } from "@/lib/prescriptionPdf";
import { ageYears, rxPhrase } from "@/lib/posology";
import { norm } from "@/lib/drugCatalog";
import { titleName, dateDMY, longDateTime } from "@/lib/format";

const withBoxes = (it) => ({ ...it, boxes: it.boxes || (it.box_size && it.quantity ? Math.ceil(it.quantity / it.box_size) : null) });
export const rxLineText = (it) => `${rxTitle(it)} : ${rxPhrase(withBoxes(it))}`;
const clean = (t) => (t || "").split("\n").filter((l) => !/^\s*\[À compléter\]\s*$/.test(l)).join("\n").replace(/\[À compléter\]/g, "").trim();
// Prochain rendez-vous une seule fois, au format long (« mercredi 3 décembre 2026 à 9 h 30 »).
const nextText = (t) => {
  const s = clean(t).replace(/^prochain rendez-vous( planifié)?\s*:\s*/i, "");
  const m = s.match(/^(\d{4}-\d{2}-\d{2})(?:\s*(?:à|a)\s*(\d{1,2}:\d{2}))?(.*)$/);
  return m ? `${longDateTime(m[1], m[2] && m[2].padStart(5, "0"))}${m[3] || ""}` : s;
};

const patientLine = (p) => {
  const age = ageYears(p?.birth_date);
  return `${titleName(p?.name)}${p?.birth_date ? `, né(e) le ${dateDMY(p.birth_date)}${age !== null ? `, ${age} an${age > 1 ? "s" : ""}` : ""}` : ""}`;
};

const withTreatment = (doc) => {
  const items = doc.rx_items || [];
  const lines = items.map((it, i) => `${i + 1}. ${rxLineText(it)}`);
  const secs = doc.sections.map((s) => ({ ...s, content: /rendez-vous/i.test(s.title) ? nextText(s.content) : clean(s.content) }));
  if (!lines.length) return secs.filter((s) => s.content);
  const idx = secs.findIndex((s) => /traitement/i.test(s.title));
  const free = idx >= 0 ? secs[idx].content : "";
  const dup = !free || items.every((it) => norm(free).includes(norm(it.name || "").split(" ")[0])) || lines.some((l) => norm(l).includes(norm(free)));
  const tr = { title: "Traitement", content: [...lines, dup ? "" : `Complément : ${free}`].filter(Boolean).join("\n") };
  return (idx >= 0 ? secs.map((s, i) => (i === idx ? tr : s)) : [...secs, tr]).filter((s) => s.content);
};

// PDF d'un document médical VALIDÉ (contenu issu de la version signée).
export const downloadReportPDF = async (doc) => {
  const d = new jsPDF();
  const W = d.internal.pageSize.getWidth(), H = d.internal.pageSize.getHeight(), M = 14;
  d.setProperties({ title: doc.label, author: "DocSoins", creator: "DocSoins" });
  let y = doctorHeader(d, doc.doctor || {}, doc.clinic, W, M, (n) => n, false);
  const place = (doc.doctor?.city && doc.doctor.city !== "Conakry" ? doc.doctor.city : doc.doctor?.district) || "Conakry";
  d.setFont("helvetica", "normal"); d.setFontSize(10); d.setTextColor(11, 58, 92);
  d.text(`${place}, le ${dateDMY(doc.created_at || doc.validated_at)}`, W - M, y, { align: "right" });
  d.setFont("helvetica", "bold"); d.text(`Patient : ${patientLine(doc.patient)}`, M, y + 7);
  if (doc.recipient) { d.setFont("helvetica", "normal"); d.text(`Destinataire : ${doc.recipient}`, M, y + 13); }
  y += doc.recipient ? 24 : 18;
  d.setFont("helvetica", "bold"); d.setFontSize(14); d.text(doc.label.toUpperCase(), W / 2, y, { align: "center" });
  y += 10;
  const bottom = H - 62;
  withTreatment(doc).forEach((s) => {
    if (y > bottom) { d.addPage(); y = 20; }
    d.setFont("helvetica", "bold"); d.setFontSize(10.5); d.setTextColor(31, 95, 209); d.text(s.title, M, y); y += 6;
    d.setFont("helvetica", "normal"); d.setTextColor(40, 40, 40);
    d.splitTextToSize(s.content || "", W - 2 * M).forEach((line) => { if (y > bottom) { d.addPage(); y = 20; } d.text(line, M, y); y += 5; });
    y += 4;
  });
  const qr = await QRCode.toDataURL(`${process.env.REACT_APP_PUBLIC_SITE_URL}/verifier/${doc.verify_code}`, { margin: 0, width: 140 });
  signedFooter(d, { W, H, M, name: doc.doctor?.name, signature: doc.doctor?.signature_png, signedAt: doc.validated_at, code: doc.verify_code, qr, fs: (n) => n });
  saveDoc(d, `${doc.kind}_${(doc.validated_at || "").slice(0, 10)}.pdf`);
};
