import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Bell, ChevronDown, LogOut, Menu, Search, X } from "lucide-react";
import api from "@/lib/api";
import { titleName } from "@/lib/format";
import { useAuth } from "@/context/AuthContext";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { Card, ErrorText, useLoad, Waiting } from "@/components/clinic/ClinicUi";
import { NurseRoom } from "@/components/clinic/NurseRoom";
import { NurseMessages } from "@/components/clinic/NurseMessages";
import { NurseTeam } from "@/components/clinic/NurseTeam";
import { H1, ini, sx, Tag } from "@/components/clinic/NurseKit";

const Badge = ({ n }) => (n ? <span className="ml-auto min-w-[24px] h-6 px-1.5 rounded-full bg-[#F2A516] text-[#0B3A5C] text-[12.5px] font-bold flex items-center justify-center">{n}</span> : null);
export const LABELS = { salle: "Salle de soins", patients: "Patients", messages: "Messages", equipe: "Équipe" };

const roleOf = (me) => me.function || (me.level === "responsable" ? "Infirmier responsable" : "Infirmier");

export const Side = ({ me, pages, page, go, badges, open, setOpen, onLogout, labels = LABELS, place, extra }) => (
  <nav className={`${open ? "flex" : "hidden"} md:flex flex-col fixed inset-y-0 left-0 z-40 w-64 bg-[#0B3A5C] px-3 py-5 gap-1.5 overflow-y-auto`} aria-label="Navigation infirmier" data-testid="nurse-side-nav">
    <div className="flex items-center justify-between px-2 mb-3"><span className="font-heading text-2xl font-bold text-white" data-testid="nurse-logo">DocSoins</span>
      <button type="button" className="md:hidden text-white min-h-[44px] min-w-[44px] flex items-center justify-center" onClick={() => setOpen(false)} aria-label="Fermer le menu" data-testid="nurse-menu-close"><X className="w-5 h-5" /></button></div>
    <div className="rounded-2xl bg-white/10 px-4 py-3 mb-3"><p className="font-heading font-bold text-white">{me.active.name}</p><p className="text-[13px] text-white/80" data-testid="nurse-clinic-address">{place || me.active.district || me.active.city}</p></div>
    {pages.map((k) => <button key={k} type="button" onClick={() => { go(k); setOpen(false); }} data-testid={`nurse-nav-${k}`}
      className={`flex items-center min-h-[48px] px-4 rounded-xl text-[15px] text-left transition-colors ${page === k ? "bg-white/15 text-white font-bold border-l-4 border-[#F2A516]" : "text-white/85 hover:bg-white/10"}`}>
      {labels[k]}<Badge n={badges[k]} /></button>)}
    {extra && <div className="mt-auto flex flex-col gap-1.5 pt-4">{extra.map(([k, l, fn]) => <button key={k} type="button" onClick={() => { fn(); setOpen(false); }} data-testid={`nurse-nav-${k}`}
      className="flex items-center min-h-[48px] px-4 rounded-xl text-[15px] text-left text-white/85 hover:bg-white/10">{l}</button>)}</div>}
    <button type="button" onClick={onLogout} className={`${extra ? "" : "mt-auto "}flex items-center justify-center gap-2 min-h-[48px] rounded-xl border-t border-white/15 text-white/90 font-semibold hover:bg-white/10`} data-testid="nurse-logout-side"><LogOut className="w-4 h-4" />{extra ? "Déconnexion" : "Se déconnecter"}</button>
  </nav>
);

export const Top = ({ me, q, setQ, bell, onBell, setOpen, onLogout, role }) => {
  const [online, setOnline] = useState(navigator.onLine);
  useEffect(() => { const a = () => setOnline(true), b = () => setOnline(false); window.addEventListener("online", a); window.addEventListener("offline", b); return () => { window.removeEventListener("online", a); window.removeEventListener("offline", b); }; }, []);
  return (
    <header className="sticky top-0 z-30 bg-white border-b border-[#E3E9F0] px-3 md:px-6 py-3 flex flex-wrap items-center gap-2 md:gap-4" data-testid="nurse-top-bar">
      <button type="button" className="md:hidden min-h-[44px] min-w-[44px] flex items-center justify-center" onClick={() => setOpen(true)} aria-label="Ouvrir le menu" data-testid="nurse-menu-open"><Menu className="w-6 h-6 text-[#0B3A5C]" /></button>
      <label className="order-last sm:order-none basis-full sm:basis-auto flex-1 min-w-0 flex items-center gap-2 rounded-xl bg-[#F4F6F8] px-3 min-h-[44px]"><Search className="w-4 h-4 text-[#5F7085] shrink-0" />
        <input className="w-full min-w-0 bg-transparent outline-none text-sm" placeholder={role ? "Rechercher un patient (ex. Kourouma)" : "Rechercher un patient, ex. Kourouma"} value={q} onChange={(e) => setQ(e.target.value)} data-testid="nurse-search" /></label>
      <span className={`ml-auto sm:ml-0 inline-flex rounded-full px-3 py-1 text-[13px] font-semibold whitespace-nowrap ${online ? "bg-[#E8EEF9] text-[#1A52B8]" : "bg-[#FDE8E8] text-[#B42318]"}`} data-testid="nurse-online">● {online ? "En ligne" : "Hors ligne"}</span>
      <button type="button" onClick={onBell} className="relative min-h-[44px] min-w-[44px] flex items-center justify-center" aria-label="Notifications" data-testid="nurse-bell"><Bell className="w-6 h-6 text-[#F2A516]" />
        {bell > 0 && <span className="absolute top-0.5 right-0 min-w-[20px] h-5 px-1 rounded-full bg-[#B42318] text-white text-[11px] font-bold flex items-center justify-center" data-testid="nurse-bell-count">{bell}</span>}</button>
      <DropdownMenu><DropdownMenuTrigger asChild><button type="button" className="text-right min-h-[44px]" data-testid="nurse-user-menu"><p className="flex items-center justify-end gap-1 font-semibold text-[#0B3A5C] text-sm whitespace-nowrap" data-testid="nurse-user-name">{me.user_name}<ChevronDown className="w-4 h-4" /></p>
        <p className="text-[12.5px] text-[#5F7085] whitespace-nowrap">{role || roleOf(me)}</p></button></DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="w-56"><DropdownMenuLabel><span className="block text-[#0B3A5C]">{titleName(me.user_name)}</span><span className="block text-[12.5px] font-normal text-[#5F7085]">{role || roleOf(me)}</span></DropdownMenuLabel>
          <DropdownMenuSeparator /><DropdownMenuItem onSelect={onLogout} className="text-[#B42318] font-semibold cursor-pointer" data-testid="nurse-logout-top"><LogOut className="w-4 h-4 mr-2" />Se déconnecter</DropdownMenuItem></DropdownMenuContent></DropdownMenu>
    </header>
  );
};

const Patients = ({ items, q }) => {
  const s = q.toLowerCase();
  const pts = [...new Map(items.map((x) => [x.visit_id, x])).values()].filter((x) => !s || (x.patient_name || "").toLowerCase().includes(s) || (x.tracking_number || "").includes(s));
  const todo = (id) => items.filter((x) => x.visit_id === id);
  return <div className="space-y-5" data-testid="nurse-patients"><H1 sub="Patients autorisés de l'infirmerie aujourd'hui">Patients</H1>
    {!pts.length && <p className="text-[#34506B]" data-testid="nurse-patients-empty">Aucun patient en cours</p>}
    {pts.length > 0 && <Card>{pts.map((x) => <div key={x.visit_id} className="flex flex-wrap items-center gap-3 py-3 border-b border-[#EEF2F6] last:border-0" data-testid={`nurse-patient-${x.visit_id}`}>
      <span className="w-10 h-10 rounded-full bg-[#EEF3FC] text-[#1A52B8] text-sm font-bold flex items-center justify-center">{ini(x.patient_name)}</span>
      <div className="flex-1 min-w-[200px]"><p className="flex flex-wrap gap-2 items-center"><b className="text-[#0B3A5C]">{titleName(x.patient_name)}</b>{x.allergies.length > 0 && <Tag c="red">Allergie : {x.allergies.join(", ")}</Tag>}</p>
        <p className="text-[13px] text-[#5F7085]">{[sx(x.sex), x.age !== null && x.age !== undefined && `${x.age} ans`, x.doctor_name, `n° ${x.tracking_number}`].filter(Boolean).join(" · ")}</p></div>
      <div className="flex flex-wrap gap-1.5">{todo(x.visit_id).some((t) => t.kind === "prep") && <Tag c="blue">À préparer</Tag>}
        {todo(x.visit_id).some((t) => t.kind === "care") && <Tag c="orange">{todo(x.visit_id).filter((t) => t.kind === "care").length} soin(s) à réaliser</Tag>}</div>
    </div>)}</Card>}</div>;
};

// Espace infirmier de la clinique : présentation du Cabinet, menus réglés par le responsable.
export const NurseShell = ({ me }) => {
  const head = me.level === "responsable";
  const tabs = Object.fromEntries(["salle", "patients", "messages"].map((k) => [k, head || (me.nurse_tabs || {})[k] !== false]));
  const pages = [...Object.keys(tabs).filter((k) => tabs[k]), ...(head ? ["equipe"] : [])];
  const [page, setPage] = useState(pages[0]);
  const [q, setQ] = useState("");
  const [tab, setTab] = useState("all");
  const [open, setOpen] = useState(false);
  const room = useLoad(() => (tabs.salle || tabs.patients ? api.get("/clinic/nursing/room").then((r) => r.data) : Promise.resolve(null)), [], 20000);
  const msgs = useLoad(() => (tabs.messages ? api.get("/clinic/nursing/messages").then((r) => r.data) : Promise.resolve({ items: [], unread: 0 })), [], 30000);
  const unread = msgs.data?.unread || 0;
  const reloadMsgs = () => { msgs.load(); room.load(); };
  const see = (m) => { setQ(m.patient_name || ""); setTab(m.category === "prep" ? "prep" : "care"); setPage("salle"); };
  const typing = (v) => { setQ(v); if (v && !["salle", "patients"].includes(page)) setPage(tabs.salle ? "salle" : "patients"); };
  const r = room.data;
  const { logout } = useAuth();
  const navigate = useNavigate();
  const editing = useRef(false);
  const onLogout = async () => {
    if (editing.current && !window.confirm("Des constantes ne sont pas validées. Se déconnecter quand même ?")) return;
    await logout();
    navigate("/login", { replace: true });
  };
  return (
    <div className="min-h-screen bg-[#F4F6F8]" data-testid="nurse-space">
      <Side me={me} pages={pages} page={page} go={setPage} badges={{ salle: r ? r.counts.to_prepare + r.counts.care_todo : 0, messages: unread }} open={open} setOpen={setOpen} onLogout={onLogout} />
      {open && <button type="button" className="md:hidden fixed inset-0 z-30 bg-black/40" aria-label="Fermer le menu" onClick={() => setOpen(false)} data-testid="nurse-menu-overlay" />}
      <div className="md:pl-64 min-w-0">
        <Top me={me} q={q} setQ={typing} bell={unread} onBell={() => tabs.messages && setPage("messages")} setOpen={setOpen} onLogout={onLogout} />
        <main className="px-3 md:px-6 py-6 max-w-[1200px] min-w-0">
          {!pages.length && <Card testId="nurse-no-access"><p className="text-[#34506B]">Aucun espace n&apos;est ouvert pour votre compte. Contactez le responsable de l&apos;infirmerie.</p></Card>}
          {["salle", "patients"].includes(page) && (!r ? <Waiting data={r} err={room.err} load={room.load} /> : <>
            {room.err && <ErrorText>{room.err}</ErrorText>}
            {page === "salle" ? <NurseRoom q={q} data={r} load={room.load} tab={tab} setTab={setTab} canMsg={tabs.messages} onMessages={() => setPage("messages")} onEditing={(v) => { editing.current = v; }} /> : <Patients items={r.items} q={q} />}</>)}
          {page === "messages" && (msgs.data ? <NurseMessages data={msgs.data} reload={reloadMsgs} onSee={see} /> : <Waiting data={msgs.data} err={msgs.err} load={msgs.load} />)}
          {page === "equipe" && (head ? <NurseTeam /> : <p className="text-[#34506B]" data-testid="nurse-team-forbidden">Accès réservé au responsable</p>)}
        </main>
      </div>
    </div>
  );
};
