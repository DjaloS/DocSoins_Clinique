import { useState } from "react";
import { Eye, EyeOff } from "lucide-react";
import { Input } from "@/components/ui/input";

// Champ mot de passe avec bouton œil (masqué par défaut).
export const PasswordInput = ({ className = "", plain = false, ...props }) => {
  const [show, setShow] = useState(false);
  const Field = plain ? "input" : Input;
  const label = show ? "Masquer le mot de passe" : "Afficher le mot de passe";
  return (
    <div className="relative">
      <Field {...props} type={show ? "text" : "password"} className={`${className} pr-12`} />
      <button type="button" onClick={() => setShow((s) => !s)} aria-label={label} title={label} aria-pressed={show}
        className="absolute right-0 top-1/2 -translate-y-1/2 w-11 h-11 flex items-center justify-center rounded-xl text-[#5B6B7A] hover:text-[#1F5FD1] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[#1F5FD1]"
        data-testid={`${props["data-testid"] || "password"}-toggle`}>
        {show ? <EyeOff className="w-5 h-5" /> : <Eye className="w-5 h-5" />}
      </button>
    </div>
  );
};
