import { useEffect, useRef, useState } from "react";

// Barre du compte rendu : actions secondaires regroupées dans « Plus » (4 boutons visibles au maximum).
export const MoreActions = ({ children }) => {
  const [open, setOpen] = useState(false);
  const box = useRef(null);
  useEffect(() => {
    const off = (e) => { if (box.current && !box.current.contains(e.target) && !e.target.closest("[role=dialog],[role=alertdialog]")) setOpen(false); };
    document.addEventListener("mousedown", off);
    return () => document.removeEventListener("mousedown", off);
  }, []);
  return <div ref={box} className="relative">
    <button type="button" onClick={() => setOpen(!open)} aria-expanded={open} className="min-h-[44px] px-4 rounded-full border-[1.5px] border-[#DCE4EE] text-sm font-semibold text-[#0B3A5C] hover:bg-[#F4F6F9] transition-colors" data-testid="report-more-btn">Plus</button>
    {open && <div className="absolute bottom-full mb-2 right-0 sm:right-auto sm:left-0 z-40 w-[min(280px,calc(100vw-24px))] rounded-2xl bg-white border border-[#E3E9F0] shadow-xl p-2 flex flex-col gap-1.5 [&_button]:w-full" data-testid="report-more-menu">{children}</div>}
  </div>;
};
