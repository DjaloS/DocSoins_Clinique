import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ChevronDown } from "lucide-react";
import api from "@/lib/api";
import { DocSoinsLogo, DOCSOINS_DARK } from "@/components/DocSoinsLogo";
import { InstallButton, StoreBadges } from "@/components/landing/InstallButton";
import { dirUrl } from "@/components/landing/Hero";
import { MiniFooter } from "@/components/MiniFooter";
import { isStandalone } from "@/lib/pwaInstall";

const SHORT = { "Médecine Générale": "Médecin généraliste", "Pédiatrie": "Pédiatre", "Gynécologie-Obstétrique": "Gynécologue", "Cardiologie": "Cardiologue", "Dermatologie": "Dermatologue", "Ophtalmologie": "Ophtalmologue", "Neurologie": "Neurologue", "Traumatologie": "Traumatologue" }; // anciens noms
const a = "block py-1.5 text-sm text-[#D6E2F5] hover:text-white min-h-[32px] transition-colors";

const Col = ({ title, children, testId }) => (
  <details className="group border-b border-[#23507A] md:border-0" open data-footer-col data-testid={testId}>
    <summary className="list-none flex items-center justify-between min-h-[48px] md:min-h-0 md:mb-3 font-heading font-semibold text-sm text-[#7FA6F0] cursor-pointer md:cursor-default md:pointer-events-none">
      {title}<ChevronDown className="w-4 h-4 md:hidden transition-transform group-open:rotate-180" /></summary>
    <div className="pb-3">{children}</div>
  </details>
);

// Pied de page public foncé (identique sur toutes les pages publiques).
export const PublicFooter = () => {
  const [popular, setPopular] = useState([]);
  useEffect(() => { api.get("/doctors/popular-searches").then(({ data }) => setPopular(data.items || [])).catch(() => {}); }, []);
  const showPopular = popular.length >= 3;
  // Téléphone et tablette : une petite ligne (rien dans l'application installée). Ordinateur : pied de page complet.
  return (
    <>
    {!isStandalone() && <MiniFooter className="lg:hidden pb-24" />}
    {!isStandalone() && <footer className="hidden lg:block bg-[#0B3A5C] pt-12 pb-8" data-testid="public-footer">
      <div className="max-w-7xl mx-auto px-4">
        <div className="flex flex-wrap items-center gap-4 justify-between">
          <div className="flex items-center gap-4"><span className="text-[26px]"><DocSoinsLogo size="1em" {...DOCSOINS_DARK} /></span></div>
          <div className="flex flex-wrap gap-2 items-center"><InstallButton testId="footer-install" dark /><StoreBadges /></div>
        </div>
        <h2 className="font-heading font-bold text-lg text-white mt-8 mb-4">Aide et information</h2>
        <div className={`grid md:gap-8 ${showPopular ? "md:grid-cols-3" : "md:grid-cols-2"}`}>
          <Col title="Notre entreprise" testId="footer-company">
              {[["/a-propos", "À propos de DocSoins"], ["/#comment-ca-marche", "Comment ça marche"], ["/#faq", "Questions fréquentes"], ["/aide", "Besoin d'aide ?"], ["/aide", "Nous contacter"], ["/messages-frauduleux", "Messages frauduleux (hameçonnage)"]].map(([to, l]) => <a key={l} href={to} className={a}>{l}</a>)}
            </Col>
          <Col title="Pour les médecins" testId="footer-doctors">
              {[["/inscription-pro", "Rejoindre DocSoins"], ["/inscription-pro", "Nos formules"], ["/medecin", "Espace médecin"], ["/inscription-pro", "Faire vérifier mon compte"]].map(([to, l]) => <Link key={l} to={to} className={a}>{l}</Link>)}
            </Col>
          {showPopular && <Col title="Recherches fréquentes" testId="footer-popular">
            {popular.map((p) => <Link key={`${p.specialty}-${p.city}`} to={dirUrl({ specialty: p.specialty, city: p.city })} className={a}>{SHORT[p.specialty] || p.specialty} à {p.city}</Link>)}
          </Col>}
        </div>
        <div className="mt-8 pt-5 border-t border-[#23507A] flex flex-wrap items-center justify-between gap-3 text-xs text-[#A9BCD6]">
          <span>Pays : Guinée · Langue : Français</span>
          <nav className="flex flex-wrap gap-x-5 gap-y-1">{[["/conditions-utilisation", "Conditions d'utilisation"], ["/politique-confidentialite", "Politique de confidentialité"], ["/mentions-legales", "Mentions légales"], ["/cookies", "Cookies"], ["/supprimer-mon-compte", "Supprimer mon compte"]].map(([to, l]) => <Link key={to} to={to} className="min-h-[32px] inline-flex items-center hover:text-white" data-testid={`footer-link-${to.slice(1)}`}>{l}</Link>)}</nav>
        </div>
        <p className="mt-4 pb-2 text-xs text-[#A9BCD6]" data-testid="footer-copyright">© 2026 DocSoins, tous droits réservés</p>
      </div>
    </footer>}
    </>
  );
};
