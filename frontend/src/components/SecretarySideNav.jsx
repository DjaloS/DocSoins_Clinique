import { Link } from "react-router-dom";
import { Wallet, CalendarDays, Users, LayoutGrid, MessageSquare, ShieldCheck, FileText } from "lucide-react";
import { titleName } from "@/lib/format";
import { DocSoinsLogo, DOCSOINS_DARK } from "@/components/DocSoinsLogo";
import { useUnread, useNavInfo, SideBtn, CabinetCard, SideBottom } from "@/components/doctor/DoctorSideNav";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

export const SECRETARY_SECTIONS = [
  ["today", "Aujourd'hui", LayoutGrid], ["week", "Agenda", CalendarDays], ["patients", "Patients", Users], ["caisse", "Caisse", Wallet], ["docs", "Reçus", FileText], ["messages", "Messages", MessageSquare],
];

// Menu latéral de la secrétaire : même style que celui du médecin, mêmes accès qu'avant.
export const SecretarySideNav = ({ active, onGo, doctors, doctorId, setDoctorId }) => {
  const unread = useUnread();
  const info = useNavInfo();
  const S = Object.fromEntries(SECRETARY_SECTIONS.map(([k, l, I]) => [k, [l, I]]));
  const btn = (k, extra = {}) => <SideBtn key={k} k={k} label={S[k][0]} Icon={S[k][1]} active={active === k} onClick={() => onGo(k)} testId={`secretary-nav-${k}`} {...extra} />;
  return (
    <nav className="hidden md:flex flex-col fixed inset-y-0 left-0 z-40 w-60 bg-[#0B3A5C] px-3 py-[22px] gap-[3px] overflow-y-auto no-print" aria-label="Navigation principale" data-testid="secretary-side-nav">
      <Link to="/caisse" onClick={() => onGo("today")} className="text-[25px] ml-2.5 mb-[18px]" data-testid="secretary-side-logo"><DocSoinsLogo size="1em" {...DOCSOINS_DARK} /></Link>
      <CabinetCard info={info} />
      {doctors.length > 1 && (
        <Select value={doctorId} onValueChange={setDoctorId}>
          <SelectTrigger className="mb-2 h-11 bg-white/10 border-white/20 text-white" data-testid="cashier-doctor-select"><SelectValue placeholder="Médecin" /></SelectTrigger>
          <SelectContent>{doctors.map((d) => <SelectItem key={d.id} value={d.id}>{titleName(d.name)}</SelectItem>)}</SelectContent>
        </Select>
      )}
      <div className="mt-1" />
      {btn("today")}{btn("week")}{btn("patients")}{btn("caisse")}
      {btn("docs")}
      {unread.enabled && btn("messages", { badge: unread.count, sun: true })}
      <SideBtn k="securite" label="Sécurité" Icon={ShieldCheck} active={active === "securite"} onClick={() => onGo("securite")} testId="secretary-nav-security" />
      <SideBottom clinicLink={false} />
    </nav>
  );
};
