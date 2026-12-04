import { Check, X } from "lucide-react";

const RULES = [
  ["8 caractères minimum", (p) => p.length >= 8],
  ["Une majuscule", (p) => /[A-Z]/.test(p)],
  ["Une minuscule", (p) => /[a-z]/.test(p)],
  ["Un chiffre", (p) => /\d/.test(p)],
  ["Un caractère spécial", (p) => /[^A-Za-z0-9]/.test(p)],
];

export const passwordOk = (p) => RULES.every(([, test]) => test(p));

export const PasswordChecklist = ({ password }) => (
  <ul className="mt-2 grid grid-cols-2 gap-x-3 gap-y-1" data-testid="password-checklist">
    {RULES.map(([label, test], i) => {
      const ok = test(password);
      return (
        <li key={label} className={`flex items-center gap-1.5 text-xs transition-colors ${ok ? "text-[#0A6E4F]" : password ? "text-[#C92A2A]" : "text-[#8A9A92]"}`}
          data-testid={`password-rule-${i}`} data-ok={ok}>
          {ok ? <Check className="w-3.5 h-3.5" /> : <X className="w-3.5 h-3.5" />}{label}
        </li>
      );
    })}
  </ul>
);
