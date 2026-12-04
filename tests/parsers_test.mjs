import { parseVitals, parseMotif, parseDiagnosis, parseSummary, parseControl } from "/tmp/stepDictation.mjs";
const cases = [
  ["vitals main", parseVitals("tension 14 9, température 37 1, pouls 78")],
  ["vitals sur", parseVitals("Tension 140 sur 90 température 38,5 pouls 100 poids 72 virgule 5 taille 1 mètre 75 saturation 97 glycémie 1 2")],
  ["vitals none", parseVitals("bonjour docteur")],
  ["vitals temp only", parseVitals("température 37")],
  ["motif kw", parseMotif("fièvre depuis trois jours examen gorge rouge", { motif: "", note: "" })],
  ["motif plain", parseMotif("motif : toux", { motif: "", note: "" })],
  ["motif existing", parseMotif("ventre souple", { motif: "Toux", note: "" })],
  ["diag", parseDiagnosis("diagnostic paludisme simple", { diagnosis: "" })],
  ["summary", parseSummary("antécédents hypertension, traitement en cours amlodipine, allergie pénicilline et aspirine", { antecedents: "", treatments: "", allergies: [] })],
  ["ctl 1 mois", parseControl("contrôle dans un mois")],
  ["ctl 2 sem", parseControl("dans deux semaines")],
  ["ctl 7j", parseControl("dans 7 jours")],
  ["ctl 3 mois", parseControl("trois mois")],
  ["ctl none", parseControl("pas de contrôle")],
  ["ctl unk", parseControl("bientôt")],
];
for (const [n, r] of cases) console.log(n, "=>", JSON.stringify(r));
