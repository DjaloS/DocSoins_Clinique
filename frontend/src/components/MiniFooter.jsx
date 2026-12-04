import { Link } from "react-router-dom";

const PUBLIC = [["/conditions-utilisation", "Conditions"], ["/politique-confidentialite", "Confidentialité"], ["/mentions-legales", "Mentions légales"]];
const APP = [["/conditions-utilisation", "Conditions"], ["/politique-confidentialite", "Confidentialité"], ["/aide", "Aide"]];

// Une seule petite ligne en bas (12 px) : téléphone public, ou espace connecté sur ordinateur.
export const MiniFooter = ({ app = false, className = "", testId = "mini-footer" }) => (
  <footer className={`no-print px-4 py-1 text-center text-xs text-[#5F7085] ${className}`} data-testid={testId}>
    © 2026 DocSoins{(app ? APP : PUBLIC).map(([to, l]) => <span key={to}> · <Link to={to} className="inline-flex items-center min-h-[44px] px-1 hover:text-[#1F5FD1] hover:underline" data-testid={`${testId}-${to.slice(1)}`}>{l}</Link></span>)}
  </footer>
);
