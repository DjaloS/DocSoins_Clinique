// Les 7 états du parcours clinique, identiques partout (secrétariat, infirmier, médecin, Agenda).
export const CSTATES = {
  confirme: ["Confirmé", "bg-[#E8EEF9] text-[#1A52B8]"],
  accueil: ["À l'accueil", "bg-[#F4F6F9] text-[#4E6178] border border-[#DCE4EE]"],
  infirmier: ["Chez l'infirmier", "bg-[#E3E8EE] text-[#34465B]"],
  pret: ["Prêt pour le médecin", "bg-[#E3F5EA] text-[#17683A]"],
  consult: ["Consultation en cours", "bg-[#E8EEF9] text-[#1A52B8]"],
  services: ["En attente des services", "bg-[#F1ECFB] text-[#5B3FA8]"],
  retour: ["Retour des services", "bg-[#E3F5EA] text-[#17683A]"],
  termine: ["Terminé", "bg-[#EEF2F6] text-[#4E6178]"],
  regroupe: ["Regroupé", "bg-[#EEF2F6] text-[#4E6178]"],
};

export const visitKey = (v, nursing = true) => {
  const s = v?.status || "a_venir";
  if (s === "a_venir") return "confirme";
  if (s === "arrive") return !nursing ? "pret" : v.sent_to_nurse_at ? "infirmier" : "accueil";
  if (s === "prepare") return "pret";
  if (s === "retour_medecin") return "retour";
  if (s === "services_en_cours") return "services";
  return ["termine", "parti", "parti_avant_la_fin"].includes(s) ? "termine" : "consult";
};

export const stateLabel = (key, sentAt, now = Date.now()) => {
  const l = (CSTATES[key] || CSTATES.confirme)[0];
  if (key !== "infirmier" || !sentAt) return l;
  return `${l} depuis ${Math.max(0, Math.round((now - new Date(sentAt)) / 60000))} min`;
};
