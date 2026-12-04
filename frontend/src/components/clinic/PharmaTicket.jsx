import { useRef } from "react";
import { fmtDateTime } from "@/lib/clinic";
import { Btn } from "@/components/clinic/ClinicUi";
import { who } from "@/components/clinic/LabSheet";

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const MOMENTS = [["morning", "matin"], ["noon", "midi"], ["evening", "soir"], ["bedtime", "coucher"]];
const intake = (t) => MOMENTS.filter(([k]) => t?.[k] > 0).map(([k, l]) => `${t[k]} ${l}`).join(", ");
const bx = (n) => `${n} boîte${n > 1 ? "s" : ""}`;

// Ligne du ticket : médicament remis (ou équivalent), quantité, posologie ; jamais de prix.
const item = (l, pos) => {
  const name = l.state === "substitue" ? `${esc(l.equivalent)}<small>à la place de ${esc(l.name)}</small>` : esc(l.name);
  const qty = l.state === "indisponible" ? "Non remis : à vous procurer ailleurs" : `${bx(l.delivered)} remise${l.delivered > 1 ? "s" : ""} sur ${l.prescribed}${l.remaining > 0 ? ` · reste ${bx(l.remaining)} à retirer` : ""}`;
  return `<li class="${l.state === "indisponible" ? "no" : ""}"><b>${name}</b><span>${qty}</span>${pos ? `<span class="pos">${esc(pos)}</span>` : ""}</li>`;
};

export const ticketHtml = (r) => {
  const c = r.rx?.clinic || {};
  const pos = Object.fromEntries((r.rx?.items || []).map((i) => [i.name, [i.dosage || intake(i.intakes), i.duration || (i.duration_days ? `${i.duration_days} jours` : ""), i.instructions].filter(Boolean).join(" · ")]));
  const shown = r.lines.filter((l) => l.delivered > 0 || l.state === "indisponible" || l.state === "substitue");
  return `<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>Ticket de délivrance</title><style>
  @page{size:80mm auto;margin:4mm} *{box-sizing:border-box} body{font-family:Arial,sans-serif;color:#0B3A5C;width:72mm;margin:0 auto;font-size:11.5px;line-height:1.35}
  h1{font-size:14px;margin:0} .c{text-align:center} .m{color:#4E6178;font-size:10.5px} hr{border:0;border-top:1px dashed #8BA0B8;margin:6px 0}
  ul{list-style:none;padding:0;margin:0} li{padding:4px 0;border-bottom:1px dotted #C4D2E4} li b{display:block} li small{display:block;font-weight:normal;color:#4E6178}
  li span{display:block} .pos{color:#1A52B8} .no b,.no span{color:#B42318}</style></head><body>
  <div class="c"><h1>${esc(c.name || "Pharmacie de la clinique")}</h1><div class="m">${esc([c.district || c.address, c.city].filter(Boolean).join(", "))}</div><b>Ticket de délivrance</b></div><hr>
  <div><b>${esc(r.patient_name)}</b></div><div class="m">${esc(who(r))}</div>
  <div class="m">Ordonnance ${esc(r.prescription_code || "")}${r.rx?.doctor?.name ? ` · Dr ${esc(r.rx.doctor.name.replace(/^Dr\.?\s*/i, ""))}` : ""}</div><hr>
  <ul>${shown.map((l) => item(l, pos[l.name])).join("")}</ul><hr>
  <div class="m">${r.visa_name ? `Délivré par ${esc(r.visa_name)} · ${esc(fmtDateTime(r.visa_at))}` : `Édité le ${esc(fmtDateTime(new Date().toISOString()))}`}</div>
  <div class="m c">Suivez la posologie de votre médecin. En cas de doute, demandez à la pharmacie.</div>
  <script>window.onload=function(){window.focus();window.print();}</script></body></html>`;
};

// Bouton « Imprimer le ticket patient » : récapitulatif des médicaments remis, sans aucun prix ni diagnostic.
export const PharmaTicket = ({ r }) => {
  const frame = useRef(null);
  if (!r.lines.some((l) => l.delivered > 0 || l.state === "substitue")) return null;
  const print = () => { const f = frame.current; f.srcdoc = ticketHtml(r); };
  return <><iframe ref={frame} title="Ticket patient" className="hidden" data-testid="pharma-ticket-frame" />
    <Btn kind="ghost" onClick={print} data-testid="pharma-ticket-print">Imprimer le ticket patient</Btn></>;
};
