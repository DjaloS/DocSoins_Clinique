import { useCallback, useEffect, useState } from "react";
import { ArrowRight } from "lucide-react";
import { toast } from "sonner";
import api from "@/lib/api";
import { clearDraft } from "@/lib/offlineQueue";
import { titleName } from "@/lib/format";
import { STEPS } from "@/components/consult/PatientBanner";
import { AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle } from "@/components/ui/alert-dialog";

// Consultations commencées et non terminées (brouillons enregistrés sur le serveur).
export const useConsultDrafts = (enabled = true) => {
  const [items, setItems] = useState([]);
  const load = useCallback(() => { if (enabled) api.get("/consult-drafts").then(({ data }) => setItems(data.items)).catch(() => {}); }, [enabled]);
  useEffect(() => { load(); }, [load]);
  return [items, load];
};

const hm = (iso) => { const d = new Date(iso); return `${d.getHours()} h ${String(d.getMinutes()).padStart(2, "0")}`; };

export const ResumeConsultCard = ({ d, userId, onResume, onDropped }) => {
  const [ask, setAsk] = useState(false);
  const step = Number(d.step) || 1;
  const drop = async () => {
    try { await api.delete(`/consult-drafts/${d.patient_id}`); await clearDraft(userId, d.patient_id).catch(() => {}); toast.success("Consultation abandonnée. Les documents déjà signés sont conservés."); onDropped(); }
    catch { toast.error("Impossible d'abandonner pour le moment. Réessayez."); }
  };
  return (
    <div className="rounded-[14px] border-2 border-[#1F5FD1] bg-[#F4F8FF] p-4 flex flex-col sm:flex-row sm:items-center gap-3" data-testid={`resume-consult-${d.patient_id}`}>
      <div className="flex-1 min-w-0">
        <p className="font-heading font-bold text-[#1F5FD1] flex items-center gap-2"><span className="w-2.5 h-2.5 rounded-full bg-[#1F5FD1] shrink-0" />Consultation en cours avec</p>
        <p className="font-heading font-bold text-[#1F5FD1] break-words" data-testid="resume-consult-name">{titleName(d.patient_name) || "Patient"}</p>
        <p className="text-sm text-[#5F7085]" data-testid="resume-consult-meta">Commencée à {hm(d.started_at)} · arrêtée à « {STEPS[step - 1][1]} » ({step} sur 8) · tout est enregistré</p>
      </div>
      <div className="grid grid-cols-2 sm:flex gap-2 shrink-0">
        <button type="button" onClick={() => setAsk(true)} className="min-h-[44px] px-4 rounded-xl border border-[#F3C1BC] bg-white text-[#B42318] text-sm font-semibold" data-testid="resume-consult-abandon">Abandonner</button>
        <button type="button" onClick={() => onResume(d)} className="min-h-[44px] px-4 rounded-xl bg-[#1F5FD1] hover:bg-[#184FB0] text-white text-sm font-semibold inline-flex items-center justify-center gap-1.5" data-testid="resume-consult-resume">Reprendre<ArrowRight className="w-4 h-4" /></button>
      </div>
      <AlertDialog open={ask} onOpenChange={setAsk}>
        <AlertDialogContent data-testid="resume-abandon-dialog">
          <AlertDialogHeader>
            <AlertDialogTitle>Abandonner cette consultation ?</AlertDialogTitle>
            <AlertDialogDescription>La saisie en cours avec {titleName(d.patient_name) || "ce patient"} sera supprimée. Les ordonnances et documents déjà signés sont conservés.</AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel data-testid="resume-abandon-no">Garder</AlertDialogCancel>
            <AlertDialogAction onClick={drop} className="bg-[#B42318] hover:bg-[#8F1C13]" data-testid="resume-abandon-yes">Oui, abandonner</AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
};
