import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { useAuth } from "@/context/AuthContext";
import { Dialog, DialogContent, DialogTitle, DialogDescription } from "@/components/ui/dialog";

const STEPS = [
  ["Retrouvez le patient", "Depuis Aujourd'hui, l'agenda ou la recherche en haut de l'écran.", "today"],
  ["Consultez", "Constantes, diagnostic, ordonnance et compte rendu, dans le même écran, étape par étape.", "patients"],
  ["Signez", "Relisez puis signez. Une modification ultérieure crée une nouvelle version, l'ancienne reste visible.", "docs"],
  ["Encaissez", "Notez le paiement : DocSoins calcule le reste dû et la monnaie à rendre, et crée le reçu.", "caisse"],
];
const URL = { doctor: (k) => `/medecin?v=${k}`, secretary: (k) => (k === "today" ? "/caisse" : `/caisse?tab=${k}`) };
const isTyping = (e) => /^(INPUT|TEXTAREA|SELECT)$/.test(e.target?.tagName) || e.target?.isContentEditable;

// Fenêtre « Votre journée en 4 gestes » et raccourci N (nouveau rendez-vous).
export const HelpDialog = () => {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  useEffect(() => {
    const show = () => setOpen(true);
    const key = (e) => {
      if (e.key.toLowerCase() !== "n" || e.ctrlKey || e.metaKey || e.altKey || isTyping(e) || document.querySelector("[role='dialog'],[role='alertdialog']")) return;
      e.preventDefault();
      window.dispatchEvent(new Event("docsoins:new-appt"));
    };
    window.addEventListener("docsoins:help", show);
    window.addEventListener("keydown", key);
    return () => { window.removeEventListener("docsoins:help", show); window.removeEventListener("keydown", key); };
  }, []);
  const to = URL[user?.role] || URL.doctor;
  const support = () => {
    const n = (process.env.REACT_APP_SUPPORT_WHATSAPP || "").replace(/\D/g, "");
    if (n) window.open(`https://wa.me/${n}`, "_blank", "noopener"); else toast.info("Numéro WhatsApp du support à renseigner.");
  };
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogContent className="w-[calc(100%-32px)] max-w-[600px] rounded-[20px] p-[22px] gap-3.5 font-[Poppins] text-[#0B3A5C] [&>button]:hidden" data-testid="help-dialog">
        <div className="flex items-center">
          <DialogTitle className="text-xl font-semibold">Votre journée en 4 gestes</DialogTitle>
          <button type="button" onClick={() => setOpen(false)} className="ml-auto min-h-[36px] px-1 text-sm font-semibold text-[#5B6E85] hover:text-[#0B3A5C]" data-testid="help-close">Fermer</button>
        </div>
        <DialogDescription className="sr-only">Les quatre gestes de la journée et les raccourcis clavier.</DialogDescription>
        {STEPS.map(([t, d, k], i) => (
          <div key={k} className="flex items-start gap-3.5" data-testid={`help-step-${i + 1}`}>
            <span className="w-8 h-8 rounded-full bg-[#1F5FD1] text-white font-bold flex items-center justify-center shrink-0">{i + 1}</span>
            <div><b className="font-semibold">{t}</b><p className="text-sm text-[#5B6E85]">{d}</p></div>
            <button type="button" onClick={() => { setOpen(false); navigate(to(k)); }} className="ml-auto min-h-[36px] px-1 text-sm font-semibold text-[#1F5FD1] hover:text-[#0B3A5C] whitespace-nowrap" data-testid={`help-step-${i + 1}-go`}>Voir</button>
          </div>
        ))}
        <div className="flex flex-wrap gap-x-[18px] gap-y-2 rounded-xl bg-[#F4F8FF] px-3.5 py-3 text-[13.5px]" data-testid="help-shortcuts">
          <span><b>Ctrl K</b> rechercher un patient</span><span><b>N</b> nouveau rendez-vous</span><span><b>Échap</b> fermer une fenêtre</span>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <span className="flex-[1_1_220px] text-[13.5px] text-[#5B6E85]">Une question ? Notre équipe répond sur WhatsApp, du lundi au samedi.</span>
          <button type="button" onClick={support} className="min-h-[44px] px-4 rounded-xl border-[1.5px] border-[#C4D2E4] bg-white text-sm font-semibold hover:border-[#1F5FD1] transition-colors" data-testid="help-support">Écrire au support</button>
          <button type="button" onClick={() => setOpen(false)} className="min-h-[44px] px-4 rounded-xl bg-[#1F5FD1] text-white text-sm font-semibold shadow-[0_6px_14px_rgba(31,95,209,.25)] hover:bg-[#1A52B8] transition-colors" data-testid="help-ok">Compris</button>
        </div>
      </DialogContent>
    </Dialog>
  );
};
