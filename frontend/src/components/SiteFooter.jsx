import { Link } from "react-router-dom";
import { DocSoinsLogo } from "@/components/DocSoinsLogo";

const LEGAL = [
  { to: "/conditions-utilisation", label: "Conditions d'utilisation", id: "terms" },
  { to: "/politique-confidentialite", label: "Politique de confidentialité", id: "privacy" },
  { to: "/mentions-legales", label: "Mentions légales", id: "legal" },
];

// Pied de page marque blanche DocSoins (mobile-first).
export const SiteFooter = ({ className = "" }) => (
  <footer className={`bg-white border-t border-[#E2E8F0] no-print ${className}`} data-testid="site-footer">
    <div className="gn-flag-bar w-full" />
    <div className="max-w-7xl mx-auto px-4 py-6 flex flex-col md:flex-row md:items-center md:justify-between gap-4 text-xs text-[#5A6E65]">
      <div className="flex flex-col items-start gap-2 min-w-0">
        <DocSoinsLogo size={24} testId="footer-logo" />
        <div className="min-w-0">
          <p className="text-[#1A2E26] font-medium break-words" data-testid="footer-brand">
            © {new Date().getFullYear()} DocSoins. Tous droits réservés. <span className="hidden sm:inline">|</span>
            <span className="block sm:inline sm:ml-1">DocSoins Plateforme de e-santé en Guinée</span>
          </p>
          <p className="mt-1" data-testid="footer-contact-email">Contact : <a href="mailto:contact@docsoins.com" className="hover:underline">contact@docsoins.com</a></p>
        </div>
      </div>
      <nav className="flex flex-wrap gap-x-5 gap-y-2 md:justify-end" aria-label="Liens légaux">
        {LEGAL.map((l) => (
          <Link key={l.to} to={l.to} className="min-h-[32px] inline-flex items-center hover:text-[#0A6E4F] transition-colors" data-testid={`footer-link-${l.id}`}>{l.label}</Link>
        ))}
      </nav>
    </div>
  </footer>
);
