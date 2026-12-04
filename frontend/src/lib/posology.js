import { norm } from "@/lib/drugCatalog";

export const SLOTS = [
  { k: "morning", label: "Matin" },
  { k: "noon", label: "Midi" },
  { k: "evening", label: "Soir" },
  { k: "bedtime", label: "Coucher" },
];
export const MEALS = { avant: "avant le repas", pendant: "pendant le repas", apres: "après le repas" };
export const UNITS = ["comprimé", "gélule", "sachet", "cuillère", "ml", "goutte", "suppositoire", "ampoule", "injection", "UI", "application", "bouffée"];
export const FORMS = [["comprimé", "Comprimé"], ["gélule", "Gélule"], ["suppositoire", "Suppositoire"], ["sachet", "Sachet"], ["sirop", "Sirop"]];
export const ROUTES = ["orale", "sublinguale", "cutanée", "oculaire", "auriculaire", "nasale", "rectale", "vaginale", "inhalée", "injectable IM", "injectable IV", "injectable SC", "autre"];
export const POSO_SHORTCUTS = [["1-0-0", [1, 0, 0, 0]], ["0-0-1", [0, 0, 1, 0]], ["1-0-1", [1, 0, 1, 0]], ["1-1-1", [1, 1, 1, 0]], ["2-0-2", [2, 0, 2, 0]]];
export const DURATION_SHORTCUTS = [3, 5, 7, 10, 14, 30];

export const emptyLine = () => ({
  name: "", drug_id: null, off_catalog: false, dci: "", form: "", strength: "", route: "", unit: "comprimé",
  intakes: { morning: 0, noon: 0, evening: 0, bedtime: 0 }, meal: "", duration_days: null, quantity: null,
  quantity_edited: false, non_substitutable: false, dosage: "", duration: "", instructions: "",
  presentation: "", box_size: null, boxes: null, boxes_edited: false,
});

export const perDay = (it) => SLOTS.reduce((s, { k }) => s + (Number(it.intakes?.[k]) || 0), 0);

export const autoQuantity = (it) => {
  const n = perDay(it) * (Number(it.duration_days) || 0);
  return n ? Math.ceil(n) : null;
};

// Conditionnement selon la forme (présentation BDPM) : boîte, sachets en boîte, ampoule, flacon ou tube.
export const packKind = (it = {}) => {
  const u = norm(it.unit), t = norm(`${it.presentation || ""} ${it.form || ""} ${it.route || ""}`);
  if (u === "sirop") return "flacon";
  if (["comprime", "gelule", "suppositoire"].includes(u) && !/inject/.test(t)) return "boite";
  if (/stylo/.test(t)) return "stylo";
  if (/cartouche/.test(t)) return "cartouche";
  if (u === "ampoule" || /ampoule/.test(t)) return "ampoule";
  if (/inject/.test(t)) return "flacon";
  if (u === "sachet" || /sachet/.test(t)) return "sachet";
  if (/pommade|creme|gel |gel$|tube/.test(t) || (u === "application" && /cutane/.test(t))) return "tube";
  if (/sirop|buvable|suspension|flacon/.test(t) || ["cuillere", "ml"].includes(u)) return "flacon";
  return "boite";
};
const PACK = { boite: "boîte", sachet: "boîte", ampoule: "ampoule", flacon: "flacon", tube: "tube", stylo: "stylo", cartouche: "cartouche" };
const toNum = (s) => parseFloat(String(s).replace(/\s/g, "").replace(",", "."));
export const mlIn = (s) => { const m = /(\d+(?:[.,]\d+)?)\s*ml\b/i.exec(s || ""); return m ? toNum(m[1]) : null; };
const unitsPerMl = (s) => { const m = /(\d+(?:\s\d{3})*)\s*(?:UI|unit[eé]s|U)\s*\/\s*ml/i.exec(s || ""); return m ? toNum(m[1]) : null; };
const isInjectable = (it) => /inject/.test(norm(`${it.form} ${it.route} ${it.presentation}`));
export const packName = (it, n = 1) => `${PACK[packKind(it)]}${n > 1 ? "s" : ""}`;

export const autoBoxes = (it) => {
  const q = it.quantity ?? autoQuantity(it);
  const k = packKind(it);
  if (k === "stylo" || k === "cartouche" || (k === "flacon" && isInjectable(it) && it.unit === "UI")) {
    // Unités totales ÷ unités par stylo (concentration U/ml × volume du stylo).
    const per = (unitsPerMl(`${it.strength} ${it.name}`) || 0) * (mlIn(it.presentation) || 0);
    return q && it.unit === "UI" && per ? Math.ceil(q / per) : null;
  }
  if (k === "ampoule" || (k === "flacon" && isInjectable(it))) return q || null;
  if (k === "flacon" && it.unit === "sirop") return perDay(it) || it.dosage ? 1 : null;
  if (k === "flacon") {
    // Volume total (ml × prises × jours) ÷ volume du flacon.
    const vol = mlIn(it.presentation);
    return q && it.unit === "ml" && vol ? Math.ceil(q / vol) : null;
  }
  if (q && it.box_size) return Math.ceil(q / it.box_size);
  return k === "tube" && perDay(it) ? 1 : null;
};
// Calcul impossible : le médecin doit saisir lui-même la quantité.
export const needsQty = (it) => !!it.name && !it.boxes && ["flacon", "stylo", "cartouche"].includes(packKind(it));
export const boxesLabel = (n, it = {}) => `${n} ${packName(it, n)}${packKind(it) === "sachet" && it.box_size ? ` de ${it.box_size} sachets` : ""}`;

const fmt = (n) => String(n).replace(".", ",");

// Quantité affichée à l'écran et sur l'ordonnance : « 2 boîtes (21 comprimés) » ; sirop : seulement les flacons.
export const qtyLabel = (it) => {
  const need = it.quantity ?? autoQuantity(it);
  const units = need && it.unit !== "sirop" ? `${fmt(need)} ${unitLabel(it.unit, need)}` : "";
  if (it.boxes) return boxesLabel(it.boxes, it);
  return units;
};

export const needHint = (it) => {
  const need = it.quantity ?? autoQuantity(it);
  if (!it.boxes || !need || !it.box_size || packKind(it) !== "boite") return "";
  return `${fmt(need)} ${unitLabel(it.unit, need)} nécessaires, boîte de ${it.box_size}`;
};

const SLOT_ALL = { morning: "matin", noon: "midi", evening: "soir", bedtime: "au coucher" };
const SLOT_ONE = { morning: "le matin", noon: "à midi", evening: "le soir", bedtime: "au coucher" };
const joinFr = (a) => (a.length > 1 ? `${a.slice(0, -1).join(", ")} et ${a[a.length - 1]}` : a[0] || "");
const cap = (t) => (t ? `${t[0].toUpperCase()}${t.slice(1)}` : "");

// Posologie en phrase claire : « 1 comprimé matin, midi et soir pendant 3 jours. 1 boîte (9 comprimés). »
export const rxPhrase = (it) => {
  const on = it.intakes ? SLOTS.filter(({ k }) => Number(it.intakes[k]) > 0) : [];
  const vals = on.map(({ k }) => Number(it.intakes[k]));
  const u = (n) => unitLabel(it.unit === "sirop" ? "" : it.unit, n);
  const dose = !on.length ? it.dosage || ""
    : vals.every((v) => v === vals[0]) ? `${fmt(vals[0])} ${u(vals[0])} ${joinFr(on.map(({ k }) => SLOT_ALL[k]))}`.replace(/\s+/g, " ")
      : joinFr(on.map(({ k }) => `${fmt(it.intakes[k])} ${u(it.intakes[k])} ${SLOT_ONE[k]}`.replace(/\s+/g, " ")));
  const main = [dose, MEALS[it.meal], it.duration_days && `pendant ${it.duration_days} jour${it.duration_days > 1 ? "s" : ""}`].filter(Boolean).join(" ");
  const q = qtyLabel(it);
  return [main && `${cap(main)}.`, q && `${cap(q)}.`].filter(Boolean).join(" ");
};

// Ligne compacte : « Paracétamol 500 mg · comprimé · 1-0-1 · après le repas · 5 jours · 10 comprimés ».
export const lineSummary = (it) => {
  const norm2 = (t) => String(t || "").toLowerCase().replace(/\s+/g, "");
  const n = perDay(it);
  const scheme = n ? SLOTS.slice(0, it.intakes?.bedtime ? 4 : 3).map(({ k }) => fmt(Number(it.intakes[k]) || 0)).join("-") : it.dosage;
  return [[it.name, it.strength && !norm2(it.name).includes(norm2(it.strength)) ? it.strength : ""].filter(Boolean).join(" "), it.unit, scheme,
    n && it.dosage ? it.dosage : "", MEALS[it.meal], it.duration_days && `${it.duration_days} jour${it.duration_days > 1 ? "s" : ""}`,
    it.boxes ? boxesLabel(it.boxes, it) : it.quantity && `${it.quantity} ${unitLabel(it.unit, it.quantity)}`].filter(Boolean).join(" · ");
};

export const unitLabel = (unit, n) => (!unit ? "" : n > 1 && !/[sx]$/.test(unit) && !["ml", "UI"].includes(unit) ? `${unit}s` : unit);

export const posologyText = (it) => {
  if (!it.intakes || !perDay(it)) return [it.dosage, it.duration && `pendant ${it.duration}`].filter(Boolean).join(", ");
  const parts = SLOTS.filter(({ k }) => it.intakes[k]).map(({ k, label }) => `${fmt(it.intakes[k])} ${label.toLowerCase()}`);
  return [
    `${parts.join(", ")} (${it.unit || "unité"})`,
    MEALS[it.meal],
    it.duration_days && `pendant ${it.duration_days} jour${it.duration_days > 1 ? "s" : ""}`,
  ].filter(Boolean).join(", ");
};

const WORDS = { un: 1, une: 1, deux: 2, trois: 3, quatre: 4, cinq: 5, six: 6, sept: 7, huit: 8, neuf: 9, dix: 10, quinze: 15, vingt: 20, trente: 30, demi: 0.5 };
const num = (w) => (w in WORDS ? WORDS[w] : Number(w.replace(",", ".")));
const NUM = "(\\d+(?:[.,]\\d+)?|un|une|deux|trois|quatre|cinq|six|sept|huit|neuf|dix|quinze|vingt|trente|demi)";

// Lecture d'une dictée de posologie : remplit uniquement prises, moment, durée et unité. Jamais de médicament.
export function parseDictation(raw) {
  const t = norm(raw);
  const out = {};
  const unit = UNITS.find((u) => t.includes(norm(u)));
  if (unit) out.unit = unit;
  const base = t.match(new RegExp(`${NUM}\\s+(?:${UNITS.map(norm).join("|")})`));
  const dflt = base ? num(base[1]) : 1;
  const intakes = { morning: 0, noon: 0, evening: 0, bedtime: 0 };
  const keys = { matin: "morning", midi: "noon", soir: "evening", coucher: "bedtime", nuit: "bedtime" };
  let found = false;
  Object.entries(keys).forEach(([w, k]) => {
    if (!new RegExp(`\\b${w}\\b`).test(t)) return;
    const before = t.match(new RegExp(`${NUM}\\s+(?:le |au )?${w}\\b`));
    intakes[k] = before ? num(before[1]) : dflt;
    found = true;
  });
  const times = t.match(new RegExp(`${NUM}\\s+fois(?:\\s+par\\s+jour)?`));
  if (!found && times) {
    const n = num(times[1]);
    const order = n >= 4 ? ["morning", "noon", "evening", "bedtime"] : n === 3 ? ["morning", "noon", "evening"] : n === 2 ? ["morning", "evening"] : ["morning"];
    order.forEach((k) => { intakes[k] = dflt; });
    found = true;
  }
  if (found) out.intakes = intakes;
  const dur = t.match(new RegExp(`(?:pendant|durant|sur)\\s+${NUM}\\s+(jour|jours|semaine|semaines|mois)`))
    || t.match(new RegExp(`(?:^|\\s)${NUM}\\s+(jours|semaines|semaine|mois)\\b`));
  if (dur) out.duration_days = Math.round(num(dur[1]) * (dur[2].startsWith("semaine") ? 7 : dur[2] === "mois" ? 30 : 1));
  if (/avant (le |les )?repas/.test(t)) out.meal = "avant";
  else if (/(pendant|au cours du|au milieu du) (le |les )?repas/.test(t)) out.meal = "pendant";
  else if (/apres (le |les )?repas/.test(t)) out.meal = "apres";
  return out;
}

export const ageYears = (birth) => {
  if (!birth) return null;
  const b = new Date(birth); const n = new Date();
  if (Number.isNaN(b.getTime())) return null;
  let a = n.getFullYear() - b.getFullYear();
  if (n < new Date(n.getFullYear(), b.getMonth(), b.getDate())) a -= 1;
  return a;
};

export const weightKg = (record) => {
  const w = parseFloat(String(record?.vitals?.poids || "").replace(",", "."));
  return Number.isFinite(w) && w > 0 ? w : null;
};

const strengthMg = (s) => {
  const m = norm(s).match(/(\d+(?:\s\d+)?)\s*(mg|g)\b/);
  if (!m) return null;
  const v = Number(m[1].replace(" ", "."));
  return m[2] === "g" ? v * 1000 : v;
};

// Information pédiatrique : jamais imposée, uniquement si la base fournit une dose de référence par kilo.
export function pediatricInfo(it, ref, weight) {
  if (!ref?.ref_mg_kg_day || !weight) return null;
  const refDay = Math.round(ref.ref_mg_kg_day * weight);
  const mg = strengthMg(it.strength);
  const day = mg && ["comprimé", "gélule", "sachet", "suppositoire"].includes(it.unit) ? Math.round(perDay(it) * mg) : null;
  const gap = day ? Math.round(((day - refDay) / refDay) * 100) : null;
  return { refDay, day, gap, ref: ref.ref_mg_kg_day, source: ref.source };
}

// Alertes non bloquantes : allergies, doublons, grossesse, allaitement (données du dossier uniquement).
export function computeAlerts(items, record) {
  const alerts = [];
  const lines = items.filter((i) => i.name);
  (record?.allergies || []).forEach((a) => {
    const na = norm(a);
    if (na.length < 3) return;
    lines.forEach((it) => {
      const hay = norm(`${it.name} ${it.dci}`);
      if (hay.includes(na) || (it.dci && na.includes(norm(it.dci)))) {
        alerts.push({ id: `allergy:${na}:${norm(it.name)}`, type: "allergy", message: `Allergie connue « ${a} » : ${it.name}` });
      }
    });
  });
  const seen = {};
  lines.forEach((it) => {
    const k = norm(it.dci || it.name);
    if (seen[k]) alerts.push({ id: `dup:${k}`, type: "duplicate", message: `${it.dci || it.name} est prescrit plusieurs fois` });
    seen[k] = true;
  });
  if (record?.pregnant) {
    alerts.push({ id: "pregnancy", type: "pregnancy", message: `Patiente enceinte${record.due_date ? ` (terme prévu le ${record.due_date.split("-").reverse().join("/")})` : ""} : vérifiez la compatibilité de chaque médicament.` });
  }
  if (record?.breastfeeding) {
    alerts.push({ id: "breastfeeding", type: "breastfeeding", message: "Patiente qui allaite : vérifiez la compatibilité de chaque médicament avec l'allaitement." });
  }
  return [...new Map(alerts.map((a) => [a.id, a])).values()];
}

export const RX_STATUS = {
  ISSUED: { label: "Émise", cls: "bg-[#E8EEF9] text-[#0B3A5C]" },
  DISPENSED: { label: "Délivrée", cls: "bg-[#E8EEF9] text-[#0B3A5C]" },
  PARTIAL: { label: "Partiellement délivrée", cls: "bg-[#F2A516] text-[#0B3A5C]" },
  CANCELLED: { label: "Annulée", cls: "bg-[#FDECEA] text-[#B42318]" },
  REPLACED: { label: "Remplacée", cls: "bg-[#EEF1F4] text-[#5B6B7A]" },
};
