import { PublicHeader } from "@/components/landing/PublicHeader";
import { Navigate } from "react-router-dom";
import { useAuth } from "@/context/AuthContext";
import { isStandalone } from "@/lib/pwaInstall";
import { HOME } from "@/components/Layout";
import { Hero } from "@/components/landing/Hero";
import { TrustArgs, HowItWorks, Payments, About, Faq, DoctorsBand, TwoCards, QuestionsBar } from "@/components/landing/Sections";
import { AvailableDoctors, SpecialtyTiles, Communes, FinalCta, StickyBookCta } from "@/components/landing/Discover";
import { PublicFooter } from "@/components/landing/PublicFooter";
import { usePageMeta } from "@/lib/seo";

const HOME_DESC = "Fini les heures d'attente. Trouvez un médecin près de chez vous, à Conakry, Labé, Kankan ou N'Zérékoré, et réservez votre place en quelques clics.";

export default function Landing() {
  usePageMeta("Le bon médecin, à deux pas de chez vous | DocSoins", HOME_DESC);
  const { user } = useAuth();
  // Application installée : un utilisateur connecté arrive directement dans son espace.
  if (user && isStandalone()) return <Navigate to={HOME[user.role] || "/patient"} replace />;
  return (
    <div className="min-h-screen bg-white" data-testid="landing">
      <PublicHeader />
      <main>
        <Hero />
        <TrustArgs />
        <AvailableDoctors />
        <SpecialtyTiles />
        <Communes />
        <HowItWorks />
        <Payments />
        <About />
        <Faq />
        <DoctorsBand />
        <TwoCards />
        <FinalCta />
        <QuestionsBar />
      </main>
      <PublicFooter />
      <StickyBookCta />
    </div>
  );
}
