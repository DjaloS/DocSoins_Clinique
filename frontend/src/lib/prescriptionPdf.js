import { jsPDF } from "jspdf";
import { saveDoc } from "@/lib/pdfSink";
import QRCode from "qrcode";
import { titleName, dateDMY } from "@/lib/format";
import { SLOTS, MEALS, posologyText, ageYears, qtyLabel, unitLabel, packName } from "@/lib/posology";

// Logo texte « DocSoins » vectoriel (croix rouge à la place du point du i).
export const drawPdfLogo = (d, x, y, size = 20) => {
  d.setFont("helvetica", "bold"); d.setFontSize(size); d.setTextColor(11, 58, 92);
  d.text("Doc", x, y);
  d.setTextColor(31, 95, 209);
  d.text("Soins", x + d.getTextWidth("Doc"), y);
};

const rays = (d, x, y, r, angles) => angles.forEach((a) => {
  const t = (a * Math.PI) / 180;
  d.line(x + Math.cos(t) * r * 1.3, y - Math.sin(t) * r * 1.3, x + Math.cos(t) * r * 1.8, y - Math.sin(t) * r * 1.8);
});

// Pictogrammes vectoriels légers : soleil levant, soleil, soleil couchant, lune.
const drawIcon = (d, slot, x, y, r, active) => {
  const col = active ? { morning: [245, 184, 28], noon: [240, 160, 0], evening: [230, 110, 40], bedtime: [40, 60, 120] }[slot] : [215, 220, 226];
  d.setFillColor(...col); d.setDrawColor(...col); d.setLineWidth(0.3);
  if (slot === "noon") { d.circle(x, y, r, "F"); rays(d, x, y, r, [0, 45, 90, 135, 180, 225, 270, 315]); return; }
  if (slot === "bedtime") { d.circle(x, y, r, "F"); d.setFillColor(255, 255, 255); d.circle(x + r * 0.5, y - r * 0.35, r * 0.85, "F"); return; }
  d.circle(x, y + r * 0.35, r, "F");
  d.setFillColor(255, 255, 255); d.rect(x - r * 1.9, y + r * 0.35, r * 3.8, r * 1.2, "F");
  d.setDrawColor(...col); d.line(x - r * 1.8, y + r * 0.35, x + r * 1.8, y + r * 0.35);
  rays(d, x, y + r * 0.35, r, [30, 90, 150]);
};

// En-tête médecin commun (compte rendu) : nom, spécialité, adresse, téléphone, n° d'Ordre.
export const doctorHeader = (d, doc, c, W, M, fs, showOnmg = true) => {
  d.setFont("helvetica", "bold"); d.setFontSize(fs(14)); d.setTextColor(11, 58, 92);
  d.text(titleName(doc.name) || "", M, 16);
  d.setFont("helvetica", "normal"); d.setFontSize(fs(9.5)); d.setTextColor(91, 107, 122);
  const lines = [doc.specialty, doc.address || c?.address, [doc.phone || c?.phone].filter(Boolean).map((p) => `Tél : ${p}`)[0],
    showOnmg && `N° d'Ordre (ONMG) : ${doc.onmg_number || "non renseigné"}`].filter(Boolean);
  let y = 22;
  lines.forEach((l) => d.splitTextToSize(l, W - 2 * M).forEach((s) => { d.text(s, M, y); y += 4.5; }));
  const seg = (W - 2 * M) / 3;
  [[31, 95, 209], [242, 165, 22], [11, 58, 92]].forEach(([r, g, b], i) => { d.setFillColor(r, g, b); d.rect(M + i * seg, y, seg, 0.8, "F"); });
  return y + 8;
};

const pad = (n) => String(n).padStart(2, "0");
// Pied de page du compte rendu : signature, « Signé électroniquement le … », QR + code court, petit logo DocSoins.
export const signedFooter = (d, { W, H, M, signature, signedAt, code, qr, fs, extra, name }) => {
  const sy = H - 52, sw = 56, qs = 20;
  if (signature) { try { d.addImage(signature, "PNG", W - M - sw, sy, sw, sw * 0.375); } catch { /* signature illisible */ } }
  const t = new Date(signedAt || Date.now());
  d.setFont("helvetica", "normal"); d.setFontSize(fs(8.5)); d.setTextColor(11, 58, 92);
  d.text(`Signé électroniquement le ${pad(t.getDate())}/${pad(t.getMonth() + 1)}/${t.getFullYear()} à ${t.getHours()} h ${pad(t.getMinutes())}`, W - M, sy + 26, { align: "right" });
  if (name) { d.setFont("helvetica", "bold"); d.text(titleName(name), W - M, sy + 31, { align: "right" }); d.setFont("helvetica", "normal"); }
  if (extra) d.text(extra, M, sy + 4);
  d.addImage(qr, "PNG", M, H - qs - 12, qs, qs);
  d.setFontSize(fs(8)); d.setTextColor(91, 107, 122);
  d.text([`Code de vérification : ${code}`, "Scannez le QR code pour vérifier ce document"], M + qs + 3, H - qs - 4);
  drawPdfLogo(d, W - M - 22, H - 8, fs(10));
};

const fmtN = (n) => String(n).replace(".", ",");
export const rxTitle = (it) => (it.form && !(it.name || "").toLowerCase().includes(it.form.toLowerCase()) ? `${it.name} · ${it.form}` : it.name);
export const rxDose = (it) => {
  if (!it.intakes || !SLOTS.some(({ k }) => it.intakes[k])) return posologyText(it);
  const parts = SLOTS.filter(({ k }) => it.intakes[k]).map(({ k, label }) => `${fmtN(it.intakes[k])} ${label.toLowerCase()}`);
  return [parts.join(", "), MEALS[it.meal], it.duration_days && `${it.duration_days} jour${it.duration_days > 1 ? "s" : ""}`].filter(Boolean).join(" · ");
};
const boxesOf = (it) => it.boxes || (it.box_size && it.quantity ? Math.ceil(it.quantity / it.box_size) : null);
const qtyShort = (it) => { const b = boxesOf(it); return b ? `${b} ${packName(it, b)}` : qtyLabel(it) || ""; };
export const rxQty = (it) => { const q = qtyShort(it); return q ? `Qté : ${q}` : ""; };

// Polices Poppins intégrées au PDF (repli Helvetica si le chargement échoue).
let FONT = null;
const b64 = (buf) => { let s = ""; const u = new Uint8Array(buf); for (let i = 0; i < u.length; i += 0x8000) s += String.fromCharCode.apply(null, u.subarray(i, i + 0x8000)); return btoa(s); };
const WEIGHTS = [["Regular", "normal"], ["SemiBold", "semibold"], ["Bold", "bold"]];
const loadPoppins = async (d) => {
  if (FONT === null) {
    FONT = await Promise.all(WEIGHTS.map(([w]) => fetch(`${process.env.PUBLIC_URL || ""}/fonts/Poppins-${w}.ttf`)
      .then((r) => { if (!r.ok) throw new Error("font"); return r.arrayBuffer(); }).then(b64))).catch(() => false);
  }
  if (!FONT) return "helvetica";
  WEIGHTS.forEach(([w, st], i) => { d.addFileToVFS(`Poppins-${w}.ttf`, FONT[i]); d.addFont(`Poppins-${w}.ttf`, "Poppins", st); });
  return "Poppins";
};

const SLOT_LE = { morning: "le matin", noon: "le midi", evening: "le soir", bedtime: "au coucher" };
const joinFr = (a) => (a.length > 1 ? `${a.slice(0, -1).join(", ")} et ${a[a.length - 1]}` : a[0] || "");
const cap = (t) => (t ? `${t[0].toUpperCase()}${t.slice(1)}` : "");
// « 1 comprimé le matin, le midi et le soir, pendant le repas, pendant 7 jours. »
export const rxSentence = (it) => {
  const on = SLOTS.filter(({ k }) => Number(it.intakes?.[k]) > 0);
  const u = (n) => unitLabel(it.unit === "sirop" ? "" : it.unit || "", n);
  const vals = on.map(({ k }) => Number(it.intakes[k]));
  const dose = !on.length ? it.dosage || ""
    : vals.every((v) => v === vals[0]) ? `${fmtN(vals[0])} ${u(vals[0])} ${joinFr(on.map(({ k }) => SLOT_LE[k]))}`
      : joinFr(on.map(({ k }) => `${fmtN(it.intakes[k])} ${u(it.intakes[k])} ${SLOT_LE[k]}`));
  const dur = it.duration_days ? `pendant ${it.duration_days} jour${it.duration_days > 1 ? "s" : ""}` : it.duration ? `pendant ${it.duration}` : "";
  const s = [dose.replace(/\s+/g, " ").trim(), MEALS[it.meal], dur].filter(Boolean).join(", ").replace(/\.$/, "");
  return s ? `${s}.` : "";
};
const nameOf = (it) => {
  const n = (x) => String(x || "").toLowerCase().replace(/\s+/g, "");
  return [it.name, it.strength && !n(it.name).includes(n(it.strength)) ? it.strength : ""].filter(Boolean).join(" ");
};
export const formRoute = (it) => {
  const form = String(it.form || it.unit || "").replace(/\s*\(e\)/gi, "").replace(/\s+/g, " ").trim();
  return [cap(form), it.route && `voie ${it.route}`].filter(Boolean).join(", ");
};

const NAVY = [11, 58, 92], ROYAL = [31, 95, 209], GREY = [91, 107, 122], PALE = [150, 162, 176];

// Mise en page d'un médicament : mesure (draw = false) ou dessin. Renvoie la hauteur utilisée.
const item = (d, F, it, i, y, g, s, draw) => {
  const { M, W, k, RC } = g;
  const tx = M + 7.5 * k, tw = W - M - RC - 3 * k - tx;
  const lh = 3.9 * k * s;
  let yy = y + 3.4 * k * s;
  const nm = nameOf(it), fr = formRoute(it);
  d.setFont(F, "bold"); d.setFontSize(9.5 * s);
  const nmLines = d.splitTextToSize(nm, tw);
  const lastW = d.getTextWidth(nmLines[nmLines.length - 1]);
  d.setFont(F, "normal"); d.setFontSize(7.2 * s);
  const frW = d.getTextWidth(fr);
  if (draw) {
    d.setFillColor(...NAVY); d.circle(M + 2.6 * k, y + 2.4 * k * s, 2.3 * k * s, "F");
    d.setFont(F, "bold"); d.setFontSize(7.5 * s); d.setTextColor(255, 255, 255);
    d.text(String(i + 1), M + 2.6 * k, y + 2.4 * k * s + 0.95 * s, { align: "center" });
    d.setFontSize(9.5 * s); d.setTextColor(...NAVY);
    nmLines.forEach((l, j) => d.text(l, tx, yy + j * lh));
  }
  yy += (nmLines.length - 1) * lh;
  if (fr) {
    const inline = lastW + 2 * k + frW <= tw;
    if (!inline) yy += lh;
    if (draw) { d.setFont(F, "normal"); d.setFontSize(7.2 * s); d.setTextColor(...GREY); d.text(fr, inline ? tx + lastW + 2 * k : tx, yy); }
  }
  d.setFont(F, "normal"); d.setFontSize(8.3 * s);
  const ph = d.splitTextToSize(rxSentence(it) || "", tw);
  ph.forEach((l) => { yy += lh; if (draw) { d.setTextColor(...NAVY); d.text(l, tx, yy); } });
  if (it.non_substitutable) {
    yy += lh * 1.05;
    if (draw) {
      d.setFont(F, "semibold"); d.setFontSize(6.5 * s);
      const w = d.getTextWidth("Non substituable") + 3 * k;
      d.setFillColor(255, 244, 220); d.setDrawColor(242, 165, 22); d.setLineWidth(0.2);
      d.roundedRect(tx, yy - 2.6 * k * s, w, 3.6 * k * s, 0.8, 0.8, "FD");
      d.setTextColor(110, 81, 16); d.text("Non substituable", tx + 1.5 * k, yy);
    }
  }
  if (it.instructions) {
    d.setFont(F, "normal"); d.setFontSize(7.5 * s);
    d.splitTextToSize(it.instructions, tw).forEach((l) => { yy += lh * 0.95; if (draw) { d.setTextColor(...GREY); d.text(l, tx, yy); } });
  }
  const h = Math.max(yy - y + 1.6 * k * s, 11.5 * k * s);
  if (draw) {
    const q = qtyShort(it), rx = W - M;
    if (q) {
      d.setFont(F, "semibold"); d.setFontSize(6.8 * s);
      const w = d.getTextWidth(q) + 4 * k;
      d.setFillColor(...NAVY); d.roundedRect(rx - w, y + 0.4 * k, w, 4.2 * k * s, 2.1 * k * s, 2.1 * k * s, "F");
      d.setTextColor(255, 255, 255); d.text(q, rx - w / 2, y + 0.4 * k + 2.95 * k * s, { align: "center" });
    }
    const cw = RC / 4, py = y + 8.2 * k * s;
    SLOTS.forEach(({ k: sl }, j) => {
      const n = Number(it.intakes?.[sl]) || 0, cx = rx - RC + cw * j + cw * 0.35;
      drawIcon(d, sl, cx, py - 0.9 * k, 1.05 * k * s, n > 0);
      d.setFont(F, "semibold"); d.setFontSize(6.8 * s); d.setTextColor(...(n ? NAVY : PALE));
      d.text(fmtN(n), cx + 2.4 * k, py);
    });
  }
  return h;
};

// Ordonnance A5 : une seule page de 1 à 8 médicaments (taille adaptée si besoin), signature et QR code compris.
export const buildPrescriptionPDF = async (rx, format = "a5") => {
  const d = new jsPDF({ format, compress: true });
  const F = await loadPoppins(d);
  const W = d.internal.pageSize.getWidth(), H = d.internal.pageSize.getHeight(), k = W / 148, M = 10 * k;
  const g = { M, W, k, RC: 31 * k };
  const draft = rx.status === "DRAFT" || rx.draft === true;
  d.setProperties({ title: `Ordonnance ${rx.code || ""}`.trim(), subject: "Ordonnance médicale", author: "DocSoins", creator: "DocSoins", keywords: "DocSoins, ordonnance" });
  d.setCreationDate(new Date());
  const doc = rx.doctor || {}, c = rx.clinic || {};
  // En-tête du médecin
  let y = 13 * k;
  d.setFont(F, "bold"); d.setFontSize(14); d.setTextColor(...NAVY); d.text(titleName(doc.name) || "", M, y);
  d.setFont(F, "semibold"); d.setFontSize(8.5); d.setTextColor(...ROYAL); if (doc.specialty) d.text(doc.specialty, M, y + 4.6 * k);
  d.setFont(F, "normal"); d.setFontSize(7); d.setTextColor(...GREY);
  const addr = [c.name, doc.address || c.address].filter(Boolean).join(", ");
  let hy = y + 8.6 * k;
  d.splitTextToSize(addr, W - 2 * M - 40 * k).slice(0, 2).forEach((l) => { d.text(l, M, hy); hy += 3.4 * k; });
  const phone = doc.phone || c.phone;
  if (phone) { d.text(phone, M, hy); hy += 3.4 * k; }
  d.setFont("helvetica", "bold"); d.setFontSize(11.5);
  drawPdfLogo(d, W - M - d.getTextWidth("DocSoins"), y, 11.5);
  d.setFont(F, "normal"); d.setFontSize(6.5); d.setTextColor(...GREY); d.text("Ordonnance sécurisée", W - M, y + 4 * k, { align: "right" });
  y = Math.max(hy, y + 12 * k) + 1.2 * k;
  const seg = (W - 2 * M) / 3;
  [[31, 95, 209], [242, 165, 22], [11, 58, 92]].forEach((col, i) => { d.setFillColor(...col); d.rect(M + i * seg, y, seg, 1.06, "F"); });
  y += 4.5 * k;
  // Encadré du patient
  d.setFillColor(244, 246, 249); d.roundedRect(M, y, W - 2 * M, 14 * k, 1.8, 1.8, "F");
  const age = ageYears(rx.patient_birth_date);
  const place = (doc.city && doc.city !== "Conakry" ? doc.city : doc.district) || "Conakry";
  d.setFont(F, "normal"); d.setFontSize(6.3); d.setTextColor(...GREY);
  d.text("Patient", M + 3.5 * k, y + 3.8 * k); d.text(`${place}, le`, W - M - 3.5 * k, y + 3.8 * k, { align: "right" });
  d.setFont(F, "bold"); d.setFontSize(9.5); d.setTextColor(...NAVY);
  d.text(titleName(rx.patient_name) || "", M + 3.5 * k, y + 8 * k); d.text(dateDMY(rx.created_at), W - M - 3.5 * k, y + 8 * k, { align: "right" });
  d.setFont(F, "normal"); d.setFontSize(6.8); d.setTextColor(...GREY);
  d.text([rx.patient_birth_date ? `Né(e) le ${dateDMY(rx.patient_birth_date)}` : "", age !== null ? `${age} an${age > 1 ? "s" : ""}` : "", rx.patient_weight ? `${fmtN(rx.patient_weight)} kg` : ""].filter(Boolean).join(", "), M + 3.5 * k, y + 11.6 * k);
  if (rx.valid_until) d.text(`Valable jusqu'au ${dateDMY(rx.valid_until)}`, W - M - 3.5 * k, y + 11.6 * k, { align: "right" });
  y += 20 * k;
  // Titre
  d.setFont(F, "bold"); d.setFontSize(9.5); d.setTextColor(...NAVY);
  const cs = 1.4, tw = d.getTextWidth("ORDONNANCE") + cs * 9;
  d.text("ORDONNANCE", W / 2 - tw / 2, y, { charSpace: cs });
  d.setDrawColor(210, 218, 228); d.setLineWidth(0.2);
  d.line(M, y - 1.1, W / 2 - tw / 2 - 4 * k, y - 1.1); d.line(W / 2 + tw / 2 + 4 * k, y - 1.1, W - M, y - 1.1);
  if ((rx.version || 1) > 1) { d.setFont(F, "normal"); d.setFontSize(6.5); d.setTextColor(...GREY); d.text(`Version ${rx.version}. Remplace et annule la version précédente.`, W / 2, y + 3.8 * k, { align: "center" }); y += 3 * k; }
  y += 5.5 * k;
  // Libellés des moments, une seule fois
  const labels = (yy) => {
    d.setFont(F, "normal"); d.setFontSize(5.6); d.setTextColor(...PALE);
    SLOTS.forEach(({ label }, j) => d.text(label, W - M - g.RC + (g.RC / 4) * j + (g.RC / 4) * 0.35, yy, { align: "center" }));
  };
  labels(y); y += 2.5 * k;
  const footTop = H - 36 * k;
  const items = rx.items || [];
  let s = 1;
  const gap = 2.6 * k;
  const total = (sc) => items.reduce((t, it, i) => t + item(d, F, it, i, 0, g, sc, false) + gap, 0) + (rx.notes ? 9 * k : 0);
  if (items.length <= 8) { for (const sc of [1, 0.94, 0.88, 0.82, 0.76, 0.7]) { s = sc; if (total(sc) <= footTop - y) break; } }
  items.forEach((it, i) => {
    const h = item(d, F, it, i, y, g, s, false);
    if (items.length > 8 && y + h > footTop) { d.addPage(format); y = 16 * k; labels(y); y += 2.5 * k; }
    item(d, F, it, i, y, g, s, true);
    y += h;
    if (i < items.length - 1) { d.setDrawColor(238, 242, 246); d.setLineWidth(0.2); d.line(M + 7.5 * k, y + gap / 2 - 0.6, W - M, y + gap / 2 - 0.6); }
    y += gap;
  });
  if (rx.notes) {
    d.setFont(F, "normal"); d.setFontSize(7.5 * s); d.setTextColor(...GREY);
    d.splitTextToSize(`Conseils : ${rx.notes}`, W - 2 * M).slice(0, 2).forEach((l) => { d.text(l, M, y + 2); y += 3.6 * k; });
  }
  // Pied : renouvellement, QR code, signature
  const fy = H - 33 * k;
  d.setFont(F, "bold"); d.setFontSize(7.5); d.setTextColor(...NAVY);
  d.text(rx.renewals ? `Renouvelable ${rx.renewals} fois.` : "Non renouvelable.", M, fy);
  d.setDrawColor(210, 218, 228); d.setLineWidth(0.2); d.line(M, fy + 3 * k, W - M, fy + 3 * k);
  const shortCode = (rx.code || "").replace(/^ORD-/, "").slice(0, 8);
  const qr = await QRCode.toDataURL(`${process.env.REACT_APP_PUBLIC_SITE_URL}/verifier/${shortCode}`, { margin: 0, width: 220 });
  const qs = 15 * k, qy = fy + 6 * k;
  d.addImage(qr, "PNG", M, qy, qs, qs);
  d.setFont(F, "bold"); d.setFontSize(8.5); d.setTextColor(...NAVY); d.text(shortCode || "-", M + qs + 3 * k, qy + 4 * k);
  d.setFont(F, "normal"); d.setFontSize(6.3); d.setTextColor(...GREY);
  d.text("Code de vérification", M + qs + 3 * k, qy + 7.6 * k); d.text("Scannez pour vérifier sur docsoins.com", M + qs + 3 * k, qy + 10.6 * k);
  if (!draft && doc.signature) { try { d.addImage(doc.signature, "PNG", W - M - 30 * k, qy - 2 * k, 30 * k, 10 * k); } catch { /* signature illisible */ } }
  d.setFont(F, "bold"); d.setFontSize(7.8); d.setTextColor(...NAVY); d.text(titleName(doc.name) || "", W - M, qy + 11 * k, { align: "right" });
  d.setFont(F, "normal"); d.setFontSize(6.3); d.setTextColor(...GREY);
  const t = new Date(rx.signed_at || rx.created_at || Date.now());
  d.text(draft ? "Signature apposée à la validation" : `Signé électroniquement le ${pad(t.getDate())}/${pad(t.getMonth() + 1)}/${t.getFullYear()} à ${t.getHours()} h ${pad(t.getMinutes())}`, W - M, qy + 14 * k, { align: "right" });
  const pages = d.getNumberOfPages();
  for (let p = 1; p <= pages; p += 1) {
    d.setPage(p);
    d.setFont(F, "normal"); d.setFontSize(5.8); d.setTextColor(...PALE);
    d.text([titleName(rx.patient_name), rx.code].filter(Boolean).join(", "), M, H - 5 * k);
    d.text(`Page ${p} sur ${pages}`, W - M, H - 5 * k, { align: "right" });
    if (draft || rx.status === "CANCELLED") {
      d.saveGraphicsState(); d.setGState(new d.GState({ opacity: draft ? 0.06 : 0.25 }));
      d.setFont(F, "bold"); d.setFontSize(54 * k); d.setTextColor(...(draft ? NAVY : [200, 60, 60]));
      d.text(draft ? "BROUILLON" : "ANNULÉE", W / 2, H / 2 + 10 * k, { align: "center", angle: 30 });
      d.restoreGraphicsState();
    }
  }
  return d;
};

if (process.env.NODE_ENV !== "production" && typeof window !== "undefined") window.__buildRxPdf = buildPrescriptionPDF;

export const downloadPrescriptionPDF = async (rx, format = "a5") => {
  const d = await buildPrescriptionPDF(rx, format);
  saveDoc(d, `Ordonnance_${(rx.patient_name || "patient").replace(/\s+/g, "_")}_${(rx.created_at || "").slice(0, 10)}_${format.toUpperCase()}.pdf`);
};
