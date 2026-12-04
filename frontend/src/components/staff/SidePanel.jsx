import { useEffect } from "react";
import { Sheet, SheetContent, SheetTitle, SheetDescription } from "@/components/ui/sheet";

// Panneau de droite commun au secrétariat (440 px, plein écran sur téléphone), avec « Fermer ».
export const SidePanel = ({ title, sub, onClose, footer, children, testId }) => {
  useEffect(() => { document.body.classList.add("panel-open"); return () => document.body.classList.remove("panel-open"); }, []);
  return (
    <Sheet open onOpenChange={(o) => !o && onClose()}>
      <SheetContent side="right" className="w-full sm:max-w-[440px] p-0 flex flex-col bg-white [&>button]:hidden text-[#0B3A5C]" data-testid={testId}>
        <div className="flex items-start justify-between gap-3 px-5 pt-5 pb-3">
          <div className="min-w-0"><SheetTitle className="text-[#0B3A5C] text-xl">{title}</SheetTitle>
            <SheetDescription className="text-[13px] text-[#5B6E85]" data-testid={`${testId}-sub`}>{sub}</SheetDescription></div>
          <button type="button" onClick={onClose} className="text-[13.5px] font-semibold text-[#5B6E85] min-h-[36px] shrink-0" data-testid={`${testId}-close`}>Fermer</button>
        </div>
        <div className="flex-1 overflow-y-auto px-5 pb-5 space-y-4">{children}</div>
        {footer && <div className="px-5 py-4 border-t border-[#E2E8F0] flex gap-2.5">{footer}</div>}
      </SheetContent>
    </Sheet>
  );
};

export const fieldCls = "w-full min-h-[44px] rounded-xl border-[1.5px] border-[#C4D2E4] bg-white px-3 text-[16px] md:text-sm focus:outline-none focus:border-[#1F5FD1]";
export const lblCls = "block text-[13px] font-semibold mb-1.5";
export const btnPrimary = "flex-1 min-h-[46px] rounded-xl bg-[#1F5FD1] text-white font-semibold disabled:opacity-50 hover:bg-[#1A52B8] transition-colors";
export const btnLine = "min-h-[46px] px-5 rounded-xl border border-[#DCE4EE] bg-white font-semibold hover:border-[#1F5FD1] transition-colors";
export const initials = (n) => (n || "?").split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join("");
export const dmy = (iso) => (iso ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}` : "");
export const isoOf = (d) => `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, "0")}-${String(d.getUTCDate()).padStart(2, "0")}`;
export const todayIso = () => new Date().toISOString().slice(0, 10);
export const intlMask = (m) => (m ? `+224 ${m}` : "");

const GENERIC = "Une erreur est survenue. Réessayez.";
const french = (s) => typeof s === "string" && s.length < 220 && /[éèàçùêâôî»«]|\b(le|la|les|de|du|des|votre|vous|ce|cette|un|une|est|pas)\b/i.test(s) && !/should|required|field|error|invalid|value|string|null|undefined|\b\d{3}\b/i.test(s);
// Erreur du serveur traduite : jamais de message brut (anglais, code, « Network Error »).
export const frError = (e) => {
  const d = e?.response?.data?.detail;
  if (french(d)) return d;
  if (french(d?.message)) return d.message;
  return GENERIC;
};
export const errBorder = (on) => (on ? "!border-2 !border-[#1F5FD1]" : "");
export const FieldErr = ({ msg, testId }) => (msg ? <p className="mt-1.5 flex items-center gap-1.5 text-[13px] font-semibold text-[#0B3A5C]" data-testid={testId}>
  <span className="w-4 h-4 rounded-full bg-[#1F5FD1] text-white text-[11px] font-bold flex items-center justify-center shrink-0">!</span>{msg}</p> : null);
export const ErrBox = ({ children, testId }) => (children ? <p className="rounded-xl bg-[#EAF1FD] border-l-[3px] border-[#1F5FD1] px-3.5 py-2.5 text-[13.5px] font-semibold text-[#0B3A5C]" data-testid={testId}>{children}</p> : null);
