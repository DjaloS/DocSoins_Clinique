import { fmtDateTime } from "@/lib/clinic";

export const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

// Impression propre : uniquement le document, sans menu ni bouton.
export const printHtml = (title, body) => {
  const w = window.open("", "_blank", "width=760,height=900");
  if (!w) return false;
  w.document.write(`<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>${esc(title)}</title><style>
    @page{margin:16mm}body{font-family:Poppins,Arial,sans-serif;color:#0B3A5C;margin:0;font-size:13px}h1{font-size:18px;margin:0 0 2px}
    h2{font-size:15px;margin:18px 0 8px}table{width:100%;border-collapse:collapse}th,td{border-bottom:1px solid #C4D2E4;padding:6px;text-align:left;vertical-align:top}
    th{font-size:12px;color:#34506B}.muted{color:#34506B}.foot{margin-top:24px;font-size:12px}</style></head><body>${body}
    <script>window.onload=function(){window.print();}</script></body></html>`);
  w.document.close();
  return true;
};

const head = (t) => `<h1>${esc(t.clinic_name)}</h1><p class="muted">${esc(t.clinic_address)}</p><p>Patient : <b>${esc(t.patient_name)}</b> · N° ${esc(t.tracking_number)}</p>`;

export const printLabResult = (t) => printHtml(`Résultats ${t.tracking_number}`, `${head(t)}${t.external ? "<p>Ordonnance externe</p>" : ""}
  <h2>Résultats d'analyses · version ${t.version}</h2><table><tr><th>Analyse</th><th>Résultat</th><th>Unité</th><th>Référence</th><th>Repère</th></tr>
  ${t.rows.map((r) => `<tr><td>${esc(r.analyte)}</td><td><b>${esc(r.value)}</b></td><td>${esc(r.unit)}</td><td>${esc([r.ref_low, r.ref_high].filter(Boolean).join(" à "))}</td><td>${r.critical ? "<b>Valeur critique</b>" : r.flag === "haut" ? "Haut" : r.flag === "bas" ? "Bas" : ""}</td></tr>`).join("")}</table>
  <p class="foot">Validé par ${esc(t.visa_name)} le ${esc(fmtDateTime(t.visa_at))}</p>`);

export const printDispensing = (clinic, r) => printHtml(`Bon de délivrance ${r.tracking_number}`, `${head({ ...clinic, ...r })}
  <h2>Bon de délivrance${r.prescription_code ? ` · ordonnance ${esc(r.prescription_code)}` : ""}</h2><table><tr><th>Produit</th><th>Prescrit</th><th>Délivré</th><th>Reste</th><th>État</th></tr>
  ${r.lines.map((l) => `<tr><td>${esc(l.precision || l.name)}${l.equivalent_of ? `<br><span class="muted">équivalent de ${esc(l.equivalent_of)}</span>` : ""}</td><td>${l.prescribed}</td><td>${l.delivered}</td><td>${l.remaining}</td><td>${esc(l.state_label)}${l.reason ? ` (${esc(l.reason)})` : ""}</td></tr>`).join("")}</table>
  <p class="foot">${r.visa_name ? `Visa : ${esc(r.visa_name)} le ${esc(fmtDateTime(r.visa_at))}` : ""}</p>`);
