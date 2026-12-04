import { useEffect, useState } from "react";

let deferred = null;
const subs = new Set();
if (typeof window !== "undefined") {
  window.addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); deferred = e; subs.forEach((f) => f()); });
  window.addEventListener("appinstalled", () => { deferred = null; subs.forEach((f) => f()); });
}
export const isStandalone = () => window.matchMedia?.("(display-mode: standalone)").matches || window.navigator.standalone === true;
export const isIos = () => /iphone|ipad|ipod/i.test(window.navigator.userAgent);
// Navigateur intégré (WhatsApp, Facebook, Instagram…) : l'installation y est impossible.
export const isInApp = () => /FBAN|FBAV|FB_IAB|Instagram|WhatsApp|Messenger|Line\/|; wv\)/i.test(window.navigator.userAgent);

// Installation PWA : invite native (Android/Chrome) ou étapes iPhone ; rien si déjà installée.
export const useInstall = () => {
  const [, tick] = useState(0);
  useEffect(() => { const f = () => tick((n) => n + 1); subs.add(f); return () => subs.delete(f); }, []);
  const installed = typeof window !== "undefined" && isStandalone();
  const install = async () => { if (!deferred) return false; deferred.prompt(); await deferred.userChoice; deferred = null; tick((n) => n + 1); return true; };
  return { installed, canPrompt: !!deferred, ios: typeof window !== "undefined" && isIos(), inApp: typeof window !== "undefined" && isInApp(), install };
};
