import { useEffect } from "react";

const SITE = process.env.REACT_APP_PUBLIC_SITE_URL;
export const DEFAULT_TITLE = "DocSoins, santé en Guinée";
export const DEFAULT_DESC = "Trouvez un médecin en Guinée par spécialité et par ville, et prenez rendez-vous en ligne.";

const head = (sel, attrs) => {
  let el = document.head.querySelector(sel);
  if (!el) { el = document.createElement(sel.startsWith("link") ? "link" : "meta"); document.head.appendChild(el); }
  Object.entries(attrs).forEach(([k, v]) => el.setAttribute(k, v));
};

// Titre, description, Open Graph et adresse canonique (toujours https://docsoins.com).
export function setMeta(title = DEFAULT_TITLE, description = DEFAULT_DESC, canonicalPath = null) {
  document.title = title;
  head('meta[name="description"]', { name: "description", content: description });
  head('meta[property="og:title"]', { property: "og:title", content: title });
  head('meta[property="og:description"]', { property: "og:description", content: description });
  const { pathname, search } = window.location;
  const keep = new URLSearchParams([...new URLSearchParams(search)].filter(([k]) => pathname === "/annuaire" && ["specialty", "city"].includes(k))).toString();
  const url = `${SITE}${canonicalPath ?? `${pathname}${keep ? `?${keep}` : ""}`}`;
  head('link[rel="canonical"]', { rel: "canonical", href: url });
  head('meta[property="og:url"]', { property: "og:url", content: url });
}

export const usePageMeta = (title, description, canonicalPath = null) => {
  useEffect(() => { setMeta(title, description, canonicalPath); }, [title, description, canonicalPath]);
};

// « Ratoma, Conakry » ou « Centre-ville, Labé » (sans répéter la ville).
export const placeLabel = (d) => [d?.district, d?.city || "Conakry"].filter((x, i, a) => x && a.indexOf(x) === i).join(", ");
