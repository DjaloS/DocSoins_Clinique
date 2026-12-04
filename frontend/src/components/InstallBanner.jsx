import { useState } from "react";
import { Download, Share, X, PlusSquare } from "lucide-react";
import { Drawer, DrawerContent, DrawerTitle, DrawerDescription } from "@/components/ui/drawer";
import { useInstall } from "@/lib/pwaInstall";

const KEY = "guidoc_install_dismissed_at";
const APPSTORE_URL = (process.env.REACT_APP_APPSTORE_URL || "").trim();
const SNOOZE_MS = 14 * 24 * 3600 * 1000;
const snoozed = () => Date.now() - Number(localStorage.getItem(KEY) || 0) < SNOOZE_MS;

const AppleLogo = () => (
  <svg viewBox="0 0 384 512" className="w-5 h-5 fill-current" aria-hidden="true">
    <path d="M318.7 268.7c-.2-36.7 16.4-64.4 50-84.8-18.8-26.9-47.2-41.7-84.7-44.6-35.5-2.8-74.3 20.7-88.5 20.7-15 0-49.4-19.7-76.4-19.7C63.3 141.2 4 184.8 4 273.5q0 39.3 14.4 81.2c12.8 36.7 59 126.7 107.2 125.2 25.2-.6 43-17.9 75.8-17.9 31.8 0 48.3 17.9 76.4 17.9 48.6-.7 90.4-82.5 102.6-119.3-65.2-30.7-61.7-90-61.7-91.9zm-56.6-164.2c27.3-32.4 24.8-61.9 24-72.5-24.1 1.4-52 16.4-67.9 34.9-17.5 19.8-27.8 44.3-25.6 71.9 26.1 2 49.9-11.4 69.5-34.3z" />
  </svg>
);

const IosGuide = ({ testId }) => (
  <ol className="text-sm bg-white/10 rounded-xl p-3 space-y-1.5" data-testid={testId}>
    <li className="flex items-center gap-2 flex-wrap">1. Touchez <Share className="w-4 h-4 inline" /> <b>Partager</b> en bas de Safari</li>
    <li className="flex items-center gap-2 flex-wrap">2. Choisissez <PlusSquare className="w-4 h-4 inline" /> <b>Sur l'écran d'accueil</b></li>
    <li className="flex items-center gap-2 flex-wrap">3. Touchez <b>Ajouter</b> en haut à droite</li>
  </ol>
);

// Badge officiel noir « Télécharger sur l'App Store » + tiroir d'information.
const AppStoreBadge = () => {
  const [open, setOpen] = useState(false);
  const badge = (
    <>
      <AppleLogo />
      <span className="text-left leading-none"><span className="block text-[10px] tracking-wide">Télécharger sur</span><span className="block text-lg font-semibold -mt-0.5">l'App Store</span></span>
    </>
  );
  const cls = "mt-3 w-full min-h-[54px] rounded-xl bg-black text-white border border-white/30 flex items-center justify-center gap-3 transition-[transform,background-color] hover:bg-[#111] active:scale-[0.98]";
  if (APPSTORE_URL) {
    return <a href={APPSTORE_URL} target="_blank" rel="noopener noreferrer" className={cls} data-testid="appstore-badge-btn">{badge}</a>;
  }
  return (
    <>
      <button type="button" onClick={() => setOpen(true)} data-testid="appstore-badge-btn" className={cls}>{badge}</button>
      <Drawer open={open} onOpenChange={setOpen}>
        <DrawerContent className="bg-[#00432A] text-white border-0 px-5 pb-[max(20px,env(safe-area-inset-bottom))]" data-testid="appstore-sheet">
          <div className="mx-auto w-full max-w-md pt-4 space-y-4">
            <div className="flex items-center gap-3">
              <div className="w-12 h-12 rounded-2xl bg-black flex items-center justify-center shrink-0"><AppleLogo /></div>
              <DrawerTitle className="font-heading text-lg text-white">DocSoins pour iPhone</DrawerTitle>
            </div>
            <DrawerDescription className="text-sm text-white/85 leading-relaxed" data-testid="appstore-sheet-message">
              L'application officielle DocSoins pour iOS est en cours de déploiement sur l'App Store. Pour l'installer immédiatement, suivez le guide ci-dessous en ajoutant le site à votre écran d'accueil.
            </DrawerDescription>
            <IosGuide testId="appstore-sheet-guide" />
            <button type="button" onClick={() => setOpen(false)} data-testid="appstore-sheet-close"
              className="w-full h-[54px] rounded-xl bg-white text-[#00432A] font-semibold transition-[background-color,transform] hover:bg-[#E6F4EE] active:scale-[0.98]">
              J'ai compris
            </button>
          </div>
        </DrawerContent>
      </Drawer>
    </>
  );
};

// Bandeau « Installer DocSoins sur mon téléphone » (Android : invite native ; iOS : guide + badge App Store).
export const InstallBanner = ({ bottomClass = "bottom-[84px] md:bottom-6" }) => {
  const { installed, canPrompt, ios, inApp, install: prompt } = useInstall();
  const [hidden, setHidden] = useState(() => snoozed());
  if (hidden || installed || (!canPrompt && !ios && !inApp)) return null;

  const dismiss = () => { localStorage.setItem(KEY, String(Date.now())); setHidden(true); };
  const install = async () => { try { if (await prompt()) setHidden(true); } catch (e) { dismiss(); } };
  const deferred = canPrompt;

  return (
    <div className={`fixed inset-x-3 ${bottomClass} md:left-auto md:right-6 md:w-[380px] z-40 no-print animate-fade-up`} role="dialog" aria-label="Installer DocSoins" data-testid="install-banner">
      <div className="rounded-2xl bg-[#00432A] text-white shadow-xl p-4">
        <div className="flex items-start gap-3">
          <img src="/icon-192.png" alt="" className="w-11 h-11 rounded-xl shrink-0" data-testid="install-banner-icon" />
          <div className="flex-1 min-w-0">
            <p className="font-heading font-semibold leading-snug">Installer DocSoins sur mon téléphone</p>
            <p className="text-xs text-white/75 mt-0.5">Accès en un geste depuis l'écran d'accueil, même avec une connexion faible.</p>
          </div>
          <button onClick={dismiss} aria-label="Fermer" className="w-12 h-12 -mr-2 -mt-2 rounded-full flex items-center justify-center hover:bg-white/10 shrink-0" data-testid="install-banner-close"><X className="w-4 h-4" /></button>
        </div>
        {inApp ? (
          <p className="mt-3 text-sm bg-white/10 rounded-xl p-3" data-testid="install-inapp-help">Ouvrez docsoins.com dans Chrome ou Safari pour installer.</p>
        ) : ios && !deferred ? (
          <div className="mt-3" data-testid="install-ios-help">
            <IosGuide testId="install-ios-guide" />
            {APPSTORE_URL && <AppStoreBadge />}
          </div>
        ) : (
          <button onClick={install} className="mt-3 w-full min-h-[48px] rounded-xl bg-white text-[#00432A] font-semibold flex items-center justify-center gap-2 transition-[background-color,transform] hover:bg-[#E6F4EE] active:scale-[0.98]" data-testid="install-banner-btn">
            <Download className="w-4 h-4" />Installer l'application
          </button>
        )}
      </div>
    </div>
  );
};
