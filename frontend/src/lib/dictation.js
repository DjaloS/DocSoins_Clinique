import { norm } from "@/lib/drugCatalog";
import { parseDictation, SLOTS, MEALS, autoQuantity, autoBoxes, boxesLabel } from "@/lib/posology";

const KNOWN = /(matin|midi|soir|coucher|nuit|fois|jour|semaine|mois|repas|comprime|gelule|sachet|cuillere|goutte|ampoule|suppositoire|\bml\b|gramme|\bmg\b|\bg\b)/;
const NUMW = "(\\d+(?:[.,]\\d+)?|un|une|deux|trois|quatre|cinq|six|sept|huit|neuf|dix|demi)";
const WORDS = { un: 1, une: 1, deux: 2, trois: 3, quatre: 4, cinq: 5, six: 6, sept: 7, huit: 8, neuf: 9, dix: 10, demi: 0.5 };
const toNum = (w) => (w in WORDS ? WORDS[w] : Number(w.replace(",", ".")));
const cap = (s) => (s ? s[0].toUpperCase() + s.slice(1) : s);

const findDrug = (t, catalog) => {
  let best = null;
  (catalog || []).forEach((d) => {
    [d.brand, d.dci].filter(Boolean).forEach((n) => {
      const k = norm(n);
      if (k.length > 3 && t.includes(k) && (!best || k.length > best.k.length)) best = { d, k };
    });
  });
  return best?.d || null;
};

export const intakesLabel = (it) => {
  const on = SLOTS.filter(({ k }) => Number(it?.[k]));
  return on.length ? `${on.length} fois : ${on.map(({ label }) => label.toLowerCase()).join(", ")}` : "";
};

// Lecture d'une dictée complète : médicament, prises, durée, moment ; le reste va dans les consignes.
export function understand(raw, catalog, line = {}) {
  const t = norm(raw);
  const patch = { ...parseDictation(raw) };
  const drug = findDrug(t, catalog);
  const st = t.match(new RegExp(`${NUMW}\\s*(mg|g|gramme|grammes|ml)\\b`));
  const strength = st ? `${String(toNum(st[1])).replace(".", ",")} ${st[2].startsWith("gramme") ? "g" : st[2]}` : "";
  if (!line.name) {
    if (drug) Object.assign(patch, { name: `${drug.brand || cap(drug.dci)}${strength && !norm(drug.strength || "").includes(norm(strength)) ? ` ${strength}` : drug.strength ? ` ${drug.strength}` : ""}`, drug_id: drug.id, dci: drug.dci, form: drug.form, strength: drug.strength || strength, route: drug.route || "", presentation: drug.presentation || "", box_size: drug.box_size || null, off_catalog: false });
    else {
      const head = raw.split(/,|\d|\b(?:un|une|deux|trois)\b/i)[0].trim();
      if (head && !KNOWN.test(norm(head))) patch.name = [cap(head), strength].filter(Boolean).join(" ");
      if (patch.name) patch.off_catalog = true;
    }
  }
  const segs = raw.split(/[,;.]|\bet\b/i).map((s) => s.trim()).filter(Boolean);
  const unknown = segs.filter((s, i) => !KNOWN.test(norm(s)) && !(i === 0 && patch.name && norm(patch.name).includes(norm(s).split(" ")[0])));
  if (unknown.length) patch.instructions = [line.instructions, ...unknown].filter(Boolean).join(" ; ");
  const merged = { ...line, ...patch, intakes: patch.intakes || line.intakes };
  const qty = autoQuantity(merged);
  const bx = autoBoxes({ ...merged, quantity: qty });
  if (qty && bx) patch.boxes = bx;
  const fields = [
    ["name", "Médicament", patch.name ? [patch.name, patch.form].filter(Boolean).join(" · ") : ""],
    ["intakes", "Prises par jour", patch.intakes ? intakesLabel(patch.intakes) : ""],
    ["duration_days", "Durée", patch.duration_days ? `${patch.duration_days} jours` : ""],
    ["meal", "Quand", patch.meal ? MEALS[patch.meal].replace(/^./, (c) => c.toUpperCase()) : ""],
    ["boxes", "Quantité", patch.boxes ? `${boxesLabel(patch.boxes, merged)} (calculée)` : ""],
  ].filter(([, , v]) => v).map(([key, label, value]) => ({ key, label, value }));
  return { patch, fields, unknown };
}
