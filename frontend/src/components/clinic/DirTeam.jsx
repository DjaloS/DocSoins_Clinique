import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import api from "@/lib/api";
import { errText, fmtDateTime, seatsTxt } from "@/lib/clinic";
import { Card, ErrorText, INPUT, useLoad, Waiting } from "@/components/clinic/ClinicUi";
import { BTN_BLUE, BTN_LINE, BTN_RED, H1, avColor, ini } from "@/components/clinic/NurseKit";
import { ShowMore, Useful, usePagedList } from "@/components/common/ShowWhenUseful";
import { Switch } from "@/components/ui/switch";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";

const BIG = "min-h-[52px] px-4 rounded-xl border-[1.5px] text-[15px] font-semibold transition-colors disabled:opacity-50 disabled:cursor-not-allowed";
const pick = (on) => `${BIG} ${on ? "border-[#1F5FD1] bg-[#EEF3FC] text-[#1F5FD1]" : "border-[#C4D2E4] bg-white text-[#0B3A5C] hover:border-[#1F5FD1]"}`;
const STATE_C = { Actif: "bg-[#E6F6EC] text-[#166534]", "Invitation envoyée": "bg-[#FFF4DC] text-[#6E5110]", "Invitation expirée": "bg-[#EEF2F6] text-[#4E6178]", Suspendu: "bg-[#FDE8E8] text-[#B42318]" };
const copy = (t) => navigator.clipboard?.writeText(t).then(() => true).catch(() => false) ?? Promise.resolve(false);
const left = (iso) => Math.max(0, Math.ceil((new Date(iso) - Date.now()) / 86400000));

// Message de confirmation : posé sur le champ de recherche de la barre du haut (aucun bouton ni ligne caché), sans bloquer les clics, disparaît seul après 4 s.
const spot = () => { const r = document.querySelector("[data-testid=nurse-search]")?.closest("label")?.getBoundingClientRect();
  return r ? { top: r.top, left: r.left, width: r.width, height: r.height } : { top: 8, left: 8, right: 8 }; };
const Flash = ({ f }) => (f ? createPortal(<div role="status" aria-live="polite" style={spot()} className="pointer-events-none fixed z-[60] flex" data-testid="dir-flash">
  <p className={`w-full flex items-center rounded-xl border px-3 text-[13px] font-semibold leading-tight ${f.bad ? "border-[#E5484D] bg-[#FDF0F0] text-[#B42318]" : "border-[#1F5FD1] bg-[#EEF3FC] text-[#0B3A5C]"}`}>{f.bad ? "" : "✔ "}{f.text}</p></div>, document.body) : null);

// Ajouter : une seule fenêtre, 3 gestes (e-mail, service, rôle). Les droits viennent du service et du rôle.
const AddDialog = ({ t, onClose, onDone, flash }) => {
  const [email, setEmail] = useState("");
  const [svc, setSvc] = useState(null);
  const [level, setLevel] = useState("agent");
  const [err, setErr] = useState("");
  const [link, setLink] = useState("");
  const [busy, setBusy] = useState(false);
  const s = t.services.find((x) => x.key === svc);
  const left = s ? s.limit - s.used : 0;
  const ok = /^\S+@\S+\.\S+$/.test(email.trim()) && s && !s.full;
  const send = (sendMail) => { setBusy(true); setErr("");
    api.post("/clinic/direction/team/invite", { email: email.trim(), service: svc, level, send: sendMail }).then(async ({ data }) => {
      if (sendMail) { flash(`Invitation envoyée à ${data.email}`); onDone(); onClose(); return; }
      setLink(data.link); flash((await copy(data.link)) ? "Lien copié : envoyez-le par WhatsApp" : "Lien prêt : copiez-le ci-dessous"); onDone();
    }).catch((e) => setErr(errText(e))).finally(() => setBusy(false)); };
  return <Dialog open onOpenChange={(o) => !o && onClose()}><DialogContent className="max-w-lg max-h-[92vh] overflow-y-auto" data-testid="dir-add-dialog">
    <DialogHeader><DialogTitle className="font-heading text-xl text-[#0B3A5C]">Ajouter un collaborateur</DialogTitle><DialogDescription className="sr-only">E-mail, service et rôle</DialogDescription></DialogHeader>
    {link ? <div className="space-y-3"><p className="text-sm text-[#166534] font-semibold">Lien personnel pour {email.trim()} : une seule utilisation, valable 7 jours.</p>
      <input readOnly className={INPUT} value={link} onFocus={(e) => e.target.select()} data-testid="dir-add-link" />
      <div className="flex flex-wrap gap-2"><button type="button" className={BTN_BLUE} onClick={() => copy(link).then((c) => flash(c ? "Lien copié" : "Sélectionnez le lien pour le copier"))} data-testid="dir-add-link-copy">Copier le lien</button>
        <button type="button" className={BTN_LINE} onClick={onClose} data-testid="dir-add-close">Fermer</button></div></div> : <div className="space-y-4">
      <div><p className="font-semibold text-[#0B3A5C] mb-1.5">1. E-mail</p><input type="email" className={INPUT} placeholder="ex. fatou@exemple.com" value={email} onChange={(e) => setEmail(e.target.value)} data-testid="dir-add-email" /></div>
      <div><p className="font-semibold text-[#0B3A5C] mb-1.5">2. Service</p><div className="grid grid-cols-2 sm:grid-cols-3 gap-2">{t.services.map((x) =>
        <button key={x.key} type="button" disabled={x.full} onClick={() => { setSvc(x.key); if (x.has_lead) setLevel("agent"); }} className={pick(svc === x.key)} data-testid={`dir-add-svc-${x.key}`}>
          {x.label}{x.full && <span className="block text-[12px] font-normal">Complet</span>}</button>)}</div></div>
      <div><p className="font-semibold text-[#0B3A5C] mb-1.5">3. Rôle</p><div className="grid grid-cols-2 gap-2">
        <button type="button" onClick={() => setLevel("agent")} className={pick(level === "agent")} data-testid="dir-add-agent">Agent</button>
        <button type="button" disabled={s?.has_lead} onClick={() => setLevel("responsable")} className={pick(level === "responsable")} data-testid="dir-add-lead">Responsable
          {s?.has_lead && <span className="block text-[12px] font-normal">Le service a déjà un responsable</span>}</button></div>
        <p className="text-[13px] text-[#5F7085] mt-1.5">Un agent fait le travail du service. Le responsable valide et gère l&apos;équipe du service.</p></div>
      {s && !s.full && <p className="text-sm font-semibold text-[#166534]" data-testid="dir-add-left">Il reste {left} place{left > 1 ? "s" : ""} en {s.label}.</p>}
      <ErrorText testId="dir-add-error">{err}</ErrorText>
      <div className="flex flex-wrap gap-2"><button type="button" disabled={!ok || busy} onClick={() => send(true)} className={`${BTN_BLUE} flex-1 min-w-[180px] min-h-[52px] text-[15px]`} data-testid="dir-add-send">Envoyer l&apos;invitation</button>
        <button type="button" disabled={!ok || busy} onClick={() => send(false)} className={`${BTN_LINE} flex-1 min-w-[150px] min-h-[52px] text-[15px]`} data-testid="dir-add-copy">Copier le lien</button></div>
    </div>}
  </DialogContent></Dialog>;
};

const ACTIONS = { lead: ["Nommer responsable", "Nommer {n} responsable ?"], suspend: ["Suspendre l'accès", "Suspendre {n} ?"], reactivate: ["Réactiver l'accès", "Réactiver {n} ?"],
  remove: ["Retirer du service", "Retirer {n} du service ?"] };

// Gérer : un panneau, 3 gros boutons, confirmation d'une ligne.
const Manage = ({ m, onClose, onDone, flash }) => {
  const [ask, setAsk] = useState(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const keys = [m.level !== "responsable" && m.state === "Actif" && "lead", m.state === "Actif" ? "suspend" : "reactivate", "remove"].filter(Boolean);
  const run = (k) => { setBusy(true); setErr("");
    api.post(`/clinic/direction/team/${m.id}/${k}`).then(({ data }) => { flash(data.message); onDone(); onClose(); }).catch((e) => setErr(errText(e))).finally(() => setBusy(false)); };
  return <Dialog open onOpenChange={(o) => !o && onClose()}><DialogContent className="max-w-md" data-testid="dir-manage">
    <DialogHeader><DialogTitle className="font-heading text-xl text-[#0B3A5C]">{m.name}</DialogTitle>
      <DialogDescription className="text-sm text-[#34506B]">{m.service_label} · {m.role_label} · {m.last_at ? `actif ${fmtDateTime(m.last_at)}` : "aucune activité"}</DialogDescription></DialogHeader>
    {ask ? <div className="space-y-3" data-testid="dir-confirm"><p className="font-semibold text-[#0B3A5C]">{ACTIONS[ask][1].replace("{n}", m.name)}</p>
      <div className="flex gap-2"><button type="button" className={`${BTN_LINE} flex-1`} onClick={() => setAsk(null)} data-testid="dir-confirm-cancel">Annuler</button>
        <button type="button" disabled={busy} className={`${BTN_BLUE} flex-1`} onClick={() => run(ask)} data-testid="dir-confirm-ok">Confirmer</button></div></div>
      : <div className="space-y-2">{keys.map((k) => <button key={k} type="button" onClick={() => setAsk(k)} className={`${BIG} w-full border-[#1F5FD1] text-[#1F5FD1] bg-white hover:bg-[#EEF3FC]`} data-testid={`dir-manage-${k}`}>{ACTIONS[k][0]}</button>)}
        <p className="text-[13px] text-[#5F7085]">Chaque action demande une confirmation d&apos;une ligne et reste dans le journal.</p></div>}
    <ErrorText testId="dir-manage-error">{err}</ErrorText>
  </DialogContent></Dialog>;
};

const Person = ({ x, onManage, onResend, onLink, onCancel }) => {
  const [ask, setAsk] = useState(false);
  const inv = x.state !== "Actif" && x.state !== "Suspendu";
  return <div className="flex flex-wrap items-center gap-x-3 gap-y-2 py-3 border-b border-[#EEF2F6] last:border-0" data-testid={`dir-person-${x.id}`}>
  <span className="w-10 h-10 shrink-0 rounded-full text-sm font-bold flex items-center justify-center" style={avColor(x.email || x.name)}>{ini(x.name || x.email)}</span>
  <span className="flex-[1_1_170px] min-w-0"><b className="block text-[#0B3A5C] break-words">{x.name || x.email}</b><span className="block text-[13px] text-[#5F7085]">{x.service_label}{x.role_label ? ` · ${x.role_label}` : ""}
    {x.state === "Invitation envoyée" && <span data-testid={`dir-expires-${x.id}`}> · expire dans {left(x.expires_at)} jour{left(x.expires_at) > 1 ? "s" : ""}</span>}</span></span>
  <span className={`rounded-full px-2.5 py-0.5 text-[12.5px] font-semibold ${STATE_C[x.state]}`} data-testid={`dir-person-state-${x.id}`}>{x.state}</span>
  {inv ? (ask ? <div className="basis-full flex flex-wrap items-center gap-2" data-testid={`dir-cancel-confirm-${x.id}`}><p className="basis-full text-sm font-semibold text-[#0B3A5C] break-words">Annuler l&apos;invitation de {x.email} ? La place est libérée.</p>
      <button type="button" className={BTN_LINE} onClick={() => setAsk(false)} data-testid={`dir-cancel-no-${x.id}`}>Annuler</button>
      <button type="button" className={BTN_BLUE} onClick={() => onCancel(x)} data-testid={`dir-cancel-yes-${x.id}`}>Confirmer</button></div>
    : <div className="basis-full sm:basis-auto sm:ml-auto flex flex-wrap gap-2"><button type="button" className={BTN_LINE} onClick={() => onResend(x)} data-testid={`dir-resend-${x.id}`}>Renvoyer</button>
      {x.state === "Invitation envoyée" && <button type="button" className={BTN_LINE} onClick={() => onLink(x)} data-testid={`dir-link-${x.id}`}>Copier le lien</button>}
      <button type="button" className={BTN_RED} onClick={() => setAsk(true)} data-testid={`dir-cancel-${x.id}`}>Annuler l&apos;invitation</button></div>)
    : x.manageable && <button type="button" className={`${BTN_LINE} ml-auto`} onClick={() => onManage(x)} data-testid={`dir-manage-btn-${x.id}`}>Gérer</button>}
</div>;
};

const RIGHTS = [["journeys", "Suivre les parcours", "pourra voir le Tableau de bord, la Coordination et les Patients, sans contenu médical."],
  ["team", "Gérer l'équipe", "pourra ouvrir « Équipe et droits », ajouter et gérer les collaborateurs."], ["lists", "Gérer les listes", "pourra modifier les listes de la clinique (Options)."]];

const Rights = ({ d, onChanged, flash }) => {
  const [v, setV] = useState(d);
  const who = d.admin_name || "L'administratrice";
  const set = (k, on) => { const nv = { journeys: v.journeys, team: v.team, lists: v.lists, [k]: on };
    api.put("/clinic/direction/delegation", nv).then(() => { setV({ ...v, ...nv }); flash("Droits de l'administratrice mis à jour"); onChanged(); }).catch((e) => flash(errText(e), true)); };
  return <Card testId="dir-rights"><h2 className="font-heading text-lg font-bold text-[#0B3A5C]">Droits de l&apos;administratrice</h2><p className="text-[13px] text-[#5F7085] mb-2">Vous seul voyez et modifiez ces réglages.</p>
    {RIGHTS.map(([k, l, t]) => <div key={k} className="flex items-start justify-between gap-3 py-3 border-b border-[#EEF2F6] last:border-0">
      <div className="min-w-0"><p className="font-semibold text-[#0B3A5C]">{l}</p><p className="text-[13px] text-[#5F7085]">{who} {t}</p></div>
      <Switch checked={!!v[k]} onCheckedChange={(on) => set(k, on)} aria-label={l} data-testid={`dir-right-${k}`} /></div>)}</Card>;
};

const jText = (x) => (x.action === "Droit de l'administratrice modifié" || (x.by && x.target.startsWith(`${x.by} a `)) ? x.target
  : x.action === "Délégation de l'administratrice modifiée" ? `${x.by} a modifié les droits de l'administratrice${x.target ? ` (${x.target})` : ""}`
  : `${x.by ? `${x.by} · ` : ""}${x.action}${x.target ? ` · ${x.target}` : ""}`);

const Journal = ({ tick }) => {
  const pg = usePagedList((offset, limit) => api.get("/clinic/direction/team/journal", { params: { offset, limit } }).then((r) => r.data), tick);
  return <Useful when={pg.items}><Card testId="dir-journal"><h2 className="font-heading text-lg font-bold text-[#0B3A5C] mb-1">Journal</h2>
    {pg.items?.map((x, i) => <div key={i} className="flex items-start gap-3 py-2 border-b border-[#EEF2F6] last:border-0 text-sm" data-testid={`dir-journal-${i}`}>
      <p className="flex-1 min-w-0 font-semibold text-[#0B3A5C] break-words">{jText(x)}{x.count > 1 && <span className="ml-1.5 text-[#5F7085]" data-testid={`dir-journal-count-${i}`}>×{x.count}</span>}</p>
      <span className="shrink-0 text-[#5F7085] whitespace-nowrap" data-testid={`dir-journal-when-${i}`}>{x.when}</span></div>)}
    <ShowMore shown={pg.items?.length || 0} total={pg.total} onMore={pg.more} busy={pg.busy} testId="dir-journal-more" /></Card></Useful>;
};

export const DirTeam = ({ onChanged }) => {
  const { data: t, err, load } = useLoad(() => api.get("/clinic/direction/team").then((r) => r.data), []);
  const [add, setAdd] = useState(false);
  const [man, setMan] = useState(null);
  const [tick, setTick] = useState(0);
  const [f, setF] = useState(null);
  const timer = useRef(null);
  useEffect(() => () => clearTimeout(timer.current), []);
  if (!t) return <Waiting data={t} err={err} load={load} />;
  const flash = (text, bad = false) => { clearTimeout(timer.current); setF({ text, bad }); timer.current = setTimeout(() => setF(null), 4000); };
  const done = () => { load(); setTick((n) => n + 1); };
  const resend = (x) => api.post(`/clinic/direction/team/invites/${x.id}/resend`).then(() => { flash(`Invitation renvoyée à ${x.email}`); done(); }).catch((e) => flash(errText(e), true));
  const link = (x) => api.post(`/clinic/direction/team/invites/${x.id}/link`).then(async ({ data }) => { flash((await copy(data.link)) ? "Lien copié (valable 7 jours)" : `Lien : ${data.link}`); done(); })
    .catch((e) => flash(errText(e), true));
  const cancel = (x) => api.delete(`/clinic/direction/team/invites/${x.id}`).then(() => { flash(`Invitation de ${x.email} annulée. La place est libérée.`); done(); }).catch((e) => flash(errText(e), true));
  const people = [...t.members, ...t.invites];
  return <div className="space-y-5" data-testid="dir-team">
    <div className="flex flex-wrap items-start justify-between gap-3"><H1 sub="Ajoutez un collaborateur en 3 gestes. 3 places par service, le responsable compte.">Équipe et droits</H1>
      <button type="button" onClick={() => setAdd(true)} className={`${BTN_BLUE} w-full sm:w-auto min-h-[52px] px-6 text-[15px]`} data-testid="dir-add-btn">+ Ajouter un collaborateur</button></div>
    <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-2" data-testid="dir-seats">{t.services.map((s) =>
      <div key={s.key} className={`rounded-xl border p-3 text-center ${s.full ? "bg-[#EEF2F6] border-[#DCE4EE] text-[#7A8BA0]" : "bg-white border-[#E3E9F0] text-[#0B3A5C]"}`} data-testid={`dir-seat-${s.key}`}>
        <p className="text-xl font-bold">{seatsTxt(s.used, s.limit)}</p><p className="text-[13px]">{s.label}</p></div>)}</div>
    <Card testId="dir-people">{people.length ? people.map((x) => <Person key={x.id} x={x} onManage={setMan} onResend={resend} onLink={link} onCancel={cancel} />) : <p className="text-[#34506B]">Rien à traiter pour le moment</p>}</Card>
    {t.delegation && <Rights d={t.delegation} flash={flash} onChanged={() => { done(); onChanged?.(); }} />}
    <Journal tick={tick} />
    {add && <AddDialog t={t} flash={flash} onClose={() => setAdd(false)} onDone={done} />}
    {man && <Manage m={man} flash={flash} onClose={() => setMan(null)} onDone={done} />}
    <Flash f={f} />
  </div>;
};
