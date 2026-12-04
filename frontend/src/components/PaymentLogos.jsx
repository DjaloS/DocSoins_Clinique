// Logos vectoriels des moyens de paiement (Espèces, Orange Money, MTN MoMo, Visa, Mastercard, PayCard).
export const CashLogo = ({ className = "h-9 w-9" }) => (
  <svg viewBox="0 0 48 48" className={className} role="img" aria-label="Espèces">
    <rect width="48" height="48" rx="12" fill="#0B3A5C" />
    <rect x="8" y="15" width="32" height="18" rx="3" fill="none" stroke="#fff" strokeWidth="2.5" />
    <circle cx="24" cy="24" r="4.5" fill="none" stroke="#fff" strokeWidth="2.5" />
    <circle cx="13" cy="24" r="1.6" fill="#fff" />
    <circle cx="35" cy="24" r="1.6" fill="#fff" />
  </svg>
);

export const OrangeMoneyLogo = ({ className = "h-9 w-9" }) => (
  <svg viewBox="0 0 48 48" className={className} role="img" aria-label="Orange Money">
    <rect width="48" height="48" rx="8" fill="#FF6600" />
    <text x="24" y="31" textAnchor="middle" fontFamily="Arial, Helvetica, sans-serif" fontWeight="700" fontSize="20" fill="#fff">om</text>
  </svg>
);

export const MtnMomoLogo = ({ className = "h-9 w-9" }) => (
  <svg viewBox="0 0 48 48" className={className} role="img" aria-label="MTN MoMo">
    <rect width="48" height="48" rx="12" fill="#FFCC00" />
    <ellipse cx="24" cy="24" rx="18" ry="11" fill="none" stroke="#004F9F" strokeWidth="2.5" />
    <text x="24" y="28.5" textAnchor="middle" fontFamily="Arial, Helvetica, sans-serif" fontWeight="800" fontSize="12">
      <tspan fill="#004F9F">Mo</tspan><tspan fill="#E30613">Mo</tspan>
    </text>
  </svg>
);

const Badge = ({ children, label }) => (
  <span className="inline-flex items-center justify-center h-7 min-w-[44px] px-1.5 rounded-md bg-white border border-[#E2E8F0] shadow-sm" role="img" aria-label={label}>{children}</span>
);

export const VisaBadge = () => (
  <Badge label="Visa">
    <svg viewBox="0 0 48 16" className="h-3.5"><text x="24" y="13.5" textAnchor="middle" fontFamily="Arial Black, Arial, sans-serif" fontStyle="italic" fontWeight="900" fontSize="15" fill="#1A1F71">VISA</text></svg>
  </Badge>
);

export const MastercardBadge = () => (
  <Badge label="Mastercard">
    <svg viewBox="0 0 32 20" className="h-4"><circle cx="12" cy="10" r="8" fill="#EB001B" /><circle cx="20" cy="10" r="8" fill="#F79E1B" /><path d="M16 3.5a8 8 0 0 1 0 13 8 8 0 0 1 0-13z" fill="#FF5F00" /></svg>
  </Badge>
);

export const PaycardBadge = () => (
  <Badge label="PayCard">
    <svg viewBox="0 0 60 16" className="h-3.5"><text x="30" y="12.5" textAnchor="middle" fontFamily="Arial, Helvetica, sans-serif" fontWeight="800" fontSize="12"><tspan fill="#0B3B7A">Pay</tspan><tspan fill="#00A3E0">Card</tspan></text></svg>
  </Badge>
);

export const CardBadges = () => (
  <span className="flex items-center gap-1.5"><VisaBadge /><MastercardBadge /><PaycardBadge /></span>
);

export const PAYMENT_OPTIONS = [
  { id: "CASH", label: "Espèces", hint: "Paiement au comptoir", Logo: CashLogo },
  { id: "ORANGE_MONEY", label: "Orange Money", hint: "Validation sur le téléphone", Logo: OrangeMoneyLogo },
  { id: "MTN_MOMO", label: "MTN MoMo", hint: "Validation sur le téléphone", Logo: MtnMomoLogo },
  { id: "CARD", label: "Carte / Diaspora", hint: "Visa, Mastercard, PayCard", Logo: CardBadges, wide: true },
];
