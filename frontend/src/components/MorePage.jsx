import { MessageSquare, BarChart3, Building2, CreditCard, Lock, HelpCircle, FileText, BookOpen, Smartphone } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { UserAvatar } from "@/components/UserAvatar";
import { useUnread } from "@/components/doctor/DoctorSideNav";
import { titleName } from "@/lib/format";
import { MenuRow, MenuGroup, LogoutRow, APP_VERSION } from "@/components/MenuList";

// Menu « Plus » du médecin et du secrétariat (téléphone) : travail, compte, liens d'aide et légaux.
export const MorePage = ({ specialty, photo }) => {
  const { user } = useAuth();
  const unread = useUnread();
  const doc = user?.role === "doctor";
  const base = doc ? "/medecin?v=" : "/caisse?tab=";
  return (
    <div className="max-w-xl mx-auto space-y-5" data-testid="more-page">
      <div className="flex items-center gap-3">
        <UserAvatar user={{ ...user, avatar_url: photo || user?.avatar_url }} size="w-12 h-12" testId="more-avatar" />
        <div className="min-w-0"><p className="font-heading font-bold text-[#0B3A5C] truncate" data-testid="more-name">{titleName(user?.name)}</p>
          <p className="text-xs text-[#5F7085]">{doc ? specialty || "Médecin" : "Secrétariat"}</p></div>
      </div>
      <MenuGroup title="Mon travail" testId="more-work">
        {unread.enabled && <MenuRow to={`${base}messages${doc ? "&from=plus" : ""}`} icon={MessageSquare} label="Messages" badge={unread.count > 0 ? unread.count : null} badgeTone="amber" testId="more-messages" />}
        {doc && <MenuRow to="/medecin?v=stats&from=plus" icon={BarChart3} label="Statistiques" testId="more-stats" />}
        {doc && <MenuRow to="/medecin?v=cabinet" icon={Building2} label="Mon cabinet" testId="more-cabinet" />}
        {!doc && <MenuRow to="/caisse?tab=docs" icon={FileText} label="Documents" testId="more-docs" />}
        {!doc && <MenuRow to="/caisse?tab=journal" icon={BookOpen} label="Journal de caisse" testId="more-journal" />}
        {!doc && <MenuRow to="/caisse?tab=comptes" icon={Smartphone} label="Comptes en ligne" testId="more-online-accounts" />}
      </MenuGroup>
      <MenuGroup title="Mon compte" testId="more-account">
        {doc && <MenuRow to="/medecin?v=forfait" icon={CreditCard} label="Mon forfait" testId="more-plan" />}
        <MenuRow to={user?.role === "secretary" ? "/caisse?tab=securite" : "/securite"} icon={Lock} label="Sécurité" badge={user?.mfa_enabled ? "2FA activée" : "2FA désactivée"} badgeTone={user?.mfa_enabled ? "green" : "grey"} testId="more-security" />
        <MenuRow to={`${base}aide`} icon={HelpCircle} label="Aide et questions" testId="more-help" />
        <MenuRow to={`${base}conditions`} icon={FileText} label="Conditions et confidentialité" testId="more-legal" />
        <LogoutRow testId="more-logout" />
      </MenuGroup>
      <p className="text-center text-xs text-[#5F7085]" data-testid="more-version">{APP_VERSION}</p>
    </div>
  );
};
