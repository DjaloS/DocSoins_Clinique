import { useEffect, useState } from "react";
import { ChevronDown } from "lucide-react";
import api from "@/lib/api";
import { formatGNF, titleName, hFmt, METHOD_LABELS } from "@/lib/format";
import { EncaisserPanel, ReceiptDialog, toCashRow } from "@/components/CashDesk";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { isoOf, todayIso, fieldCls } from "@/components/staff/SidePanel";

const n0 = (v) => Number(v || 0).toLocaleString("fr-FR").replace(/[\u202f\u00a0]/g, " ");
const g = (v) => formatGNF(v).replace(/[\u202f\u00a0]/g, " ");
const shortD = (iso) => new Date(`${iso}T12:00:00Z`).toLocaleDateString("fr-FR", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
const SEEN = ["ARRIVED", "COMPLETED", "IN_PROGRESS"];
const shift = (iso, n) => { const d = new Date(`${iso}T12:00:00Z`); d.setUTCDate(d.getUTCDate() + n); return isoOf(d); };
// Période : [début, fin, libellé].
const period = (k, custom) => {
  const t = todayIso();
  const d = new Date(`${t}T12:00:00Z`);
  if (k === "yesterday") { const y = shift(t, -1); return [y, y, `Hier · ${shortD(y)}`]; }
  if (k === "week") { const m = shift(t, -((d.getUTCDay() + 6) % 7)); return [m, shift(m, 6), `Cette semaine · ${shortD(m).replace(/ \d{4}$/, "")} au ${shortD(shift(m, 6))}`]; }
  if (k === "month") { const f = `${t.slice(0, 8)}01`; const l = isoOf(new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 0, 12))); return [f, l, `Ce mois · ${d.toLocaleDateString("fr-FR", { month: "long", year: "numeric", timeZone: "UTC" })}`]; }
  if (k === "custom" && custom) return [custom, custom, shortD(custom)];
  return [t, t, `Aujourd'hui · ${shortD(t)}`];
};
const lastInv = (r, invs) => invs.filter((i) => i.appointment_id === r.id && i.status === "SUCCESSFUL").sort((x, y) => String(x.created_at).localeCompare(String(y.created_at))).pop();
const Status = ({ r, inv, short }) => (r.due <= 0 ? <span className="inline-flex rounded-full px-2.5 py-1 text-[12px] font-semibold bg-[#EEF2F6] text-[#4E6178] whitespace-nowrap" data-testid={`sc-status-${r.id}`}>✓ Réglé{!short && inv ? `, ${(METHOD_LABELS[inv.method] || "").replace(/^Espèces$/, "espèces")}` : ""}</span>
  : <span className="inline-flex rounded-full px-2.5 py-1 text-[12px] font-semibold bg-[#FFF4DC] text-[#5C4510] whitespace-nowrap" data-testid={`sc-status-${r.id}`}>{r.paid > 0 ? "Partiel" : "À encaisser"}</span>);

const exportCsv = (rows, invs, from) => {
  const q = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
  const head = ["Patient", "Numéro de reçu", "Date", "Heure", "Montant", "Réglé", "Solde", "Moyen de paiement", "Référence"];
  const lines = rows.map(({ r, a }) => { const i = lastInv(r, invs); return [titleName(r.name), i?.reference || "", a.date.split("-").reverse().join("/"), r.time, r.fee, r.paid, r.due, i ? METHOD_LABELS[i.method] || i.method : "", i?.note || ""].map(q).join(";"); });
  const url = URL.createObjectURL(new Blob(["\uFEFF" + [head.map(q).join(";"), ...lines].join("\r\n")], { type: "text/csv;charset=utf-8" }));
  const el = Object.assign(document.createElement("a"), { href: url, download: `caisse-${from}.csv` });
  document.body.appendChild(el); el.click(); el.remove(); URL.revokeObjectURL(url);
};

// Page Caisse du secrétariat : période, 3 chiffres, filtres, tableau (cartes sur téléphone), export.
export const SecCash = ({ doctor, clinicName, demo, methods, tick, onChanged }) => {
  const [pk, setPk] = useState("today");
  const [custom, setCustom] = useState("");
  const [appts, setAppts] = useState([]);
  const [invs, setInvs] = useState([]);
  const [cv, setCv] = useState([]);
  const [f, setF] = useState("all");
  const [q, setQ] = useState("");
  const [mode, setMode] = useState("all");
  const [pay, setPay] = useState(null);
  const [receipt, setReceipt] = useState(null);
  const [from, to, label] = period(pk, custom);
  const load = () => {
    if (!doctor) return;
    const f0 = pk === "today" ? shift(from, -1) : from;
    api.get("/appointments/doctor", { params: { doctor_id: doctor.id, from_date: f0, to_date: to } }).then(({ data }) => setAppts(data.items)).catch(() => {});
    api.get("/billing/invoices", { params: { doctor_id: doctor.id, from_date: f0, to_date: to } }).then(({ data }) => setInvs(data.items)).catch(() => {});
    if (clinicName && from === to) api.get("/clinic/billing", { params: pk === "today" ? {} : { date: from } }).then(({ data }) => setCv(data.items.filter((x) => ["Terminé", "Parti"].includes(x.visit_status)))).catch(() => setCv([]));
  };
  useEffect(load, [doctor?.id, from, to, tick]); // eslint-disable-line react-hooks/exhaustive-deps
  const all = appts.filter((a) => !["CANCELLED", "RESCHEDULED"].includes(a.status) && a.payment_status !== "FREE" && (a.fee_gnf || 0) > 0)
    .map((a) => ({ a, r: toCashRow(a, invs) })).filter(({ a, r }) => (SEEN.includes(a.status) || a.in_consultation || r.paid > 0) && (a.date >= from || r.due > 0))
    .sort((x, y) => `${x.a.date}${x.a.start_time}`.localeCompare(`${y.a.date}${y.a.start_time}`));
  const noFee = [...appts.filter((a) => !a.fee_gnf && a.status === "COMPLETED" && a.date >= from).map((a) => ({ id: a.id, name: a.patient_name })),
    ...cv.filter((x) => !appts.some((a) => a.clinic_visit_id === x.visit_id && a.fee_gnf > 0)).map((x) => ({ id: x.visit_id, name: x.patient_name, tn: x.tracking_number, y: x.yesterday }))];
  const paidInv = invs.filter((i) => i.status === "SUCCESSFUL" && (i.paid_at || i.date || "").slice(0, 10) >= from);
  const dueAll = all.filter(({ r }) => r.due > 0);
  const needle = q.trim().toLowerCase();
  const rows = all.filter(({ r }) => (f === "all" || (f === "due" ? r.due > 0 : r.due <= 0))
    && (!needle || titleName(r.name).toLowerCase().includes(needle) || invs.some((i) => i.appointment_id === r.id && String(i.reference || "").toLowerCase().includes(needle)))
    && (mode === "all" || invs.some((i) => i.appointment_id === r.id && i.status === "SUCCESSFUL" && i.method === mode)));
  const sum = (k) => rows.reduce((s, { r }) => s + r[k], 0);
  const kpis = [["Encaissé", g(paidInv.reduce((s, i) => s + i.amount_gnf, 0)), `${paidInv.length} règlement${paidInv.length > 1 ? "s" : ""}`, "text-[#1F5FD1]", "sc-cashed"],
    ["À encaisser", g(dueAll.reduce((s, { r }) => s + r.due, 0)), `${dueAll.length} patient${dueAll.length > 1 ? "s" : ""}`, "text-[#5C4510]", "sc-due"],
    ["Facturé", g(all.reduce((s, { r }) => s + r.fee, 0)), `${all.length} consultation${all.length > 1 ? "s" : ""}, hors rendez-vous à venir`, "text-[#0B3A5C]", "sc-billed"]];
  const pill = (on) => `shrink-0 min-h-[36px] px-3.5 rounded-full border text-[13px] font-semibold whitespace-nowrap ${on ? "bg-[#0B3A5C] border-[#0B3A5C] text-white" : "bg-white border-[#DCE4EE]"}`;
  const Act = ({ r, full }) => (r.due > 0 ? <button type="button" onClick={() => setPay(r)} className={`${full ? "w-full min-h-[42px]" : "min-h-[32px] px-3"} rounded-lg bg-[#1F5FD1] text-white text-[13px] font-semibold hover:bg-[#1A52B8]`} data-testid={`sc-pay-${r.id}`}>Encaisser</button>
    : <button type="button" onClick={() => setReceipt(r)} className="text-[13px] font-semibold text-[#1F5FD1] min-h-[32px] whitespace-nowrap" data-testid={`sc-receipt-${r.id}`}>Voir le reçu</button>);
  return (
    <div className="space-y-4 text-[#0B3A5C]" data-testid="sec-cash">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div><div className="flex flex-wrap items-center gap-x-3 gap-y-1"><h1 className="text-2xl md:text-[28px] font-bold tracking-[-0.3px]">Caisse</h1>
          {demo && <span className="rounded-full bg-[#E8EEF9] text-[#1F5FD1] text-xs font-semibold px-2.5 py-1">Données de démonstration</span>}</div>
          <p className="text-[13.5px] text-[#34506B]" data-testid="sc-subtitle">{clinicName || "Cabinet"}{doctor ? `, ${titleName(doctor.name)}` : ""}</p></div>
        <div className="flex gap-2 w-full sm:w-auto">
          <DropdownMenu><DropdownMenuTrigger className="flex-1 sm:flex-none inline-flex items-center justify-center gap-1.5 min-h-[42px] px-3.5 rounded-xl border border-[#DCE4EE] bg-white text-[13px] font-semibold whitespace-nowrap" data-testid="sc-period">{label}<ChevronDown className="w-4 h-4" /></DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="w-[230px]">
              {[["today", "Aujourd'hui"], ["yesterday", "Hier"], ["week", "Cette semaine"], ["month", "Ce mois"]].map(([k, l]) => <DropdownMenuItem key={k} onClick={() => setPk(k)} data-testid={`sc-period-${k}`}>{l}</DropdownMenuItem>)}
              <div className="px-2 py-1.5"><p className="text-[12.5px] text-[#5B6E85] mb-1">Choisir une date</p>
                <input type="date" max={todayIso()} value={custom} onChange={(e) => { setCustom(e.target.value); if (e.target.value) setPk("custom"); }} className="w-full min-h-[36px] rounded-lg border border-[#C4D2E4] px-2 text-sm" data-testid="sc-period-date" /></div>
            </DropdownMenuContent></DropdownMenu>
          <button type="button" onClick={() => exportCsv(rows, invs, from)} disabled={!rows.length} className="flex-1 sm:flex-none min-h-[42px] px-4 rounded-xl border border-[#DCE4EE] bg-white text-[13px] font-semibold disabled:opacity-50" data-testid="sc-export">Exporter</button>
        </div>
      </div>
      <div className="bg-white rounded-2xl border border-[#E3E9F0] grid grid-cols-1 md:grid-cols-3 divide-y md:divide-y-0 divide-[#EEF2F6]" data-testid="sc-kpis">{kpis.map(([l, v, s, c, t]) => (
        <div key={t} className="px-4 py-3 md:py-4 flex md:block items-center justify-between gap-3 min-w-0" data-testid={t}>
          <div className="md:hidden min-w-0"><p className="text-[13px] font-semibold">{l}</p><p className="text-[12px] text-[#5B6E85]">{s}</p></div>
          <p className="hidden md:block text-[13px] text-[#5B6E85]">{l}</p>
          <p className={`text-[18px] md:text-[26px] font-bold whitespace-nowrap ${c}`} data-testid={`${t}-value`}>{v}</p>
          <p className="hidden md:block text-[12.5px] text-[#5B6E85]">{s}</p></div>))}</div>
      <section className="bg-white rounded-2xl border border-[#E3E9F0] px-3.5 md:px-5 py-4 space-y-3 min-w-0">
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex gap-1.5 overflow-x-auto no-scrollbar max-w-full" data-testid="sc-filters">
            {[["all", "Tous"], ["due", "À encaisser"], ["paid", "Réglés"]].map(([k, l]) => <button key={k} type="button" onClick={() => setF(k)} className={pill(f === k)} data-testid={`sc-filter-${k}`}>{l}{k !== "all" && <span className="font-normal"> ({k === "due" ? dueAll.length : all.length - dueAll.length})</span>}</button>)}</div>
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Patient ou numéro de reçu" className={`${fieldCls} !min-h-[38px] flex-1 min-w-[160px]`} data-testid="sc-search" />
          <select value={mode} onChange={(e) => setMode(e.target.value)} className="min-h-[38px] rounded-xl border border-[#DCE4EE] bg-white px-3 text-[13px] font-semibold" data-testid="sc-mode">
            <option value="all">Tous les modes</option>{methods.map((m) => <option key={m} value={m}>{METHOD_LABELS[m]}</option>)}</select>
        </div>
        {!rows.length && <p className="py-5 text-center text-sm text-[#5B6E85]" data-testid="sc-empty">Aucun paiement sur cette période</p>}
        {noFee.length > 0 && <div className="rounded-xl bg-[#F4F6F9] px-4 py-3 my-2 text-[13px] text-[#34506B]" data-testid="sc-no-fee">{noFee.map((a) => <p key={a.id} data-testid={`sc-no-fee-${a.id}`}><b className="text-[#0B3A5C]">{a.y && "Hier · "}{titleName(a.name)}</b>{a.tn && ` · n° ${a.tn}`} · Terminé · Aucun acte facturé (0 GNF), rien à encaisser</p>)}</div>}
        {rows.length > 0 && <table className="hidden md:table w-full table-fixed text-[13.5px]" data-testid="sc-table">
          <colgroup><col /><col className="w-[64px]" /><col className="w-[84px]" /><col className="w-[80px]" /><col className="w-[80px]" /><col className="w-[150px] xl:w-[180px]" /><col className="w-[104px]" /></colgroup>
          <thead><tr className="text-left text-[12px] text-[#5B6E85] bg-[#F4F6F9]">{["Patient", "Heure", "Montant", "Réglé", "Solde", "Statut", "Action"].map((h) => <th key={h} className="font-semibold px-2 py-2 first:rounded-l-lg last:rounded-r-lg">{h}</th>)}</tr></thead>
          <tbody>{rows.map(({ r, a }) => (
            <tr key={r.id} className={`border-b border-[#EEF2F6] ${r.due > 0 ? "bg-[#F7FAFF]" : ""}`} data-testid={`sc-row-${r.id}`}>
              <td className="px-2 py-2.5 font-semibold truncate" title={titleName(r.name)}>{titleName(r.name)}</td>
              <td className="px-2 py-2.5 whitespace-nowrap">{pk === "today" || pk === "yesterday" || pk === "custom" ? r.time : `${a.date.slice(8)}/${a.date.slice(5, 7)}`}</td>
              <td className="px-2 py-2.5">{n0(r.fee)}</td><td className="px-2 py-2.5">{n0(r.paid)}</td>
              <td className={`px-2 py-2.5 ${r.due > 0 ? "font-bold text-[#5C4510]" : ""}`} data-testid={`sc-due-${r.id}`}>{n0(r.due)}</td>
              <td className="px-2 py-2.5 truncate"><Status r={r} inv={lastInv(r, invs)} /></td>
              <td className="px-2 py-2.5"><Act r={r} /></td>
            </tr>))}
            <tr className="bg-[#F4F6F9] font-bold" data-testid="sc-totals"><td colSpan={2} className="px-2 py-2.5 rounded-l-lg whitespace-nowrap">Totaux, {new Set(rows.map(({ r }) => r.patient_id)).size} patients</td>
              <td className="px-2 py-2.5">{n0(sum("fee"))}</td><td className="px-2 py-2.5">{n0(sum("paid"))}</td><td className="px-2 py-2.5">{n0(sum("due"))}</td><td /><td className="rounded-r-lg" /></tr></tbody>
        </table>}
        <div className="md:hidden divide-y divide-[#EEF2F6]">{rows.map(({ r }) => (
          <div key={r.id} className="py-3 space-y-1.5" data-testid={`sc-card-${r.id}`}>
            <div className="flex items-center justify-between gap-2"><b className="truncate" title={titleName(r.name)}>{titleName(r.name)}</b><Status r={r} short /></div>
            <div className="flex items-center justify-between gap-2 text-[13px]">{r.due > 0 ? <b className="text-[#5C4510]">Solde {g(r.due)}</b> : <span>{g(r.fee)}</span>}{r.due <= 0 && <Act r={r} />}</div>
            {r.due > 0 && <Act r={r} full />}
          </div>))}</div>
        <p className="text-[12px] text-[#5B6E85]">Montants en GNF.</p>
      </section>
      {pay && doctor && <EncaisserPanel row={pay} doctorId={doctor.id} methods={methods} onClose={() => setPay(null)} onPaid={() => { setPay(null); load(); onChanged(); }} />}
      {receipt && <ReceiptDialog row={receipt} invoices={invs} onClose={() => setReceipt(null)} />}
    </div>
  );
};
