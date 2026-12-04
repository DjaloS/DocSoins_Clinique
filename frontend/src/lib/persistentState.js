import { useEffect, useState } from "react";

// Champ de formulaire conservé sur l'appareil (onglet) : rien n'est perdu en cas de coupure ou de rechargement.
export function usePersistentState(key, initial) {
  const k = `docsoins_form:${key}`;
  const [value, setValue] = useState(() => {
    try { const v = sessionStorage.getItem(k); return v === null ? initial : JSON.parse(v); } catch { return initial; }
  });
  useEffect(() => {
    try { sessionStorage.setItem(k, JSON.stringify(value)); } catch { /* quota */ }
  }, [k, value]);
  const clear = () => { sessionStorage.removeItem(k); setValue(initial); };
  return [value, setValue, clear];
}
