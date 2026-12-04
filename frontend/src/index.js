import React from "react";
import ReactDOM from "react-dom/client";
import "@/index.css";
import "@/palette.css";
import App from "@/App";

// Coupure réseau : une requête abandonnée n'est pas une erreur de l'application (le bandeau hors ligne informe déjà).
window.addEventListener("unhandledrejection", (e) => {
  if (e.reason?.isAxiosError && !e.reason.response) { e.preventDefault(); e.stopImmediatePropagation(); }
}, true);

const root = ReactDOM.createRoot(document.getElementById("root"));
root.render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);

// PWA : Service Worker (ouverture sans réseau). Fichiers non versionnés servis « réseau d'abord » : pas de code périmé en ligne.
if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/service-worker.js").catch(() => {});
  });
}
