import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import { dateDMY, titleName } from "@/lib/format";
import { AccountSheet, ConfirmAction, StateBadge, PLAN_OPTS } from "@/components/admin/AccountAdmin";

const sel = "h-11 rounded-xl border border-[#E2E8F0] bg-white px-3 text-sm";
const PLAN_LABEL = { ESSAI: "Essai", INDEPENDANT: "Solo", CABINET: "Cabinet", CLINIQUE: "Clinique" };

// Liste en tableau sur ordinateur, en cartes sur téléphone.
const Rows = ({ items, cols, onOpen, testId }) => (
  <>
    <div className="hidden md:block bg-white rounded-[14px] border border-[#E2E8F0] overflow-hidden" data-testid={`${testId}-table`}>
      <table className="w-full text-sm"><thead className="bg-[#F7F9FB] text-left text-[#5F7085]"><tr>{cols.map(([l]) => <th key={l} className="px-3 py-2 font-medium">{l}</th>)}</tr></thead>
        <tbody>{items.map((it) => <tr key={it.key} onClick={() => onOpen(it)} className="border-t border-[#EEF1F5] hover:bg-[#F5F8FE] cursor-pointer" data-testid={`${testId}-row-${it.key}`}>{cols.map(([l, f]) => <td key={l} className="px-3 py-2.5 text-[#0B3A5C]">{f(it)}</td>)}</tr>)}</tbody></table>
    </div>
    <div className="md:hidden space-y-2" data-testid={`${testId}-cards`}>{items.map((it) => (
      <button key={it.key} type="button" onClick={() => onOpen(it)} className="w-full text-left bg-white rounded-2xl border border-[#E2E8F0] p-4 space-y-1" data-testid={`${testId}-card-${it.key}`}>
        {cols.map(([l, f], i) => <div key={l} className={i === 0 ? "font-heading font-bold text-[#0B3A5C]" : "flex justify-between gap-2 text-sm"}>{i > 0 && <span className="text-[#5F7085]">{l}</span>}<span>{f(it)}</span></div>)}
      </button>))}</div>
    {items.length === 0 && <p className="text-sm text-[#5F7085]" data-testid={`${testId}-empty`}>Aucun compte pour ces filtres.</p>}
  </>
);

const BulkTrials = ({ onDone }) => {
  const [days, setDays] = useState("60");
  const [list, setList] = useState(null);
  const [ask, setAsk] = useState(false);
  const preview = async () => {
    try { const { data } = await api.post("/admin/accounts/trials/preview", { days: Number(days) }); setList(data.items); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
  };
  const apply = async (b) => { const { data } = await api.post("/admin/accounts/trials/extend", { days: Number(days), ...b }); toast.success(`${data.updated} essai(s) prolongé(s)`); setList(null); onDone(); };
  const changed = (list || []).filter((x) => x.new_end !== x.current_end);
  return (
    <section className="bg-white rounded-[14px] border border-[#E2E8F0] p-4 space-y-3" data-testid="bulk-trials">
      <h3 className="font-heading font-bold text-[#0B3A5C]">Prolonger les essais en cours</h3>
      <div className="flex flex-wrap items-end gap-2">
        <label className="text-sm text-[#0B3A5C]">Nouvelle durée (jours depuis l&apos;inscription)<input inputMode="numeric" value={days} onChange={(e) => setDays(e.target.value.replace(/\D/g, "").slice(0, 3))} className={`${sel} block w-28 mt-1`} data-testid="bulk-trials-days" /></label>
        <button type="button" disabled={!Number(days)} onClick={preview} className="min-h-[44px] px-4 rounded-xl border border-[#1F5FD1] text-[#1F5FD1] text-sm font-semibold" data-testid="bulk-trials-preview">Voir la liste</button>
      </div>
      {list && <>
        {list.length === 0 ? <p className="text-sm text-[#5F7085]" data-testid="bulk-trials-none">Aucun médecin en essai.</p>
          : <ul className="text-sm divide-y divide-[#EEF1F5]" data-testid="bulk-trials-list">{list.map((x) => <li key={x.user_id} className="py-2 flex flex-wrap justify-between gap-2"><span className="font-medium text-[#0B3A5C]">{titleName(x.name)}</span>
            <span className="text-[#5F7085]">inscrit le {dateDMY(x.signed_up)} · fin {dateDMY(x.current_end)} → <strong className="text-[#0B3A5C]">{dateDMY(x.new_end)}</strong>{x.new_end === x.current_end ? " (inchangé)" : ""}</span></li>)}</ul>}
        <button type="button" disabled={!changed.length} onClick={() => setAsk(true)} className="min-h-[44px] px-4 rounded-xl bg-[#1F5FD1] text-white text-sm font-semibold disabled:opacity-50" data-testid="bulk-trials-apply">Prolonger {changed.length} essai(s)</button>
      </>}
      <ConfirmAction open={ask} name="PROLONGER" title="Prolonger les essais en cours" text={`${changed.length} médecin(s) concerné(s). Chacun reçoit un e-mail.`} onClose={() => setAsk(false)} onConfirm={apply} />
    </section>
  );
};

export const AdminDoctorAccounts = () => {
  const [f, setF] = useState({ state: "", plan: "", city: "", ending: false });
  const [data, setData] = useState({ items: [], cities: [] });
  const [open, setOpen] = useState(null);
  const load = useCallback(() => api.get("/admin/accounts/doctors", { params: { ...f, ending: f.ending || undefined } }).then(({ data: d }) => setData(d)).catch(() => {}), [f]);
  useEffect(() => { load(); }, [load]);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const items = data.items.map((d) => ({ ...d, key: d.user_id }));
  return (
    <div className="space-y-4 max-w-6xl" data-testid="admin-doctor-accounts">
      <div className="flex flex-wrap gap-2">
        <select value={f.state} onChange={set("state")} className={sel} data-testid="doc-filter-state"><option value="">Tous les états</option>{[["TRIAL", "Essai"], ["ACTIVE", "Actif"], ["EXPIRED", "Expiré"], ["SUSPENDED", "Suspendu"], ["BLOCKED", "Bloqué"]].map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
        <select value={f.plan} onChange={set("plan")} className={sel} data-testid="doc-filter-plan"><option value="">Tous les forfaits</option><option value="ESSAI">Essai</option>{PLAN_OPTS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
        <select value={f.city} onChange={set("city")} className={sel} data-testid="doc-filter-city"><option value="">Toutes les villes</option>{data.cities.map((c) => <option key={c} value={c}>{c}</option>)}</select>
        <label className="flex items-center gap-2 min-h-[44px] text-sm text-[#0B3A5C]"><input type="checkbox" checked={f.ending} onChange={(e) => setF({ ...f, ending: e.target.checked })} data-testid="doc-filter-ending" />Essais finissant dans 7 jours</label>
      </div>
      <Rows items={items} onOpen={(it) => setOpen(it.user_id)} testId="doc-accounts" cols={[["Médecin", (d) => titleName(d.name)], ["État", (d) => <StateBadge s={d.state} label={d.state_label} />],
        ["Forfait", (d) => PLAN_LABEL[d.plan] || d.plan], ["Fin", (d) => dateDMY(d.expires_at)], ["Ville", (d) => d.city || ""]]} />
      <BulkTrials onDone={load} />
      {open && <AccountSheet uid={open} onClose={() => setOpen(null)} onChanged={load} />}
    </div>
  );
};

export const AdminPatientAccounts = () => {
  const [state, setState] = useState("");
  const [q, setQ] = useState("");
  const [items, setItems] = useState([]);
  const [open, setOpen] = useState(null);
  const load = useCallback(() => api.get("/admin/accounts/patients", { params: { state, q } }).then(({ data }) => setItems(data.items)).catch(() => {}), [state, q]);
  useEffect(() => { const t = setTimeout(load, 300); return () => clearTimeout(t); }, [load]);
  return (
    <div className="space-y-4 max-w-6xl" data-testid="admin-patient-accounts">
      <div className="flex flex-wrap gap-2">
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Nom, e-mail ou téléphone" className={`${sel} flex-1 min-w-[200px]`} data-testid="pat-filter-q" />
        <select value={state} onChange={(e) => setState(e.target.value)} className={sel} data-testid="pat-filter-state"><option value="">Tous</option><option value="ACTIVE">Actif</option><option value="BLOCKED">Bloqué</option><option value="DELETION_PENDING">En cours de suppression</option></select>
      </div>
      <Rows items={items.map((p) => ({ ...p, key: p.id }))} onOpen={(it) => setOpen(it.id)} testId="pat-accounts" cols={[["Patient", (p) => titleName(p.name)], ["État", (p) => <StateBadge s={p.state} label={p.state_label} />],
        ["Contact", (p) => p.email || p.phone || ""], ["Inscrit le", (p) => dateDMY(p.created_at)]]} />
      {open && <AccountSheet uid={open} onClose={() => setOpen(null)} onChanged={load} />}
    </div>
  );
};
