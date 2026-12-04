import { PAYMENT_OPTIONS } from "@/components/PaymentLogos";
import { Skeleton } from "@/components/ui/skeleton";

// Cartes tactiles de sélection du moyen de paiement (54px min., 48px d'espacement).
export const PaymentMethodCards = ({ value, onChange, methods = ["CASH", "ORANGE_MONEY", "MTN_MOMO", "CARD"], testPrefix = "method" }) => (
  <div className="grid grid-cols-1 sm:grid-cols-2 gap-12" role="radiogroup" aria-label="Moyen de paiement" data-testid={`${testPrefix}-cards`}>
    {PAYMENT_OPTIONS.filter((o) => methods.includes(o.id)).map(({ id, label, hint, Logo, wide }) => {
      const active = value === id;
      return (
        <button key={id} type="button" role="radio" aria-checked={active} onClick={() => onChange(id)}
          data-testid={`${testPrefix}-${id.toLowerCase()}`}
          className={`relative min-h-[54px] w-full flex ${wide ? "flex-col items-start gap-2" : "items-center gap-3"} pl-4 pr-12 py-3 rounded-2xl border bg-white text-left shadow-sm transition-[transform,box-shadow,border-color,background-color] duration-150 active:scale-[0.98] hover:shadow-md ${active ? "border-[#009460] ring-2 ring-[#009460]/30 bg-[#F2FBF7]" : "border-[#E2E8F0] hover:border-[#B9D9CB]"}`}>
          <span className="shrink-0 flex items-center"><Logo /></span>
          <span className="min-w-0 flex-1">
            <span className="block text-sm font-semibold text-[#1A2E26]">{label}</span>
            <span className="block text-xs text-[#5A6E65]">{hint}</span>
          </span>
          <span className={`absolute right-4 top-1/2 -translate-y-1/2 w-5 h-5 rounded-full border-2 transition-colors ${active ? "border-[#009460] bg-[#009460] shadow-[inset_0_0_0_3px_#fff]" : "border-[#C9D6D0]"}`} />
        </button>
      );
    })}
  </div>
);

export const PaymentSkeleton = () => (
  <div className="space-y-3" data-testid="payment-skeleton" aria-busy="true">
    <Skeleton className="h-14 w-full rounded-2xl bg-[#E6F4EE]" />
    <Skeleton className="h-4 w-2/3 bg-[#E6F4EE]" />
    <Skeleton className="h-12 w-full rounded-xl bg-[#E6F4EE]" />
  </div>
);
