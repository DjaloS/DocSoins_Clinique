import { useState } from "react";
import { Download, Share, PlusSquare } from "lucide-react";
import { useInstall } from "@/lib/pwaInstall";
import { useConfig } from "@/context/ConfigContext";

// « Installer l'application » : invite PWA (Android/Chrome) ou étapes iPhone ; masqué si déjà installée.
export const InstallButton = ({ testId = "install-btn", dark = false }) => {
  const { installed, canPrompt, ios, inApp, install } = useInstall();
  const [help, setHelp] = useState(false);
  if (installed) return null;
  const click = async () => { if (inApp || !(await install())) setHelp(!help); };
  return (
    <span className="relative inline-flex flex-col">
      <button type="button" onClick={click} className={`inline-flex items-center gap-2 min-h-[44px] px-4 rounded-xl text-sm font-semibold whitespace-nowrap ${dark ? "bg-white text-[#0B3A5C] hover:bg-[#E8EEF9]" : "bg-[#0B3A5C] text-white"}`} data-testid={testId}>
        <Download className="w-4 h-4" />Installer l&apos;application</button>
      {help && (inApp || !canPrompt) && <span className="mt-2 text-xs bg-white border border-[#E2E8F0] rounded-xl p-3 text-[#0B3A5C] max-w-xs" data-testid={`${testId}-help`}>
        {inApp ? <>Ouvrez docsoins.com dans Chrome ou Safari pour installer.</>
          : ios ? <>Dans Safari : touchez <Share className="w-3.5 h-3.5 inline" /> <b>Partager</b>, puis <PlusSquare className="w-3.5 h-3.5 inline" /> <b>Sur l&apos;écran d&apos;accueil</b>.</>
          : <>Ouvrez le menu du navigateur (⋮) puis « Installer l&apos;application » ou « Ajouter à l&apos;écran d&apos;accueil ».</>}</span>}
    </span>
  );
};

// Badges des stores : visibles seulement si l'admin a renseigné le lien.
export const StoreBadges = () => {
  const { config } = useConfig();
  const links = [["app_store_url", "/badges/app-store.svg", "Télécharger dans l'App Store"], ["play_store_url", "/badges/google-play.svg", "Disponible sur Google Play"]].filter(([k]) => config?.[k]);
  return links.map(([k, src, alt]) => <a key={k} href={config[k]} target="_blank" rel="noopener noreferrer" data-testid={`badge-${k}`}><img src={src} alt={alt} className="h-11 w-auto" loading="lazy" /></a>);
};
