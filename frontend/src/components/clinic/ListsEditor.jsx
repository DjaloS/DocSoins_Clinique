import { useEffect, useState } from "react";
import { toast } from "sonner";
import api from "@/lib/api";
import { errText, fmtTime } from "@/lib/clinic";
import { Btn, Card, ConfirmBtn, ErrorText, Field, INPUT } from "@/components/clinic/ClinicUi";

const groupOf = (kind, i) => (kind === "lab" ? i.family || "Sans famille" : kind === "care" ? i.route || "Autres soins" : "Bilans");
const norm = (s) => String(s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

const KINDS = [["lab", "Analyses"], ["panel", "Bilans"], ["care", "Soins"]];
const EMPTY = { name: "", family: "", tube: "jaune", exams: "", product: "", dose: "", route: "", duration: "" };

const toBody = (f, active = true) => ({ ...f, exams: String(f.exams || "").split(",").map((x) => x.trim()).filter(Boolean), active });
const detail = (kind, i) => (kind === "lab" ? `${i.family} · ${i.tube_label}` : kind === "panel" ? (i.exams || []).join(", ") : [i.product, i.dose, i.route, i.duration].filter(Boolean).join(" · "));

const ItemForm = ({ kind, tubes, init, onSave, label }) => {
  const [f, setF] = useState(init);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const input = (k, l) => <Field label={l}><input className={INPUT} value={f[k]} onChange={set(k)} data-testid={`list-${kind}-${k}`} /></Field>;
  return (
    <div className="grid sm:grid-cols-3 gap-2 items-end">
      {input("name", "Nom")}
      {kind === "lab" && <>{input("family", "Famille")}<Field label="Tube"><select className={INPUT} value={f.tube} onChange={set("tube")} data-testid={`list-${kind}-tube`}>{Object.entries(tubes).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field></>}
      {kind === "panel" && <div className="sm:col-span-2">{input("exams", "Analyses du bilan (séparées par des virgules)")}</div>}
      {kind === "care" && <>{input("product", "Produit")}{input("dose", "Dose")}{input("route", "Voie")}{input("duration", "Durée")}</>}
      <Btn onClick={() => onSave(f)} disabled={f.name.trim().length < 2} data-testid={`list-${kind}-save`}>{label}</Btn>
    </div>
  );
};

// Listes de la clinique (analyses, bilans, soins) : directeur, ou administratrice déléguée.
export const ListsEditor = () => {
  const [kind, setKind] = useState("lab");
  const [d, setD] = useState(null);
  const [edit, setEdit] = useState(null);
  const [err, setErr] = useState("");
  const [q, setQ] = useState("");
  const [shut, setShut] = useState({});
  const load = () => api.get(`/clinic/lists/${kind}`).then(({ data }) => setD(data)).catch((e) => setErr(errText(e)));
  useEffect(() => { setD(null); setEdit(null); setQ(""); load(); }, [kind]); // eslint-disable-line react-hooks/exhaustive-deps
  const ok = (t) => { toast.success(t); setErr(""); setEdit(null); load(); };
  const add = (f) => api.post(`/clinic/lists/${kind}`, toBody(f)).then(() => ok("Ajouté à la liste")).catch((e) => setErr(errText(e)));
  const put = (i, f, active) => api.put(`/clinic/lists/${kind}/${i.id}`, toBody(f, active)).then(() => ok(active ? "Modification enregistrée" : "Retiré de la liste")).catch((e) => setErr(errText(e)));
  const asForm = (i) => ({ ...EMPTY, ...i, exams: (i.exams || []).join(", ") });
  const items = (d?.items || []).filter((i) => !q || norm(`${i.name} ${detail(kind, i)}`).includes(norm(q)));
  const groups = Object.entries(items.reduce((a, i) => { (a[groupOf(kind, i)] ||= []).push(i); return a; }, {})).sort(([a], [b]) => a.localeCompare(b));
  const row = (i) => <div key={i.id} className="py-2 border-b border-[#EEF2F6] last:border-0" data-testid={`list-item-${i.id}`}>
    <div className="flex flex-wrap items-center gap-2">
      <p className={`flex-1 min-w-[200px] text-sm ${i.active ? "text-[#0B3A5C]" : "text-[#8A9AAD] line-through"}`}><b>{i.name}</b> <span className="text-[#5F7085]">{detail(kind, i)}</span></p>
      <Btn kind="ghost" onClick={() => setEdit(edit === i.id ? null : i.id)} data-testid={`list-item-edit-${i.id}`}>Modifier</Btn>
      {i.active ? <ConfirmBtn kind="ghost" onConfirm={() => put(i, asForm(i), false)} data-testid={`list-item-toggle-${i.id}`} title={`Retirer « ${i.name} » ?`} ok="Retirer"
        text="Il ne sera plus proposé aux médecins. Vous pourrez le remettre à tout moment.">Retirer</ConfirmBtn>
        : <Btn kind="ghost" onClick={() => put(i, asForm(i), true)} data-testid={`list-item-toggle-${i.id}`}>Remettre</Btn>}
    </div>
    {edit === i.id && <ItemForm kind={kind} tubes={d.tubes} init={asForm(i)} onSave={(f) => put(i, f, i.active)} label="Enregistrer" />}
  </div>;
  return (
    <Card testId="lists-editor" className="space-y-3">
      <h2 className="font-heading text-lg font-bold text-[#0B3A5C]">Listes de la clinique</h2>
      <div className="flex flex-wrap gap-2">{KINDS.map(([k, l]) => <Btn key={k} kind={k === kind ? "primary" : "ghost"} onClick={() => setKind(k)} data-testid={`lists-tab-${k}`}>{l}</Btn>)}</div>
      {d && <ItemForm key={kind} kind={kind} tubes={d.tubes} init={EMPTY} onSave={add} label="Ajouter" />}
      <ErrorText testId="lists-error">{err}</ErrorText>
      <input className={INPUT} value={q} onChange={(e) => setQ(e.target.value)} placeholder="Rechercher dans la liste" aria-label="Rechercher dans la liste" data-testid="lists-search" />
      <div className="max-h-[520px] overflow-y-auto">{d && !items.length && <p className="py-3 text-sm text-[#5F7085]" data-testid="lists-empty">Aucun résultat.</p>}
        {groups.map(([g, list]) => { const off = shut[g] && !q; return <div key={g} className="border-b border-[#EEF2F6] last:border-0" data-testid={`lists-group-${g}`}>
          <button type="button" onClick={() => setShut({ ...shut, [g]: !shut[g] })} aria-expanded={!off} className="w-full flex items-center justify-between gap-2 min-h-[44px] text-left font-semibold text-sm text-[#0B3A5C]" data-testid={`lists-group-toggle-${g}`}>
            <span>{g} <span className="font-normal text-[#5F7085]">({list.length})</span></span><span className="text-[#1F5FD1]">{off ? "+" : "−"}</span></button>
          {!off && <div className="pl-2">{list.map(row)}</div>}</div>; })}</div>
    </Card>
  );
};

// Responsable : son équipe (lecture seule) et l'activité du jour de son service.
export const MyService = () => {
  const [d, setD] = useState(null);
  useEffect(() => { api.get("/clinic/my-service").then(({ data }) => setD(data)).catch(() => {}); }, []);
  if (!d) return null;
  return (
    <Card testId="my-service" className="space-y-2">
      <h2 className="font-heading text-lg font-bold text-[#0B3A5C]">Mon service : {d.label}</h2>
      <p className="text-[13px] text-[#5F7085]">Vous êtes responsable : équipe en lecture seule. La création des comptes revient à la direction.</p>
      {d.members.map((m) => <p key={m.id} className="text-sm text-[#34506B]" data-testid={`my-service-member-${m.id}`}><b className="text-[#0B3A5C]">{m.name}</b> · {m.function} · {m.level === "responsable" ? "Responsable" : "Agent"} · {m.status === "ACTIVE" ? "Actif" : "Suspendu"}</p>)}
      <p className="text-sm font-semibold text-[#0B3A5C] pt-2" data-testid="my-service-actions">Activité du service aujourd&apos;hui : {d.actions_today} action(s)</p>
      {d.last.map((a, k) => <p key={k} className="text-[13px] text-[#5F7085]">{fmtTime(a.at)} · {a.user_name} · {a.action}</p>)}
    </Card>
  );
};
