import { ShieldAlert, Clock } from "lucide-react";

export const PendingAccount = ({ profile }) => {
  const rejected = profile.status === "REJECTED";
  return (
    <div className="max-w-xl mx-auto bg-white rounded-2xl border border-[#E2E8F0] p-8 text-center" data-testid="pending-account">
      <div className={`w-14 h-14 rounded-2xl mx-auto mb-4 flex items-center justify-center ${rejected ? "bg-[#FDECEC]" : "bg-[#FEF7E6]"}`}>
        {rejected ? <ShieldAlert className="w-7 h-7 text-[#C92A2A]" /> : <Clock className="w-7 h-7 text-[#9A6D00]" />}
      </div>
      <h1 className="font-heading text-2xl font-bold text-[#1A2E26]">{rejected ? "Inscription refusée" : "Compte en attente de validation"}</h1>
      <p className="text-[#5A6E65] mt-2">
        {rejected ? `Motif : ${profile.rejection_reason || "non précisé"}.`
          : `Merci ${profile.name}. Notre équipe vérifie votre numéro ONMG (${profile.onmg_number || "non renseigné"}) et votre justificatif. Vous recevrez un e-mail dès l'activation : votre profil apparaîtra alors dans l'annuaire et vous pourrez recevoir des patients.`}
      </p>
    </div>
  );
};
