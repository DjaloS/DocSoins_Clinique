import { Link } from "react-router-dom";
import { UserRound, Bell, Lock, ShieldCheck, HelpCircle, FileText, Mail } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { UserAvatar } from "@/components/UserAvatar";
import { titleName } from "@/lib/format";
import { MenuRow, MenuGroup, LogoutRow, APP_VERSION } from "@/components/MenuList";

const CH = { EMAIL: "E-mail", SMS: "SMS", WHATSAPP: "WhatsApp", PUSH: "Notification" };

// Profil patient : liste de lignes simples, liens d'aide et légaux, déconnexion.
export const ProfileMenu = () => {
  const { user } = useAuth();
  const channel = (user?.notify_channels || ["EMAIL"]).map((c) => CH[c] || c).join(", ");
  return (
    <div className="max-w-xl mx-auto space-y-4" data-testid="profile-menu">
      <div className="flex items-center gap-3">
        <UserAvatar user={user} size="w-12 h-12" testId="profile-menu-avatar" />
        <div className="min-w-0"><p className="font-heading font-bold text-[#0B3A5C] truncate" data-testid="profile-menu-name">{titleName(user?.name)}</p>
          <p className="text-xs text-[#5F7085] truncate" data-testid="profile-menu-email">{user?.email || user?.phone}</p></div>
      </div>
      <MenuGroup testId="profile-menu-main">
        <MenuRow to="/patient?tab=infos" icon={UserRound} label="Mes informations" testId="profile-row-infos" />
        {!user?.has_email && <MenuRow to="/patient?tab=email" icon={Mail} label="Ajouter un e-mail" badge="Conseillé" badgeTone="amber" testId="profile-row-add-email" />}
        <MenuRow to="/patient?tab=infos&focus=rappels" icon={Bell} label="Mes rappels" badge={channel} testId="profile-row-reminders" />
        <MenuRow to="/patient?tab=securite" icon={Lock} label="Double authentification" badge={user?.mfa_enabled ? "Activée" : "Désactivée"} badgeTone={user?.mfa_enabled ? "green" : "grey"} testId="profile-row-2fa" />
        <MenuRow to="/patient?tab=access" icon={ShieldCheck} label="Qui peut voir mon dossier" testId="profile-row-access" />
      </MenuGroup>
      <MenuGroup testId="profile-menu-help">
        <MenuRow to="/patient?tab=aide" icon={HelpCircle} label="Aide et questions" testId="profile-row-help" />
        <MenuRow to="/patient?tab=conditions" icon={FileText} label="Conditions et confidentialité" testId="profile-row-legal" />
        <LogoutRow testId="profile-logout" />
      </MenuGroup>
      <div className="text-center space-y-2 pt-1">
        <Link to="/patient?tab=delete" className="inline-flex items-center min-h-[44px] text-sm font-semibold text-[#B42318]" data-testid="profile-delete-account">Supprimer mon compte</Link>
        <p className="text-xs text-[#5F7085]" data-testid="profile-version">{APP_VERSION}</p>
      </div>
    </div>
  );
};
