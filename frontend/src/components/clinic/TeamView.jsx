import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Users, ShieldCheck, Layers } from "lucide-react";
import api from "@/lib/api";
import { errText, fmtDateTime, seatsTxt } from "@/lib/clinic";
import { Btn, Card, ErrorText, INPUT } from "@/components/clinic/ClinicUi";
import { InviteDialog, SeatAskDialog } from "@/components/clinic/TeamDialogs";

const TH = "text-left text-[12.5px] font-semibold text-[#5F7085] py-2.5 pr-4";
const TD = "py-3 pr-4 align-top text-sm text-[#34506B]";
const Pill = ({ children, muted, testId }) => <span className={`inline-block rounded-lg px-2.5 py-1 text-[12.5px] font-semibold ${muted ? "bg-[#F1F3F5] text-[#5F7085]" : "bg-[#EEF3FC] text-[#1A52B8]"}`} data-testid={testId}>{children}</span>;
const Link = ({ children, ...p }) => <button type="button" className="min-h-[44px] mr-4 text-sm font-semibold text-[#1F5FD1] hover:underline" {...p}>{children}</button>;

const Stat = ({ label, value, hint, Icon, testId }) => (
  <Card testId={testId} className="space-y-2">
    <div className="flex items-start justify-between"><p className="text-sm text-[#34506B]">{label}</p><Icon className="w-5 h-5 text-[#1F5FD1]" aria-hidden="true" /></div>
    <p className="font-heading text-3xl font-bold text-[#0B3A5C]">{value}</p><p className="text-[12.5px] text-[#5F7085]">{hint}</p>
  </Card>
);

const Delegation = ({ d, onDone }) => {
  const save = (k) => api.put("/clinic/team/delegation", { ...d.delegation, [k]: !d.delegation[k] }).then(() => { toast.success("Droits de l'administratrice enregistrés"); onDone(); }).catch((e) => toast.error(errText(e)));
  return <div className="flex flex-wrap gap-4 pt-3" data-testid="team-delegation">{Object.entries(d.delegation_labels).map(([k, label]) =>
    <label key={k} className="flex items-center gap-2 text-sm text-[#34506B] min-h-[44px]"><input type="checkbox" checked={!!d.delegation[k]} onChange={() => save(k)} data-testid={`team-delegation-${k}`} />{label}</label>)}</div>;
};

const Direction = ({ d, onDone }) => {
  const dir = d.members.filter((m) => m.roles.includes("directeur") || m.roles.includes("administratrice"));
  const what = (m) => (m.roles.includes("directeur") ? "Toutes les équipes, les comptes, les droits, le journal"
    : `Par délégation : ${Object.entries(d.delegation_labels).filter(([k]) => d.delegation[k]).map(([, l]) => l.toLowerCase()).join(", ") || "rien"}. Droits réglés par le directeur, sans contenu médical`);
  return (
    <Card testId="team-direction">
      <h2 className="font-heading text-lg font-bold text-[#0B3A5C]">Direction</h2>
      <p className="text-[13px] text-[#5F7085] mb-2">Le directeur gère toutes les équipes. L&apos;administratrice agit sous son autorité, dans les droits qu&apos;il lui donne, sans voir le contenu médical.</p>
      <div className="overflow-x-auto"><table className="w-full min-w-[620px]"><thead><tr><th className={TH}>Personne</th><th className={TH}>Rôle</th><th className={TH}>Ce qu&apos;elle gère</th><th className={TH}>État</th></tr></thead>
        <tbody>{dir.map((m) => <tr key={m.id} className="border-t border-[#EEF2F6]" data-testid={`team-direction-${m.id}`}>
          <td className={`${TD} font-semibold text-[#0B3A5C]`}>{m.name}</td><td className={TD}>{m.roles.includes("directeur") ? "Directeur" : "Administratrice, sous le directeur"}</td>
          <td className={TD}>{what(m)}</td><td className={TD}><Pill muted={m.status !== "ACTIVE"}>{m.status === "ACTIVE" ? "Actif" : "Suspendu"}</Pill></td></tr>)}</tbody></table></div>
      {d.is_director && <><p className="text-[13px] font-semibold text-[#0B3A5C] pt-3">Droits de l&apos;administratrice</p><Delegation d={d} onDone={onDone} /></>}
    </Card>
  );
};

const Services = ({ d, onCreate, onAsk }) => (
  <Card testId="team-services">
    <h2 className="font-heading text-lg font-bold text-[#0B3A5C]">Services</h2>
    <p className="text-[13px] text-[#5F7085] mb-2">Le responsable compte dans les places du service. Une invitation envoyée occupe déjà une place.</p>
    <div className="overflow-x-auto"><table className="w-full min-w-[620px]"><thead><tr><th className={TH}>Service</th><th className={TH}>Responsable</th><th className={TH}>Places utilisées</th><th className={TH}>Action</th></tr></thead>
      <tbody>{d.services.map((s) => <tr key={s.key} className="border-t border-[#EEF2F6]" data-testid={`team-service-${s.key}`}>
        <td className={TD}><p className="font-semibold text-[#0B3A5C]">{s.label}</p><p className="text-[12.5px] text-[#5F7085]">{s.sub}</p></td>
        <td className={TD}>{s.lead || "Aucun"}</td><td className={TD}><Pill testId={`team-service-seats-${s.key}`}>{seatsTxt(s.used, s.limit)}</Pill></td>
        <td className={TD}>{!d.can_manage ? null : s.used < s.limit ? <Btn onClick={() => onCreate(s.key)} data-testid={`team-service-create-${s.key}`}>Créer un compte</Btn>
          : s.request ? <Pill muted testId={`team-service-asked-${s.key}`}>Demande envoyée ({s.request.wanted})</Pill>
            : <Link onClick={() => onAsk(s)} data-testid={`team-service-ask-${s.key}`}>Demander une augmentation</Link>}</td></tr>)}</tbody></table></div>
  </Card>
);

// Médecin : spécialité et signature (facultative) des documents.
const DoctorExtra = ({ m, save }) => {
  const [spec, setSpec] = useState(m.specialty || "");
  const onFile = (e) => {
    const f = e.target.files?.[0];
    if (!f) return;
    if (f.type !== "image/png" || f.size > 200000) { toast.error("Signature : image PNG de 200 Ko au plus."); return; }
    const rd = new FileReader();
    rd.onload = () => save({ signature_png: rd.result });
    rd.readAsDataURL(f);
  };
  return (
    <div className="flex flex-wrap items-center gap-2 pb-2" data-testid={`clinic-member-extra-${m.id}`}>
      <input className={`${INPUT} w-56`} placeholder="Spécialité" value={spec} onChange={(e) => setSpec(e.target.value)} data-testid={`clinic-member-specialty-${m.id}`} />
      <Btn kind="ghost" onClick={() => save({ specialty: spec })} data-testid={`clinic-member-specialty-save-${m.id}`}>Enregistrer</Btn>
      <label className="text-[13px] font-semibold text-[#1F5FD1] cursor-pointer">{m.has_signature ? "Remplacer la signature" : "Ajouter une signature (PNG)"}
        <input type="file" accept="image/png" className="hidden" onChange={onFile} data-testid={`clinic-member-signature-${m.id}`} /></label>
    </div>
  );
};

const MemberActions = ({ m, d, onDone }) => {
  const [edit, setEdit] = useState(false);
  const [err, setErr] = useState("");
  const save = (body) => api.patch(`/clinic/team/${m.id}`, body).then(() => { toast.success("Modification enregistrée"); setEdit(false); setErr(""); onDone(); }).catch((e) => setErr(errText(e)));
  const svc = d.services.find((s) => s.key === m.service);
  if (!d.can_manage) return null;
  return (
    <div>
      <Link onClick={() => save({ active: m.status !== "ACTIVE" })} data-testid={`team-member-toggle-${m.id}`}>{m.status === "ACTIVE" ? "Suspendre" : "Réactiver"}</Link>
      {svc && <Link onClick={() => setEdit(!edit)} data-testid={`team-member-edit-${m.id}`}>Modifier</Link>}
      {edit && svc && <div className="flex flex-wrap gap-2 py-2">
        <select className={`${INPUT} w-auto`} defaultValue={m.function || svc.functions[0]} onChange={(e) => save({ function: e.target.value })} data-testid={`team-member-function-${m.id}`}>{svc.functions.map((x) => <option key={x}>{x}</option>)}</select>
        <select className={`${INPUT} w-auto`} defaultValue={m.level || "agent"} onChange={(e) => save({ level: e.target.value })} data-testid={`team-member-level-${m.id}`}><option value="agent">Agent</option><option value="responsable">Responsable</option></select>
      </div>}
      {edit && m.roles.includes("medecin") && <DoctorExtra m={m} save={save} />}
      <ErrorText testId={`team-member-error-${m.id}`}>{err}</ErrorText>
    </div>
  );
};

const InviteActions = ({ i, d, onDone }) => {
  if (!d.can_manage) return null;
  const resend = () => api.post(`/clinic/team/invites/${i.id}/resend`).then(({ data }) => { toast.success(data.email_status === "sent" ? "Invitation renvoyée" : `Invitation renouvelée (e-mail : ${data.email_status})`); onDone(); }).catch((e) => toast.error(errText(e)));
  const cancel = () => api.delete(`/clinic/team/invites/${i.id}`).then(() => { toast.success("Invitation annulée"); onDone(); }).catch((e) => toast.error(errText(e)));
  return <><Link onClick={resend} data-testid={`team-invite-resend-${i.id}`}>Renvoyer</Link><Link onClick={cancel} data-testid={`team-invite-cancel-${i.id}`}>Annuler</Link></>;
};

const Level = ({ l }) => (l ? <Pill muted={l !== "responsable"}>{l === "responsable" ? "Responsable" : "Agent"}</Pill> : null);

const Members = ({ d, onDone }) => {
  const rows = d.members.filter((m) => m.service);
  return (
    <Card testId="team-members">
      <h2 className="font-heading text-lg font-bold text-[#0B3A5C]">Membres des services</h2>
      <p className="text-[13px] text-[#5F7085] mb-2">{rows.length + d.invites.filter((i) => i.service).length} compte(s). Un compte suspendu garde son historique. Le responsable voit son équipe et valide ce qui relève de son service ; il ne crée pas de comptes.</p>
      <div className="overflow-x-auto"><table className="w-full min-w-[820px]"><thead><tr>{["Membre", "Service", "Fonction", "Niveau", "État", "Action"].map((h) => <th key={h} className={TH}>{h}</th>)}</tr></thead>
        <tbody>
          {rows.map((m) => <tr key={m.id} className="border-t border-[#EEF2F6]" data-testid={`team-member-${m.id}`}>
            <td className={TD}><p className="font-semibold text-[#0B3A5C]">{m.name}</p><p className="text-[12.5px] text-[#5F7085]">{m.email}</p></td>
            <td className={TD}>{m.service_label}</td><td className={TD}>{m.function}</td><td className={TD}><Level l={m.level} /></td>
            <td className={TD}><Pill muted={m.status !== "ACTIVE"} testId={`team-member-state-${m.id}`}>{m.status === "ACTIVE" ? "Actif" : "Suspendu"}</Pill></td>
            <td className={TD}><MemberActions m={m} d={d} onDone={onDone} /></td></tr>)}
          {d.invites.map((i) => <tr key={i.id} className="border-t border-[#EEF2F6]" data-testid={`team-invite-${i.id}`}>
            <td className={TD}><p className="font-semibold text-[#0B3A5C]">{i.name}</p><p className="text-[12.5px] text-[#5F7085]">{i.email}</p></td>
            <td className={TD}>{i.service_label}</td><td className={TD}>{i.function}</td><td className={TD}><Level l={i.level} /></td>
            <td className={TD}><Pill testId={`team-invite-state-${i.id}`}>Invitation envoyée</Pill><p className="text-[12px] text-[#5F7085] mt-1">Envoyée le {fmtDateTime(i.created_at)}, valable jusqu&apos;au {fmtDateTime(i.expires_at)}</p></td>
            <td className={TD}><InviteActions i={i} d={d} onDone={onDone} /></td></tr>)}
        </tbody></table></div>
    </Card>
  );
};

export const TeamView = () => {
  const [d, setD] = useState(null);
  const [err, setErr] = useState("");
  const [pop, setPop] = useState(null);
  const load = () => api.get("/clinic/team").then(({ data }) => setD(data)).catch((e) => setErr(errText(e)));
  useEffect(() => { load(); }, []);
  if (!d) return <ErrorText testId="team-error">{err}</ErrorText>;
  const done = () => { setPop(null); load(); };
  return (
    <div className="space-y-5" data-testid="clinic-team">
      <p className="text-[13px] text-[#5F7085] flex items-center gap-2"><ShieldCheck className="w-4 h-4" aria-hidden="true" />Un compte par personne, dans les nombres fixés par DocSoins.</p>
      <div className="grid md:grid-cols-3 gap-4">
        <Stat label="Comptes créés" value={seatsTxt(d.totals.used, d.totals.limit)} hint="Direction comprise. Nombres fixés par DocSoins" Icon={Users} testId="team-stat-accounts" />
        <Stat label="Services complets" value={d.totals.full} hint="Une augmentation se demande à DocSoins" Icon={ShieldCheck} testId="team-stat-full" />
        <Stat label="Services" value={d.services.length} hint={d.services.map((s) => s.label.toLowerCase()).join(", ")} Icon={Layers} testId="team-stat-services" />
      </div>
      <Direction d={d} onDone={load} />
      <Services d={d} onCreate={(k) => setPop({ create: k })} onAsk={(s) => setPop({ ask: s })} />
      <Members d={d} onDone={load} />
      {pop?.create && <InviteDialog services={d.services} service={pop.create} isDirector={d.is_director} onClose={() => setPop(null)} onDone={done} />}
      {pop?.ask && <SeatAskDialog s={pop.ask} onClose={() => setPop(null)} onDone={done} />}
    </div>
  );
};
