import api from "@/lib/api";
import { norm } from "@/lib/drugCatalog";

const KEY = "docsoins_drug_families";
let cache = null;

// Familles thérapeutiques du référentiel (gardées sur l'appareil pour le hors connexion).
export const loadFamilies = async () => {
  if (cache) return cache;
  cache = JSON.parse(localStorage.getItem(KEY) || "[]");
  try { const { data } = await api.get("/drugs/families"); cache = data.items; localStorage.setItem(KEY, JSON.stringify(cache)); } catch { /* cache */ }
  return cache;
};

const memberOf = (families, text) => {
  const t = norm(text);
  const words = t.split(" ");
  return families.find((f) => f.members.some((m) => (["cef", "ceph"].includes(m) ? words.some((w) => w.startsWith(m)) : t.includes(m))));
};

// Famille du médicament : celle de la base (drug_id), sinon celle de sa DCI dans le référentiel.
export const drugFamily = (line, byId, families) => {
  const ref = line.drug_id && byId[line.drug_id];
  if (ref?.family) return families.find((f) => f.key === ref.family) || null;
  return memberOf(families, line.dci || line.name);
};

// Famille visée par une allergie notée au dossier (« pénicilline », « amoxicilline », « AINS »…).
const allergyFamily = (allergy, families) => {
  const a = norm(allergy);
  return families.find((f) => f.allergy_terms.some((t) => a === t || a.split(" ").includes(t) || a.includes(t))) || memberOf(families, allergy);
};

export const allergyRisk = (line, allergies, byId, families) => {
  const fam = drugFamily(line, byId, families);
  if (!fam) return null;
  const hit = (allergies || []).find((a) => allergyFamily(a, families)?.key === fam.key);
  return hit ? { allergy: hit, family: fam } : null;
};
