import { useEffect, useState } from "react";
import api from "@/lib/api";

// État de l'assistant de rédaction du médecin (interrupteurs + quota), contrôlé côté serveur.
let cache = null;
const listeners = new Set();

export const refreshAiStatus = async () => {
  try { cache = (await api.get("/ai/me")).data; } catch { cache = { available: false }; }
  listeners.forEach((fn) => fn(cache));
  return cache;
};

export function useAiStatus() {
  const [st, setSt] = useState(cache);
  useEffect(() => {
    listeners.add(setSt);
    if (!cache) refreshAiStatus();
    return () => { listeners.delete(setSt); };
  }, []);
  return st;
}

export const AI_TERMS = "Les brouillons et transcriptions sont générés automatiquement : vous devez les relire et les valider. Seules les données nécessaires (votre enregistrement vocal) sont envoyées au modèle, sans nom de patient.";
