import { Link, useLocation } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { PublicHeader } from "@/components/landing/PublicHeader";
import { PublicFooter } from "@/components/landing/PublicFooter";
import { LEGAL_PAGES } from "@/lib/legalContent";
import { withTrial } from "@/lib/format";
import { useConfig } from "@/context/ConfigContext";

export default function LegalPage() {
  const { pathname } = useLocation();
  const page = LEGAL_PAGES[pathname];
  const { config } = useConfig();
  return (
    <div className="min-h-screen flex flex-col bg-[#F4F6F8]">
      <PublicHeader />
      <main className="flex-1 w-full max-w-3xl mx-auto px-4 py-10">
        <Link to="/" className="inline-flex items-center gap-1 text-sm text-[#5B6B7A] mb-6 hover:text-[#1F5FD1] min-h-[44px]" data-testid="legal-back-link"><ArrowLeft className="w-4 h-4" />Accueil</Link>
        <h1 className="font-heading text-3xl sm:text-4xl font-bold text-[#0B3A5C]" data-testid="legal-title">{page.title}</h1>
        <p className="mt-2 text-sm text-[#5B6B7A]" data-testid="legal-updated">Dernière mise à jour : {page.updated}</p>
        <div className="mt-6 bg-white rounded-[14px] border border-[#E2E8F0] p-5 sm:p-8 space-y-6" data-testid="legal-content">
          {page.sections.map(([h, body], i) => (
            <section key={h} data-testid={`legal-section-${i}`}>
              <h2 className="font-heading font-semibold text-[#0B3A5C] text-base md:text-lg">{i + 1}. {h}</h2>
              <p className="mt-2 text-sm text-[#5B6B7A] leading-relaxed">{withTrial(body, config.trial_days)}</p>
            </section>
          ))}
        </div>
      </main>
      <PublicFooter />
    </div>
  );
}
