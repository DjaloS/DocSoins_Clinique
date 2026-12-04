import { useState } from "react";
import { toast } from "sonner";
import { Info, Lock, Search } from "lucide-react";
import api from "@/lib/api";
import { errText, fmtTime } from "@/lib/clinic";
import { Card, useBusy, useLoad, Waiting } from "@/components/clinic/ClinicUi";
import { Sheet, SheetContent, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Switch } from "@/components/ui/switch";
import { BTN_BLUE, BTN_LINE, DaySelect, days, KIND_TAG, Tag } from "@/components/clinic/NurseKit";
import { ShowMore, Useful, usePagedList } from "@/components/common/ShowWhenUseful";

const SEL = "min-h-[44px] rounded-xl border border-[#DCE4EE] bg-white px-3 text-sm text-[#0B3A5C]";
const TH = "text-left font-semibold text-[#0B3A5C] px-3 py-2";

const Access = ({ m, labels, base, validateNote, onClose, onSaved }) => {
  const [t, setT] = useState(m.tabs);
  const [busy, run] = useBusy();
  const save = () => run(() => api.put(`${base}/team/${m.id}/tabs`, t).then(() => { toast.success("Accès enregistrés"); onSaved(); onClose(); }).catch((e) => toast.error(errText(e))));
  return <Sheet open onOpenChange={(o) => !o && onClose()}><SheetContent className="w-full sm:max-w-md overflow-y-auto space-y-4" data-testid="team-access-panel">
    <SheetHeader><SheetTitle className="text-[#0B3A5C] text-2xl">Accès de {m.name}</SheetTitle><p className="text-sm text-[#5F7085]">{m.function} · délégation du responsable</p></SheetHeader>
    <p className="text-sm text-[#34506B]">Choisissez les espaces accessibles à ce membre.</p>
    <div className="rounded-xl border border-[#E3E9F0] divide-y divide-[#EEF2F6]">
      {Object.entries(labels).map(([k, l]) => <label key={k} className="flex items-center justify-between gap-3 p-3"><span className="font-semibold text-[#0B3A5C]">{l}</span>
        <Switch checked={t[k]} onCheckedChange={(v) => setT({ ...t, [k]: v })} data-testid={`team-access-${k}`} /></label>)}
      <div className="flex items-center justify-between gap-3 p-3 opacity-70"><span><b className="text-[#0B3A5C]">Équipe</b><span className="block text-[12.5px] text-[#5F7085]">Jamais délégable</span></span>
        <Switch checked={false} disabled data-testid="team-access-equipe" /></div>
      {validateNote && <div className="flex items-center justify-between gap-3 p-3 opacity-70"><span><b className="text-[#0B3A5C]">Valider les résultats</b><span className="block text-[12.5px] text-[#5F7085]">Jamais délégable</span></span>
        <Switch checked={false} disabled data-testid="team-access-valider" /></div>}
    </div>
    <p className="flex items-center gap-2 rounded-xl bg-[#F4F6F8] px-3 py-3 text-sm text-[#34506B]"><Lock className="w-4 h-4 shrink-0" /><span><b className="text-[#0B3A5C]">Rôle et habilitations supérieures</b> : gérés par la direction</span></p>
    <p className="text-[12.5px] text-[#5F7085]">Ces réglages concernent uniquement ce membre. Modification tracée avec le nom du responsable et l&apos;heure.
      {m.nurse_tabs_by && ` Dernière modification : ${m.nurse_tabs_by}, ${fmtTime(m.nurse_tabs_at)}.`}</p>
    <div className="flex gap-2"><button type="button" onClick={onClose} className={`${BTN_LINE} flex-1`} data-testid="team-access-cancel">Annuler</button>
      <button type="button" disabled={busy} onClick={save} className={`${BTN_BLUE} flex-1`} data-testid="team-access-save">Enregistrer les accès</button></div>
  </SheetContent></Sheet>;
};

const Members = ({ data, onActivity, onAccess }) => <div className="overflow-x-auto rounded-xl border border-[#E3E9F0]"><table className="w-full min-w-[640px] text-sm">
  <thead className="bg-[#F4F6F8]"><tr><th className={TH}>Membre</th><th className={TH}>Fonction</th><th className={TH}>Statut du compte</th><th className={TH}>Actions aujourd&apos;hui</th><th className={TH}>Détail</th></tr></thead>
  <tbody>{data.members.map((m) => <tr key={m.id} className="border-t border-[#EEF2F6]" data-testid={`team-member-${m.id}`}>
    <td className="px-3 py-2 font-bold text-[#0B3A5C]">{m.name}</td><td className="px-3 py-2 text-[#34506B]">{m.level === "responsable" ? "Responsable" : m.function || "Agent"}</td>
    <td className="px-3 py-2"><Tag c={m.status === "ACTIVE" ? "green" : "grey"}>{m.status === "ACTIVE" ? "● Actif" : "Suspendu"}</Tag></td>
    <td className="px-3 py-2 text-[#0B3A5C]" data-testid={`team-today-${m.id}`}>{m.today}</td>
    <td className="px-3 py-2"><div className="flex flex-wrap gap-2"><button type="button" onClick={() => onActivity(m.id)} className={`${BTN_BLUE} min-h-[36px] px-3`} data-testid={`team-activity-${m.id}`}>Voir l&apos;activité</button>
      {!m.self && m.level !== "responsable" && <button type="button" onClick={() => onAccess(m)} className={`${BTN_LINE} min-h-[36px] px-3`} data-testid={`team-manage-${m.id}`}>Gérer les accès</button>}</div></td>
  </tr>)}</tbody></table></div>;

const Journal = ({ data, f, setF, base }) => {
  const j = usePagedList((offset, limit) => api.get(`${base}/team/journal`, { params: { day: f.day, member: f.member || undefined, kind: f.kind || undefined, q: f.q, offset, limit } }).then((r) => r.data),
    JSON.stringify(f));
  return <div className="space-y-3">
  <div className="flex flex-wrap gap-2"><DaySelect value={f.day} onChange={(day) => setF({ ...f, day })} testId="journal-day" />
    <select value={f.member} onChange={(e) => setF({ ...f, member: e.target.value })} className={SEL} data-testid="journal-member"><option value="">Tous les membres</option>{data.members.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}</select>
    <select value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })} className={SEL} data-testid="journal-kind"><option value="">Toutes les actions</option>{Object.entries(data.kinds).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
    <label className={`${SEL} flex items-center gap-2 flex-1 min-w-[180px]`}><Search className="w-4 h-4 text-[#5F7085]" /><input value={f.q} onChange={(e) => setF({ ...f, q: e.target.value })} placeholder="Patient ou visite, ex. Diallo" className="w-full outline-none" data-testid="journal-search" /></label></div>
  {j.items && !j.items.length && <p className="text-[#34506B]" data-testid="journal-empty">Aucune action sur cette période</p>}
  <Useful when={j.items}><div className="overflow-x-auto rounded-xl border border-[#E3E9F0]"><table className="w-full min-w-[560px] text-sm">
    <thead className="bg-[#F4F6F8]"><tr><th className={TH}>Heure</th><th className={TH}>Personne</th><th className={TH}>Patient / visite</th><th className={TH}>Action</th></tr></thead>
    <tbody>{(j.items || []).map((j, i) => <tr key={i} className="border-t border-[#EEF2F6]" data-testid={`journal-row-${i}`}><td className="px-3 py-2 text-[#0B3A5C]">{j.hm}</td><td className="px-3 py-2 text-[#34506B]">{j.user_name}</td>
      <td className="px-3 py-2 text-[#34506B]">{j.patient_name}{j.tracking_number && ` · ${j.tracking_number}`}</td><td className="px-3 py-2"><Tag c={KIND_TAG[j.kind]}>{j.label}</Tag></td></tr>)}
    </tbody></table></div>
  <ShowMore shown={(j.items || []).length} total={j.total} onMore={j.more} busy={j.busy} testId="journal-more" /></Useful>
</div>;
};

export const NurseTeam = ({ base = "/clinic/nursing", journalTitle = "Journal de l'infirmerie", validateNote = false }) => {
  const [f, setF] = useState({ day: days()[0][0], member: "", kind: "", q: "" });
  const [acc, setAcc] = useState(null);
  const { data, err, load } = useLoad(() => api.get(`${base}/team`).then((r) => r.data).catch((e) => { if (e?.response?.status === 403) return { forbidden: true }; throw e; }), []);
  if (data?.forbidden) return <p className="text-[#34506B]" data-testid="nurse-team-forbidden">Accès réservé au responsable</p>;
  if (!data) return <Waiting data={data} err={err} load={load} />;
  return (
    <div className="space-y-5" data-testid="nurse-team">
      <Card className="space-y-4"><div><h1 className="font-heading text-3xl font-bold text-[#0B3A5C]">Équipe · {data.label}</h1><p className="text-[#34506B]">Membres habilités et traçabilité des actions.</p></div>
        <div className="flex flex-wrap gap-2"><span className="rounded-xl bg-[#F4F6F8] px-3 py-2 text-sm font-bold text-[#0B3A5C]" data-testid="nurse-team-seats">{data.seats.used} place{data.seats.used > 1 ? "s" : ""} utilisée{data.seats.used > 1 ? "s" : ""} sur {data.seats.limit}</span>
          <span className="flex items-center gap-2 rounded-xl bg-[#EEF3FC] px-3 py-2 text-sm text-[#34506B]"><Info className="w-4 h-4 shrink-0 text-[#1F5FD1]" />Les comptes sont gérés par la direction. Le responsable compte dans les places.</span></div>
        <Members data={data} onActivity={(member) => setF({ ...f, member })} onAccess={setAcc} /></Card>
      <Card className="space-y-3" testId="nurse-journal"><div className="flex flex-wrap items-center gap-3"><h2 className="font-heading text-2xl font-bold text-[#0B3A5C]">{journalTitle}</h2>
        <Useful when={data.actions_today}><span className="rounded-full bg-[#EEF2F6] px-3 py-1 text-sm font-semibold text-[#0B3A5C]" data-testid="journal-total">{data.actions_today} action{data.actions_today > 1 ? "s" : ""} aujourd&apos;hui</span></Useful></div>
        <Journal data={data} f={f} setF={setF} base={base} /></Card>
      <p className="text-[12.5px] text-[#5F7085]">Affichage limité aux informations autorisées pour votre profil.</p>
      {acc && <Access m={acc} labels={data.tab_labels} base={base} validateNote={validateNote} onClose={() => setAcc(null)} onSaved={load} />}
    </div>
  );
};
