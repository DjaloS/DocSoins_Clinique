import { useEffect, useState } from "react";
import { toast } from "sonner";
import api from "@/lib/api";
import { formatGNF, titleName, hFmt } from "@/lib/format";
import { StateChip } from "@/components/SecretaryToday";
import { toCashRow } from "@/components/CashDesk";
import { SidePanel, fieldCls, btnPrimary, btnLine, initials, dmy, intlMask, todayIso, frError, FieldErr, errBorder } from "@/components/staff/SidePanel";
import { PatientCreate } from "@/components/staff/NewApptPanel";
import { SendNurseButton, useClinicBridge } from "@/components/clinic/ClinicBridge";
import { useClinicMe } from "@/lib/clinic";

const g = (v) => formatGNF(v).replace(/[\u202f\u00a0]/g, " ");
const short = (iso) => new Date(`${iso}T12:00:00Z`).toLocaleDateString("fr-FR", { day: "numeric", month: "short", timeZone: "UTC" });
const whenTxt = (a) => (a.date === todayIso() ? `Aujourd'hui, ${hFmt(a.start_time)}` : `${new Date(`${a.date}T12:00:00Z`).toLocaleDateString("fr-FR", { weekday: "short", day: "numeric", month: "short", timeZone: "UTC" }).replace(/^./, (c) => c.toUpperCase())}, ${hFmt(a.start_time)}`);
const age = (b) => { if (!b) return ""; const d = new Date(b); const n = new Date(); return n.getUTCFullYear() - d.getUTCFullYear() - (n < new Date(Date.UTC(n.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate())) ? 1 : 0); };
const Avatar = ({ n, big }) => <span className={`${big ? "w-11 h-11 text-sm bg-[#1F5FD1] text-white" : "w-8 h-8 text-[11.5px] bg-[#E8EEF9] text-[#1F5FD1]"} rounded-full font-bold flex items-center justify-center shrink-0`}>{initials(titleName(n))}</span>;
// Prochain rendez-vous : état du jour (salle d'attente, consultation, terminé) ou date à venir.
const NextChip = ({ n, testId }) => {
  if (!n) return <span className="text-[#8A9AAE]">Aucun</span>;
  if (n.date === todayIso() && !["PENDING", "CONFIRMED"].includes(n.status) || n.in_consultation) return <span className="inline-flex items-center gap-1" data-testid={testId}><StateChip a={n} />{n.status === "COMPLETED" && <span className="text-[12px] text-[#5B6E85]">{hFmt(n.start_time)}</span>}</span>;
  const late = n.date === todayIso() && ["PENDING", "CONFIRMED"].includes(n.status) && new Date().getUTCHours() * 60 + new Date().getUTCMinutes() - (Number(n.start_time.slice(0, 2)) * 60 + Number(n.start_time.slice(3))) > 15;
  return <span className={`inline-flex rounded-full px-2.5 py-1 text-[12px] font-semibold whitespace-nowrap ${late ? "bg-[#FFF4DC] text-[#5C4510] shadow-[inset_0_0_0_1.5px_#F2A516]" : "bg-[#E8EEF9] text-[#1F5FD1]"}`} data-testid={testId}>{whenTxt(n)}</span>;
};
const fullPhone = (p) => { const d = String(p || "").replace(/\D/g, ""); const n = d.startsWith("224") ? d.slice(3) : d; return n.length === 9 ? `+224 ${n.slice(0, 3)} ${n.slice(3, 5)} ${n.slice(5, 7)} ${n.slice(7)}` : p; };
const Balance = ({ v }) => (v > 0 ? <b className="text-[#5C4510] whitespace-nowrap">{g(v)}</b> : <span className="text-[#8A9AAE]">0</span>);

// Fiche administrative : identité, rendez-vous, solde, historique (rendez-vous et paiements), note. Aucun contenu médical.
export const AdminSheet = ({ pid, doctor, onClose, onBook, onPay, refreshKey }) => {
  const bridge = useClinicBridge();
  const [p, setP] = useState(null);
  const [ap, setAp] = useState({ upcoming: [], past: [] });
  const [edit, setEdit] = useState(false);
  const [phone, setPhone] = useState("");
  const [phoneErr, setPhoneErr] = useState("");
  const [note, setNote] = useState("");
  const load = () => {
    api.get(`/patients/${pid}/identity`).then(({ data }) => { setP(data); setNote(data.admin_note || ""); }).catch(() => setP(false));
    api.get(`/appointments/patient/${pid}`, { params: { doctor_id: doctor?.id } }).then(({ data }) => setAp(data)).catch(() => {});
  };
  useEffect(load, [pid, refreshKey]); // eslint-disable-line react-hooks/exhaustive-deps
  const invs = p?.invoices || [];
  const all = [...ap.upcoming, ...ap.past].sort((x, y) => `${y.date}${y.start_time}`.localeCompare(`${x.date}${x.start_time}`));
  const dueAppt = all.find((a) => ["ARRIVED", "COMPLETED", "IN_PROGRESS"].includes(a.status) && toCashRow(a, invs).due > 0);
  const savePhone = async () => {
    try { await api.patch(`/patients/${pid}/phone`, { phone }); toast.success("Coordonnées mises à jour"); setEdit(false); load(); }
    catch (e) { setPhoneErr(frError(e)); }
  };
  const saveNote = async () => {
    if (note.trim() === (p.admin_note || "")) return;
    try { await api.put(`/patients/${pid}/admin-note`, { text: note }); setP({ ...p, admin_note: note.trim() }); toast.success("Note administrative enregistrée"); }
    catch (e) { toast.error(frError(e)); }
  };
  const Line = ({ l, v, t }) => <div className="flex justify-between gap-3 py-1.5 text-[13.5px]"><span className="text-[#5B6E85]">{l}</span><b className="text-right" data-testid={t}>{v}</b></div>;
  return (
    <SidePanel title="Fiche administrative" sub={<span className="inline-flex rounded-full bg-[#EEF2F6] text-[#4E6178] text-[12px] font-semibold px-2.5 py-1 mt-1" data-testid="admin-sheet-tag">Accès administratif, sans contenu médical</span>} onClose={onClose} testId="admin-sheet"
      footer={p && <><button type="button" onClick={() => onBook(p)} className={btnLine} data-testid="admin-book">Prendre rendez-vous</button>
        <button type="button" onClick={() => onPay(toCashRow(dueAppt, invs), load)} disabled={!dueAppt} className={btnPrimary} data-testid="admin-pay">Encaisser</button></>}>
      {p === null && <p className="text-sm text-[#5B6E85]">Chargement…</p>}
      {p && bridge.on && doctor && <SendNurseButton patientId={pid} doctorId={doctor.id} visit={bridge.visits.find((v) => v.patient_id === pid && v.sent_to_nurse_at && !v.status.startsWith("parti"))} onDone={bridge.reload} />}
      {p === false && <p className="text-sm text-[#5B6E85]">Fiche introuvable.</p>}
      {p && <>
        <div className="flex items-center gap-3"><Avatar n={p.name} big /><div><b className="block text-[17px]" data-testid="admin-name">{titleName(p.name)}</b><span className="text-[12.5px] text-[#5B6E85]" data-testid="admin-code">{p.ds_code}</span></div></div>
        <div className="divide-y divide-[#EEF2F6]">
          <Line l="Téléphone" v={p.phone ? fullPhone(p.phone) : "Non renseigné"} t="admin-phone" />
          <Line l="Date de naissance" v={p.birth_date ? `${dmy(p.birth_date)}, ${age(p.birth_date)} ans` : "Non renseignée"} t="admin-birth" />
          <Line l="Médecin" v={titleName(all[0]?.doctor_name || doctor?.name || "")} t="admin-doctor" />
          <Line l="Rendez-vous" v={ap.upcoming[0] ? whenTxt(ap.upcoming[0]) : "Aucun à venir"} t="admin-next" />
        </div>
        {p.balance_gnf > 0 ? <p className="rounded-xl bg-[#FFF4DC] px-4 py-3 font-semibold text-[#5C4510]" data-testid="admin-balance">Solde à régler : {g(p.balance_gnf)}</p>
          : <p className="rounded-xl bg-[#F4F6F9] px-4 py-3 text-[13.5px] text-[#5B6E85]" data-testid="admin-balance">Aucun solde à régler</p>}
        {edit ? <div><div className="flex gap-2"><input value={phone} onChange={(e) => { setPhone(e.target.value); setPhoneErr(""); }} placeholder="+224 6XX XX XX XX" className={`${fieldCls} ${errBorder(phoneErr)}`} data-testid="admin-phone-input" />
          <button type="button" onClick={savePhone} className="min-h-[44px] px-4 rounded-xl bg-[#1F5FD1] text-white text-sm font-semibold" data-testid="admin-phone-save">Enregistrer</button></div><FieldErr msg={phoneErr} testId="admin-phone-err" /></div>
          : <button type="button" onClick={() => { setPhone(p.phone || ""); setEdit(true); }} className="w-full min-h-[42px] rounded-xl border border-[#DCE4EE] text-sm font-semibold hover:border-[#1F5FD1]" data-testid="admin-edit">Modifier les coordonnées</button>}
        <div><p className="text-[14px] font-semibold mb-1">Historique administratif</p>
          {!all.length && <p className="text-[13px] text-[#5B6E85]">Aucun rendez-vous.</p>}
          <div className="divide-y divide-[#EEF2F6]" data-testid="admin-history">{all.slice(0, 8).map((a) => {
            const paid = invs.filter((i) => i.appointment_id === a.id && i.status === "SUCCESSFUL").reduce((s, i) => s + i.amount_gnf, 0);
            return <div key={a.id} className="flex items-center justify-between gap-2 py-2 text-[13px]" data-testid={`admin-h-${a.id}`}><span>{short(a.date)}, {hFmt(a.start_time)}</span>
              {paid > 0 ? <span className="text-[#34506B]">Réglé, {g(paid)}</span> : <StateChip a={a.date !== todayIso() && ["PENDING", "CONFIRMED"].includes(a.status) ? { ...a, start_time: "23:59" } : a} />}</div>;
          })}</div></div>
        <label className="block text-[14px] font-semibold">Note administrative
          <textarea value={note} onChange={(e) => setNote(e.target.value)} onBlur={saveNote} maxLength={300} rows={2} placeholder="Ajouter une note (jamais médicale)" className={`${fieldCls} mt-1.5 py-2 font-normal`} data-testid="admin-note" /></label>
      </>}
    </SidePanel>
  );
};

const FILTERS = [["all", "Tous"], ["recent", "Vus récemment"], ["upcoming", "Avec rendez-vous"], ["balance", "Avec solde"]];

// Patients du cabinet : une recherche, 4 filtres, tableau (cartes sur téléphone), fiche administrative.
export const SecPatients = ({ doctor, demo, onOpen, onBookNew, refreshKey }) => {
  const [cme] = useClinicMe();
  const [q, setQ] = useState("");
  const [f, setF] = useState("all");
  const [data, setData] = useState(null);
  const [creating, setCreating] = useState(false);
  useEffect(() => {
    if (!doctor) return undefined;
    const t = setTimeout(() => api.get("/patients/mine", { params: { doctor_id: doctor.id, q: q.trim(), filter: f, limit: 50 } }).then(({ data: d }) => setData(d)).catch(() => setData({ items: [], counts: {} })), q ? 250 : 0);
    return () => clearTimeout(t);
  }, [doctor?.id, q, f, refreshKey]); // eslint-disable-line react-hooks/exhaustive-deps
  const items = data?.items || [];
  const c = data?.counts || {};
  return (
    <div className="space-y-4 text-[#0B3A5C]" data-testid="sec-patients">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div><div className="flex flex-wrap items-center gap-x-3 gap-y-1"><h1 className="text-2xl md:text-[28px] font-bold tracking-[-0.3px]">{cme?.roles?.includes("secretaire") ? "Patients de la clinique" : "Patients du cabinet"}</h1>
          {demo && <span className="rounded-full bg-[#E8EEF9] text-[#1F5FD1] text-xs font-semibold px-2.5 py-1">Données de démonstration</span>}</div>
          <p className="text-[13.5px] text-[#34506B]">{titleName(doctor?.name || "")}</p></div>
        <button type="button" onClick={() => setCreating(true)} className="w-full sm:w-auto min-h-[42px] px-4 rounded-xl bg-[#1F5FD1] text-white text-[13.5px] font-semibold hover:bg-[#1A52B8]" data-testid="sp-new">+ Nouveau patient</button>
      </div>
      <section className="bg-white rounded-2xl border border-[#E3E9F0] px-3.5 md:px-5 py-4 space-y-3">
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Nom, téléphone ou identifiant du patient" className={fieldCls} data-testid="sp-search" />
        <div className="flex gap-1.5 overflow-x-auto no-scrollbar" data-testid="sp-filters">{FILTERS.map(([k, l]) => (
          <button key={k} type="button" onClick={() => setF(k)} className={`min-h-[36px] px-3.5 rounded-full border text-[13px] font-semibold whitespace-nowrap ${f === k ? "bg-[#0B3A5C] border-[#0B3A5C] text-white" : "bg-white border-[#DCE4EE]"}`} data-testid={`sp-filter-${k}`}>
            {l}{k !== "all" && <span className="font-normal"> ({c[k] ?? 0})</span>}</button>))}</div>
        {data && !items.length && <p className="py-4 text-sm text-[#5B6E85]" data-testid="sp-empty">{q ? "Aucun patient ne correspond à cette recherche." : "Aucun patient dans cette liste."}</p>}
        {items.length > 0 && <table className="hidden md:table w-full table-fixed text-[13.5px]" data-testid="sp-table">
          <colgroup><col /><col className="w-[124px] xl:w-[150px]" /><col className="w-[84px] xl:w-[110px]" /><col className="w-[164px] xl:w-[190px]" /><col className="w-[104px] xl:w-[110px]" /><col className="w-[44px] xl:w-[56px]" /></colgroup>
          <thead><tr className="text-left text-[12px] text-[#5B6E85] bg-[#F4F6F9]">{["Patient", "Téléphone", "Dernière visite", "Prochain rendez-vous", "Solde", ""].map((h, i) => <th key={i} className="font-semibold px-2.5 py-2 first:rounded-l-lg last:rounded-r-lg">{h}</th>)}</tr></thead>
          <tbody>{items.map((p) => (
            <tr key={p.id} className="border-b border-[#EEF2F6] last:border-0 hover:bg-[#F7FAFF]" data-testid={`sp-row-${p.id}`}>
              <td className="px-2.5 py-2.5"><div className="flex items-center gap-2.5 min-w-0"><Avatar n={p.name} /><span className="min-w-0"><b className="block truncate" title={titleName(p.name)}>{titleName(p.name)}</b><span className="text-[12px] text-[#5B6E85]" data-testid={`sp-code-${p.id}`}>{p.ds_code}</span></span></div></td>
              <td className="px-2.5 py-2.5 whitespace-nowrap" data-testid={`sp-phone-${p.id}`}>{intlMask(p.phone_masked)}</td>
              <td className="px-2.5 py-2.5">{p.last_visit ? short(p.last_visit) : "Aucune"}</td>
              <td className="px-2.5 py-2.5"><NextChip n={p.next} testId={`sp-next-${p.id}`} /></td>
              <td className="px-2.5 py-2.5" data-testid={`sp-bal-${p.id}`}><Balance v={p.balance_gnf} /></td>
              <td className="px-2.5 py-2.5 text-right"><button type="button" onClick={() => onOpen(p.id)} className="font-semibold text-[#1F5FD1] min-h-[32px]" data-testid={`sp-view-${p.id}`}>Voir</button></td>
            </tr>))}</tbody>
        </table>}
        <div className="md:hidden divide-y divide-[#EEF2F6]">{items.map((p) => (
          <div key={p.id} className="py-3 space-y-1.5" data-testid={`sp-card-${p.id}`}>
            <div className="flex items-center gap-2.5"><Avatar n={p.name} /><span className="min-w-0 flex-1"><b className="block truncate">{titleName(p.name)}</b><span className="text-[12px] text-[#5B6E85]">{p.ds_code} · {intlMask(p.phone_masked)}</span></span>
              <button type="button" onClick={() => onOpen(p.id)} className="font-semibold text-[#1F5FD1] min-h-[36px] px-2" data-testid={`sp-mview-${p.id}`}>Voir</button></div>
            <div className="flex items-center justify-between gap-2 text-[13px]"><NextChip n={p.next} />{p.balance_gnf > 0 && <b className="text-[#5C4510]">Solde {g(p.balance_gnf)}</b>}</div>
          </div>))}</div>
      </section>
      {creating && <SidePanel title="Nouveau patient" sub="Informations administratives seulement" onClose={() => setCreating(false)} testId="sp-new-panel">
        <PatientCreate onCreated={(p) => { setCreating(false); setQ(""); onBookNew(p); }} onPick={(p) => { setCreating(false); onOpen(p.id); }} onCancel={() => setCreating(false)} /></SidePanel>}
    </div>
  );
};
