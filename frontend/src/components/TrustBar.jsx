import { CashLogo } from "@/components/PaymentLogos";

const ITEMS = [
  { id: "cash", label: "Espèces au cabinet", Logo: CashLogo },
];

// Bandeau de réassurance : moyens de paiement acceptés (gris, couleur au survol / toucher).
export const TrustBar = () => (
  <section className="border-y border-[#E2E8F0] bg-white" aria-label="Moyens de paiement acceptés" data-testid="trust-bar">
    <div className="max-w-7xl mx-auto px-4 py-5 flex items-center gap-6">
      <p className="hidden md:block shrink-0 text-xs font-semibold uppercase tracking-wider text-[#5A6E65]">Paiements acceptés</p>
      <div className="flex-1 overflow-x-auto [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
        <ul className="flex items-center gap-4 sm:gap-8 min-w-max md:justify-end">
          {ITEMS.map(({ id, label, Logo }) => (
            <li key={id} tabIndex={0} data-testid={`trust-${id}`}
              className="group flex items-center gap-2.5 min-h-[54px] px-3 rounded-xl grayscale opacity-70 transition-[filter,opacity,transform] duration-200 hover:grayscale-0 hover:opacity-100 focus:grayscale-0 focus:opacity-100 active:grayscale-0 active:opacity-100 active:scale-[0.98] outline-none">
              <Logo />
              <span className="text-sm font-medium text-[#1A2E26] whitespace-nowrap">{label}</span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  </section>
);
