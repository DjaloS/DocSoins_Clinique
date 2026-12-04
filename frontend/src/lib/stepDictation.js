// Dictée par étape : le texte reconnu est rangé dans les champs de l'étape.
const low = (t) => ` ${(t || "").toLowerCase().replace(/virgule/g, ",").replace(/\s+/g, " ")} `;
const dec = (a, b) => (b !== undefined && b !== "" ? `${a},${b}` : a);

// « tension 14 9, température 37 1, pouls 78 » : chaque constante dans son champ.
export const parseVitals = (text) => {
  const t = low(text);
  const out = {};
  const m = (re) => t.match(re);
  let r;
  if ((r = m(/tension\s*(?:art[ée]rielle)?\s*(?:de\s*)?(\d{1,3})\s*(?:\/|sur|,|\s)\s*(\d{1,3})/))) out.tension = `${r[1]}/${r[2]}`;
  if ((r = m(/temp[ée]rature\s*(?:de\s*)?(\d{2})(?:\s*[,.]\s*|\s+)?(\d)?\b/))) out.temperature = dec(r[1], r[2]);
  if ((r = m(/(?:pouls|fr[ée]quence cardiaque)\s*(?:de\s*|à\s*)?(\d{2,3})/))) out.pouls = r[1];
  if ((r = m(/poids\s*(?:de\s*)?(\d{1,3})(?:\s*[,.]\s*(\d))?/))) out.poids = dec(r[1], r[2]);
  if ((r = m(/taille\s*(?:de\s*)?(?:1\s*(?:m|mètre)\s*(\d{2})|(\d{2,3}))/))) out.taille = r[1] ? `1${r[1]}` : r[2];
  if ((r = m(/(?:saturation|spo2|sat)\s*(?:de\s*|à\s*)?(\d{2,3})/))) out.spo2 = r[1];
  if ((r = m(/glyc[ée]mie\s*(?:de\s*|à\s*)?(\d)(?:\s*[,.]\s*|\s+)?(\d{1,2})?/))) out.glycemie = dec(r[1], r[2]);
  return out;
};

const add = (prev, t) => (prev ? `${prev.trimEnd()} ${t}` : t);
const cap = (t) => (t ? t[0].toUpperCase() + t.slice(1) : t);

// Motif et notes : « motif … examen … » ; sans mot-clé, le motif d'abord puis les notes.
export const parseMotif = (text, form) => {
  const t = text.trim();
  const i = t.search(/\b(examen|notes?|à l'examen)\b/i);
  const motif = (i > 0 ? t.slice(0, i) : t).replace(/^motif\s*:?\s*/i, "").trim();
  const note = i > 0 ? t.slice(i).replace(/^(notes?|examen)\s*:?\s*/i, "").trim() : "";
  if (i > 0) return { motif: add(form.motif, cap(motif)), note: add(form.note, cap(note)) };
  return form.motif ? { note: add(form.note, cap(t)) } : { motif: cap(motif) };
};

export const parseDiagnosis = (text, form) => ({ diagnosis: add(form.diagnosis, cap(text.trim().replace(/^diagnostic\s*:?\s*/i, ""))) });

// Résumé : « antécédents … traitement … allergie … ».
export const parseSummary = (text, rec) => {
  const out = {};
  const parts = text.split(/(?=\b(?:ant[ée]c[ée]dents?|traitements?|allergies?|groupe sanguin)\b)/i);
  parts.forEach((p) => {
    const v = p.replace(/^\S+\s*(?:en cours\s*)?(?:sanguin\s*)?:?\s*/i, "").replace(/[.,;]\s*$/, "").trim();
    if (!v) return;
    if (/^ant[ée]c/i.test(p)) out.antecedents = add(rec.antecedents, cap(v));
    else if (/^traitement/i.test(p)) out.treatments = add(rec.treatments, cap(v));
    else if (/^allergie/i.test(p)) { out.allergies = [...(rec.allergies || []), ...v.split(/,| et /).map((x) => cap(x.trim())).filter(Boolean)]; out.no_known_allergy = false; }
  });
  return out;
};

// Contrôle : « dans un mois », « dans deux semaines », « pas de contrôle ».
const NUM = { un: 1, une: 1, deux: 2, trois: 3, sept: 7, quinze: 15 };
export const parseControl = (text) => {
  const t = low(text);
  if (/pas de contr[ôo]le|aucun contr[ôo]le/.test(t)) return 0;
  const r = t.match(/(\d+|un|une|deux|trois|sept|quinze)\s*(jours?|semaines?|mois)/);
  if (!r) return null;
  const n = Number(r[1]) || NUM[r[1]];
  return /mois/.test(r[2]) ? n * 30 : /semaine/.test(r[2]) ? n * 7 : n;
};
