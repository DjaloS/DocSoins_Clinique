import { Component, useEffect, useState } from "react";

// Recharge propre : retire l'ancien service worker et son cache avant de recharger.
export const hardReload = async () => {
  try {
    const regs = (await navigator.serviceWorker?.getRegistrations?.()) || [];
    await Promise.all(regs.map((r) => r.unregister()));
    if (window.caches) await Promise.all((await caches.keys()).map((k) => caches.delete(k)));
  } catch (e) { /* rechargement quand même */ }
  window.location.reload();
};

// Jamais d'écran blanc : message clair si une page ne se charge pas (coupure, réseau trop lent).
export class AppErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { failed: false, network: false };
  }

  static getDerivedStateFromError(error) {
    return { failed: true, network: !navigator.onLine || /ChunkLoadError|Loading (CSS )?chunk|dynamically imported module|Failed to fetch/i.test(`${error?.name} ${error?.message}`) };
  }

  componentDidCatch(error, info) {
    console.error("Erreur d'affichage :", error, info?.componentStack);
    fetch(`${process.env.REACT_APP_BACKEND_URL}/api/client-errors`, { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path: window.location.pathname + window.location.search, message: String(error?.message || error), stack: `${error?.stack || ""}\n${info?.componentStack || ""}` }) }).catch(() => {});
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div className="min-h-[60vh] flex flex-col items-center justify-center text-center px-6" data-testid="app-error-screen">
        {this.state.network ? <>
          <p className="font-heading text-xl font-bold text-[#0B3A5C]">Cette page n&apos;a pas pu se charger</p>
          <p className="text-sm text-[#5A6E65] mt-2 max-w-sm">
            {navigator.onLine ? "Le réseau est trop lent pour le moment." : "Vous êtes hors ligne."} Vos saisies en cours sont conservées sur cet appareil.
          </p></> : <>
          <p className="font-heading text-xl font-bold text-[#0B3A5C]" data-testid="app-error-render">Cette page n&apos;a pas pu s&apos;afficher.</p>
          <p className="text-sm text-[#5A6E65] mt-2 max-w-sm">Réessayez ; si le problème continue, prévenez la direction.</p></>}
        <button type="button" onClick={hardReload} className="mt-5 rounded-xl bg-[#179C8C] text-white font-semibold px-5 py-2.5" data-testid="app-error-reload">
          Réessayer
        </button>
      </div>
    );
  }
}

// Rond de chargement limité à 10 s, puis « Le chargement prend trop de temps » + Recharger.
export const PageLoader = ({ testId = "page-loader" }) => {
  const [slow, setSlow] = useState(false);
  useEffect(() => { const t = setTimeout(() => setSlow(true), 10000); return () => clearTimeout(t); }, []);
  if (slow) return (
    <div className="min-h-[60vh] flex flex-col items-center justify-center text-center px-6" data-testid="loading-too-long">
      <p className="font-heading text-xl font-bold text-[#0B3A5C]">Le chargement prend trop de temps</p>
      <p className="text-sm text-[#5B6B7A] mt-2 max-w-sm">{navigator.onLine ? "Le réseau est peut-être lent." : "Vous êtes hors ligne."}</p>
      <button type="button" onClick={hardReload} className="mt-5 min-h-[44px] rounded-xl bg-[#1F5FD1] text-white font-semibold px-6" data-testid="loading-reload">Recharger</button>
    </div>
  );
  return (
    <div className="flex justify-center py-20" data-testid={testId}>
      <div className="w-8 h-8 rounded-full border-2 border-[#1F5FD1] border-t-transparent animate-spin" />
    </div>
  );
};
