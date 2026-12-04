import { CashLogo, OrangeMoneyLogo, MtnMomoLogo, VisaBadge } from "@/components/PaymentLogos";
import { STATUS_LABELS } from "@/lib/format";

const SMALL = "h-6 w-6";
const LOGOS = {
  CASH: () => <CashLogo className={SMALL} />,
  ORANGE_MONEY: () => <OrangeMoneyLogo className={SMALL} />,
  MTN_MOMO: () => <MtnMomoLogo className={SMALL} />,
  CARD: () => <VisaBadge />,
};

export const MethodLogo = ({ method, testId }) => {
  const Logo = LOGOS[method] || LOGOS.CASH;
  return <span className="inline-flex shrink-0 filter-none opacity-100" data-testid={testId}><Logo /></span>;
};

const STATUS_STYLES = {
  SUCCESSFUL: "bg-[#E8EEF9] text-[#0B3A5C] border-[#C9D7F2]",
  FAILED: "bg-[#FDECEA] text-[#B42318] border-[#F5C2C0]",
  PENDING: "bg-[#F2A516] text-[#0B3A5C] border-[#F2A516]",
};

export const PaymentStatusBadge = ({ status, testId }) => (
  <span data-testid={testId}
    className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold filter-none opacity-100 ${STATUS_STYLES[status] || STATUS_STYLES.PENDING}`}>
    {STATUS_LABELS[status] || status}
  </span>
);
