import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { MoreHorizontal } from "lucide-react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import { formatGNF, titleName, hFmt, fmtDur } from "@/lib/format";
import { EncaisserPanel, ReceiptDialog, toCashRow } from "@/components/CashDesk";
import { RescheduleDialog } from "@/components/RescheduleDialog";
import { ClinicTodayCard, SendNurseButton, useClinicBridge, visitOf, ClinicChip, ArriveButton, SendChoice, Tags } from "@/components/clinic/ClinicBridge";
import { hhmmClinic, clinicDate } from "@/lib/clinic";
import { dur } from "@/components/clinic/DirBoard";
import { NewVisitDialog } from "@/components/clinic/NewVisitDialog";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";

const pad = (n) => String(n).padStart(2, "0");
const g = (v) => formatGNF(v).replace(/[\u202f\u00a0]/g, " ");
const hm = (iso) => { if (!iso) return ""; const d = new Date(iso); return `${d.getUTCHours()} h ${pad(d.getUTCMinutes())}`; };
const NOTIFY_DELAY_MIN = 10;
// Présent depuis plus de 4 h sans départ enregistré : à clôturer.
const toClose = (a, now) => !!a.arrived_at && now - new Date(a.arrived_at) > 4 * 36e5 && !["parti", "parti_avant_la_fin"].includes(a.clinicVisit?.status) && !["NO_SHOW", "CANCELLED"].includes(a.status) && (a.clinicVisit || a.status !== "COMPLETED");
const card = "bg-white rounded-2xl border border-[#E3E9F0]";
const btnPri = "inline-flex items-center justify-center gap-1.5 min-h-[32px] px-2.5 rounded-lg bg-[#1F5FD1] text-white text-[12.5px] font-semibold whitespace-nowrap hover:bg-[#1A52B8] transition-colors";
const btnOut = "inline-flex items-center justify-center gap-1.5 min-h-[32px] px-2.5 rounded-lg border-[1.5px] border-[#1F5FD1] text-[#1F5FD1] bg-white text-[12.5px] font-semibold whitespace-nowrap hover:bg-[#E8EEF9] transition-colors";
const btnGhost = "inline-flex items-center justify-center min-h-[38px] px-3.5 rounded-xl border border-[#DCE4EE] bg-white text-[13px] font-semibold text-[#0B3A5C]";

// État d'un rendez-vous, mêmes couleurs partout (accueil, agenda, patients).
export const lateMin = (a, now = new Date()) => { const [h, m] = (a.start_time || "0:0").split(":").map(Number); return now.getUTCHours() * 60 + now.getUTCMinutes() - (h * 60 + m); };
export const apptState = (a, now = new Date()) => {
  if (a.status === "COMPLETED") return ["done", "\u2713 Terminé", "bg-[#EEF2F6] text-[#4E6178]"];
  if (a.status === "NO_SHOW") return ["absent", "Non venu", "border border-dashed border-[#9AA9BA] text-[#5B6E85] bg-white"];
  if (a.status === "CANCELLED") return ["cancel", "Annulé", "bg-[#EEF2F6] text-[#5B6E85]"];
  if (a.status === "IN_PROGRESS" || a.in_consultation) return ["consult", "En consultation", "bg-[#0B3A5C] text-white"];
  if (a.status === "ARRIVED") return ["wait", "En salle d'attente", "bg-[#FFF4DC] text-[#6E5110]"];
  const l = lateMin(a, now);
  if (l > 15) return ["late", `En retard, ${fmtDur(l)}`, "bg-[#FFF4DC] text-[#5C4510] shadow-[inset_0_0_0_1.5px_#F2A516]"];
  return ["todo", "À venir", "bg-[#E8EEF9] text-[#1F5FD1]"];
};
export const StateChip = ({ a, testId }) => {
  const [, l, c] = apptState(a);
  return <span className={`inline-flex rounded-full px-2.5 py-1 text-[12px] font-semibold whitespace-nowrap ${c}`} data-testid={testId}>{l}</span>;
};
const leftAt = (v) => (v.history || []).filter((h) => ["parti", "parti_avant_la_fin"].includes(h.status)).map((h) => h.at).pop();
const Money = ({ r, a, cv }) => (r.due <= 0 && r.fee > 0 ? <b className="text-[#0B3A5C] whitespace-nowrap">Réglé, {g(r.paid || r.fee)}</b>
  : cv?.v && ["parti", "parti_avant_la_fin"].includes(cv.v.status) && !r.due ? <span className="text-[#5B6E85]" data-testid={`sec-money-left-${a.id}`}>Parti à {hFmt(hhmmClinic(leftAt(cv.v))) || "—"}</span>
  : cv?.v?.status === "termine" && !r.due ? <span className="text-[#5C4510] font-semibold" data-testid={`sec-money-depart-${a.id}`}>Départ à faire</span>
  : ["todo", "late"].includes(apptState(a)[0]) && !r.paid && !(cv && cv.key !== "confirme") ? <span className="text-[#5B6E85]">À l&apos;arrivée</span>
    : r.due > 0 ? <b className="text-[#5C4510] whitespace-nowrap">{g(r.due)} à régler</b> : <span className="text-[#5B6E85]">Aucun</span>);

const Act = ({ a, r, onArrived, onPay, onReceipt, full, cv, onClinic }) => {
  const st = apptState(a)[0];
  const w = full ? "w-full" : "";
  if (cv?.key === "confirme") return <ArriveButton v={cv.v} onDone={onClinic} full={full} />;
  if (cv?.key === "accueil") return <SendChoice v={cv.v} onDone={onClinic} full={full} />;
  if (a.walkin) return null;
  if (!cv && ["todo", "late"].includes(st)) return <button type="button" onClick={() => onArrived(a)} className={`${btnOut} ${w}`} data-testid={`sec-arrived-${a.id}`}>Marquer arrivé</button>;
  if (r.due > 0 && !["absent", "cancel"].includes(st)) return <button type="button" onClick={() => onPay(a)} className={`${btnPri} ${w}`} data-testid={`sec-pay-${a.id}`}>Encaisser</button>;
  if (r.paid > 0 || a.payment_status === "PAID") return <button type="button" onClick={() => onReceipt(a)} className={`text-[13.5px] font-semibold text-[#1F5FD1] min-h-[32px] ${full ? "w-full" : ""}`} data-testid={`sec-receipt-${a.id}`}>Reçu</button>;
  return null;
};

// Patient en salle d'attente : heure d'arrivée, attente, prévenir le médecin (trace gardée côté serveur).
const Waiting = ({ a, dr, multi, now, onNotify, nurse, cv }) => {
  const wait = Math.max(0, Math.round((now - new Date(a.arrived_at || now)) / 60000));
  const since = a.notified_at ? Math.round((now - new Date(a.notified_at)) / 60000) : null;
  const stale = since !== null && since >= NOTIFY_DELAY_MIN;
  return (
    <div className="rounded-xl bg-[#F4F6F9] px-3 py-2.5 space-y-2" data-testid={`sec-waiting-${a.id}`}>
      <div className="flex items-center gap-2.5"><span className="w-8 h-8 rounded-full bg-[#E8EEF9] text-[#1F5FD1] text-[11.5px] font-bold flex items-center justify-center shrink-0">{titleName(a.patient_name).split(" ").map((w) => w[0]).slice(0, 2).join("")}</span>
        <span className="min-w-0"><b className="block text-sm truncate" title={titleName(a.patient_name)}>{a.clinicVisit?.yesterday && <span className="mr-1.5 rounded-full bg-[#FFF4DC] text-[#6E5110] px-2 py-0.5 text-[11px] font-semibold" data-testid={`sec-row-yesterday-${a.id}`}>Hier</span>}{titleName(a.patient_name)}</b>
          {toClose(a, now) && <span className="inline-block mt-0.5 rounded-full bg-[#FDE8E8] text-[#B42318] px-2 py-0.5 text-[11px] font-semibold" data-testid={`sec-row-toclose-${a.id}`}>À clôturer</span>}
          {multi && <span className="block text-[12px] text-[#5B6E85]">{dr}</span>}
          <span className="block text-[12px] xl:text-[12.5px] text-[#5B6E85] whitespace-nowrap truncate">Arrivé à {hm(a.arrived_at) || hFmt(a.start_time)} · <span className={stale ? "font-bold text-[#0B3A5C]" : ""} data-testid={`sec-wait-min-${a.id}`}>{dur(wait)} d&apos;attente</span></span></span></div>
      {cv ? <span className="flex flex-wrap gap-1"><ClinicChip c={cv} testId={`sec-waiting-state-${a.id}`} /><Tags v={cv.v} /></span> : since === null ? <button type="button" onClick={() => onNotify(a)} className={`${btnOut} w-full !min-h-[36px]`} data-testid={`sec-notify-${a.id}`}>Prévenir le médecin</button>
        : stale ? <div className="flex items-center justify-between rounded-lg bg-[#EAF1FD] px-3 py-2 text-[13px] font-semibold" data-testid={`sec-notified-${a.id}`}>Prévenu il y a {since} min
          <button type="button" onClick={() => onNotify(a)} className="text-[#1F5FD1] underline" data-testid={`sec-renotify-${a.id}`}>Relancer</button></div>
          : <p className="rounded-lg bg-[#EAF1FD] px-3 py-2 text-[13px] font-semibold" data-testid={`sec-notified-${a.id}`}>✓ Médecin prévenu à {hm(a.notified_at)}</p>}
      {nurse}
    </div>
  );
};

const More = ({ a, onMove, onAbsent, onCancel }) => {
  if (a.walkin || !["CONFIRMED", "PENDING"].includes(a.status)) return <span className="w-9" />;
  return (
    <DropdownMenu>
      <DropdownMenuTrigger className="w-9 h-9 rounded-lg flex items-center justify-center text-[#5B6E85] hover:bg-[#EEF2F6]" aria-label="Plus d'actions" data-testid={`sec-more-${a.id}`}><MoreHorizontal className="w-4 h-4" /></DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        <DropdownMenuItem onClick={() => onMove(a)} data-testid={`sec-move-${a.id}`}>Déplacer</DropdownMenuItem>
        <DropdownMenuItem onClick={() => onAbsent(a)} data-testid={`sec-absent-${a.id}`}>Patient absent</DropdownMenuItem>
        <DropdownMenuItem onClick={() => onCancel(a)} data-testid={`sec-cancel-${a.id}`}>Annuler le rendez-vous</DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
};

const FILTERS = [["all", "Tous"], ["todo", "À accueillir"], ["wait", "En attente"], ["consult", "En consultation"], ["done", "Terminés"]];
const Kpi = ({ l, v, sub, cls = "text-[#0B3A5C]", t }) => (
  <div className={`${card} px-4 py-3.5 min-w-0`} data-testid={t}><p className="text-[13px] text-[#5B6E85]">{l}</p>
    <p className={`text-[22px] md:text-[26px] font-bold leading-tight whitespace-nowrap ${cls}`} data-testid={`${t}-value`}>{v}</p><p className="text-[12.5px] text-[#5B6E85]">{sub}</p></div>
);

// Accueil du secrétariat : 4 chiffres, rendez-vous du jour, salle d'attente, messages internes. Aucun contenu médical.
export const SecretaryToday = ({ appts, invoices, doctor, methods, demo, multi, clinicName, onWalkIn, onBook, onChanged, onAgenda }) => {
  const [inbox, setInbox] = useState(null);
  const [payRow, setPayRow] = useState(null);
  const [receiptRow, setReceiptRow] = useState(null);
  const [moving, setMoving] = useState(null);
  const [f, setF] = useState("all");
  const [, tick] = useState(0);
  const bridge = useClinicBridge();
  const [walk, setWalk] = useState(false);
  useEffect(() => { if (bridge.on) bridge.reload(); }, [appts, bridge.on]); // eslint-disable-line react-hooks/exhaustive-deps
  const cvOf = (a) => visitOf(bridge, a);
  const CK = { confirme: "todo", accueil: "wait", infirmier: "wait", pret: "wait", consult: "consult", retour: "consult", termine: "done", regroupe: "group" };
  useEffect(() => { const t = setInterval(() => tick((n) => n + 1), 60000); return () => clearInterval(t); }, []);
  useEffect(() => {
    api.get("/messages/conversations").then(({ data }) => {
      const c = data.items.filter((x) => x.last_in).sort((x, y) => y.last_in.at.localeCompare(x.last_in.at))[0];
      setInbox({ n: data.items.reduce((s, x) => s + (x.unread || 0), 0), last: c?.last_in || null });
    }).catch(() => setInbox({ n: 0, last: null }));
  }, [appts]);
  const now = new Date();
  const walkRows = bridge.on ? bridge.visits.filter((v) => !v.appointment_id && v.kind === "sans_rdv" && v.status !== "a_venir")
    .map((v) => ({ id: v.id, walkin: true, clinicVisit: v, patient_id: v.patient_id, patient_name: v.patient_name, start_time: hhmmClinic(v.arrived_at) || v.time || "00:00", arrived_at: v.arrived_at, status: "CONFIRMED", fee_gnf: 0 })) : [];
  const live = [...appts.filter((a) => !["CANCELLED", "RESCHEDULED"].includes(a.status)), ...walkRows].sort((x, y) => `${x.clinicVisit?.yesterday ? 0 : 1}${x.start_time}`.localeCompare(`${y.clinicVisit?.yesterday ? 0 : 1}${y.start_time}`));
  const rows = Object.fromEntries(live.map((a) => [a.id, toCashRow(a, invoices)]));
  const st = (a) => { const c = cvOf(a); return c ? (c.key === "confirme" && apptState(a, now)[0] === "late" ? "late" : CK[c.key]) : apptState(a, now)[0]; };
  const waiting = live.filter((a) => st(a) === "wait").sort((x, y) => String(x.arrived_at || x.start_time).localeCompare(String(y.arrived_at || y.start_time)));
  const count = (k) => live.filter((a) => (k === "todo" ? ["todo", "late"].includes(st(a)) : st(a) === k)).length;
  const shown = f === "all" ? live : live.filter((a) => (f === "todo" ? ["todo", "late"].includes(st(a)) : st(a) === f));
  const paidInv = invoices.filter((i) => i.status === "SUCCESSFUL");
  const cashed = paidInv.reduce((s, i) => s + i.amount_gnf, 0);
  const dueRows = live.filter((a) => !["absent"].includes(st(a)) && rows[a.id].due > 0 && !["todo", "late"].includes(st(a)));
  const due = dueRows.reduce((s, a) => s + rows[a.id].due, 0);
  const avgOf = waiting.filter((a) => !a.clinicVisit?.yesterday);
  const avg = avgOf.length ? Math.round(avgOf.reduce((s, a) => s + Math.max(0, (now - new Date(a.arrived_at || now)) / 60000), 0) / avgOf.length) : 0;
  const liveToday = live.filter((a) => !a.clinicVisit?.yesterday);
  const done = liveToday.filter((a) => st(a) === "done").length;
  const act = async (a, status, msg) => {
    try { await api.patch(`/appointments/${a.id}/status`, { status }); toast.success(msg); onChanged(); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
  };
  const cancel = async (a) => {
    if (!window.confirm(`Annuler le rendez-vous de ${titleName(a.patient_name)} ? Le patient est prévenu.`)) return;
    try { await api.post(`/appointments/${a.id}/staff-cancel`, { reason: "Autre", detail: "Annulé par le secrétariat" }); toast.success("Rendez-vous annulé"); onChanged(); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
  };
  const notify = async (a) => {
    try { await api.post(`/appointments/${a.id}/notify-doctor`); toast.success("Médecin prévenu dans la messagerie"); onChanged(); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
  };
  const hdl = { onArrived: (a) => act(a, "ARRIVED", `${titleName(a.patient_name)} est en salle d'attente`), onPay: (a) => setPayRow(rows[a.id]), onReceipt: (a) => setReceiptRow(toCashRow(a, invoices)), onClinic: () => { bridge.reload(); onChanged(); } };
  const Chip = ({ a, testId }) => { const c = cvOf(a); return c ? <span className="inline-flex flex-wrap gap-1"><ClinicChip c={c} testId={testId} /><Tags v={c.v} /></span> : <StateChip a={a} testId={testId} />; };
  const more = { onMove: setMoving, onAbsent: (a) => act(a, "NO_SHOW", `${titleName(a.patient_name)} noté absent`), onCancel: cancel };
  const dr = titleName(doctor?.name || "");
  const when = clinicDate(now);
  return (
    <div className="space-y-4 text-[#0B3A5C]" data-testid="secretary-today">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div><p className="text-[13px] text-[#5B6E85] first-letter:uppercase" data-testid="sec-today-date">{when}</p>
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1"><h1 className="text-2xl md:text-[28px] font-bold tracking-[-0.3px]" data-testid="secretary-hello">Accueil du secrétariat</h1>
            {demo && <span className="rounded-full bg-[#E8EEF9] text-[#1F5FD1] text-xs font-semibold px-2.5 py-1" data-testid="sec-demo-chip">Données de démonstration</span>}</div>
          {!multi && dr && <p className="text-[13.5px] text-[#34506B]" data-testid="sec-doctor-line">{dr}{clinicName ? ` · ${clinicName}` : ""}</p>}</div>
        <div className="flex flex-col sm:flex-row gap-2 w-full sm:w-auto">
          <button type="button" onClick={bridge.on ? () => setWalk(true) : onWalkIn} className={btnGhost + " !min-h-[42px] !px-4"} data-testid="sec-walkin-btn">+ Patient sans rendez-vous</button>
          <button type="button" onClick={onBook} className={btnPri + " !min-h-[42px]"} data-testid="sec-new-appt-btn">+ Nouveau rendez-vous</button>
        </div>
      </div>
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <Kpi t="sec-kpi-appts" l="Rendez-vous du jour" v={liveToday.length} sub={liveToday.length ? `${done} terminé${done > 1 ? "s" : ""}, ${liveToday.length - done} à suivre` : "Aucun rendez-vous"} />
        <Kpi t="sec-kpi-waiting" l="En salle d'attente" v={waiting.length} sub={waiting.length ? `Attente moyenne : ${dur(avg)}` : "Personne en attente"} />
        <Kpi t="sec-kpi-cashed" l="Encaissé aujourd'hui" v={g(cashed)} cls="text-[#1F5FD1]" sub={`${paidInv.length} paiement${paidInv.length > 1 ? "s" : ""}`} />
        <Kpi t="sec-kpi-due" l="Reste à encaisser" v={g(due)} cls="text-[#5C4510]" sub={dueRows.length ? `${dueRows.length} patient${dueRows.length > 1 ? "s" : ""}` : "Aucun paiement en attente"} />
      </div>
      <div className="grid grid-cols-1 xl:grid-cols-[minmax(0,1fr)_300px] gap-4 items-start">
        <section className={`${card} px-3.5 md:px-5 py-4 min-w-0`} data-testid="sec-today-list">
          <div className="flex items-center justify-between gap-2 mb-3"><h2 className="text-[17px] font-semibold">Rendez-vous du jour</h2>
            <button type="button" onClick={onAgenda} className={btnGhost} data-testid="sec-open-agenda">Voir l&apos;agenda</button></div>
          <div className="flex flex-wrap gap-1.5 mb-3 max-w-full" data-testid="sec-filters">{FILTERS.map(([k, l]) => (
            <button key={k} type="button" onClick={() => setF(k)} className={`min-h-[36px] px-3.5 rounded-full border text-[13px] font-semibold whitespace-nowrap ${f === k ? "bg-[#0B3A5C] border-[#0B3A5C] text-white" : "bg-white border-[#DCE4EE]"}`} data-testid={`sec-filter-${k}`}>
              {l}{k !== "all" && <span className="font-normal"> ({count(k)})</span>}</button>))}</div>
          {!shown.length && <p className="text-sm text-[#5B6E85] py-4" data-testid="sec-today-empty">{live.length ? "Aucun rendez-vous dans cette liste." : `Aucun rendez-vous aujourd'hui${dr ? ` pour ${dr}` : ""}.`}</p>}
          {shown.length > 0 && <table className="hidden xl:table w-full table-fixed text-[13.5px]" data-testid="sec-today-table">
            <colgroup><col className="w-[70px]" /><col />{multi && <col className="w-[140px]" />}<col className="w-[160px]" /><col className="w-[170px]" /><col className="w-[130px]" /><col className="w-[36px]" /></colgroup>
            <thead><tr className="text-left text-[12px] text-[#5B6E85] bg-[#F4F6F9]">{["Heure", "Patient", multi && "Médecin", "Statut", "Règlement", "Action", ""].filter((h) => h !== false).map((h, i) => <th key={i} className="font-semibold px-2.5 py-2 first:rounded-l-lg last:rounded-r-lg">{h}</th>)}</tr></thead>
            <tbody>{shown.map((a) => (
              <tr key={a.id} className="border-b border-[#EEF2F6] last:border-0" data-testid={`sec-appt-${a.id}`}>
                <td className="px-2.5 py-3 font-semibold whitespace-nowrap">{hFmt(a.start_time)}</td>
                <td className={`px-2.5 py-3 font-semibold whitespace-nowrap truncate ${st(a) === "absent" ? "line-through text-[#8A9AAE]" : ""}`} title={titleName(a.patient_name)} data-testid={`sec-appt-name-${a.id}`}>{a.clinicVisit?.yesterday && <span className="mr-1.5 rounded-full bg-[#FFF4DC] text-[#6E5110] px-2 py-0.5 text-[11px] font-semibold" data-testid={`sec-appt-yesterday-${a.id}`}>Hier</span>}{titleName(a.patient_name)}{toClose(a, now) && <span className="ml-1.5 rounded-full bg-[#FDE8E8] text-[#B42318] px-2 py-0.5 text-[11px] font-semibold" data-testid={`sec-appt-toclose-${a.id}`}>À clôturer</span>}</td>
                {multi && <td className="px-2.5 py-3 text-[#34506B] whitespace-nowrap truncate">{titleName(a.doctor_name || dr)}</td>}
                <td className="px-2.5 py-3"><Chip a={a} testId={`sec-appt-badge-${a.id}`} /></td>
                <td className="px-2.5 py-3 text-[13px]"><Money r={rows[a.id]} a={a} cv={cvOf(a)} /></td>
                <td className="pl-2.5 pr-1 py-3"><Act a={a} r={rows[a.id]} cv={cvOf(a)} {...hdl} /></td>
                <td className="px-0 py-3 text-right"><More a={a} {...more} /></td>
              </tr>))}</tbody>
          </table>}
          <div className="xl:hidden divide-y divide-[#EEF2F6]">{shown.map((a) => (
            <div key={a.id} className="py-3 space-y-1.5" data-testid={`sec-card-${a.id}`}>
              <div className="flex items-center justify-between gap-2"><b className={`truncate ${st(a) === "absent" ? "line-through text-[#8A9AAE]" : ""}`} title={titleName(a.patient_name)}>{hFmt(a.start_time)} {titleName(a.patient_name)}</b><Chip a={a} testId={`sec-card-badge-${a.id}`} /></div>
              {(a.clinicVisit?.yesterday || toClose(a, now)) && <div className="flex flex-wrap gap-1.5">{a.clinicVisit?.yesterday && <span className="rounded-full bg-[#FFF4DC] text-[#6E5110] px-2 py-0.5 text-[11px] font-semibold" data-testid={`sec-card-yesterday-${a.id}`}>Hier</span>}
                {toClose(a, now) && <span className="rounded-full bg-[#FDE8E8] text-[#B42318] px-2 py-0.5 text-[11px] font-semibold" data-testid={`sec-card-toclose-${a.id}`}>À clôturer</span>}</div>}
              <div className="flex items-center justify-between gap-2 text-[13px]"><Money r={rows[a.id]} a={a} cv={cvOf(a)} />{(rows[a.id].paid > 0 && rows[a.id].due <= 0) && <Act a={a} r={rows[a.id]} cv={cvOf(a)} {...hdl} />}<More a={a} {...more} /></div>
              {!(rows[a.id].paid > 0 && rows[a.id].due <= 0) && <Act a={a} r={rows[a.id]} cv={cvOf(a)} {...hdl} full />}
            </div>))}</div>
        </section>
        <aside className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-1 gap-4 items-start">
          <div className={`${card} px-4 py-4`} data-testid="sec-waiting-card">
            <p className="text-[16px] font-semibold mb-2">Salle d&apos;attente · {waiting.length}</p>
            {!waiting.length ? <p className="rounded-xl bg-[#F4F6F9] px-3 py-4 text-center text-sm text-[#5B6E85]" data-testid="sec-waiting-empty">Aucun patient en attente</p>
              : <div className="space-y-2">{waiting.map((a) => <Waiting key={a.id} a={a} dr={titleName(a.doctor_name || dr)} multi={multi} now={now} onNotify={notify} cv={cvOf(a)}
                nurse={bridge.on && cvOf(a)?.key === "accueil" && <SendChoice v={cvOf(a).v} onDone={hdl.onClinic} full />} />)}</div>}
          </div>
          <div className={`${card} px-4 py-4`} data-testid="sec-last-message">
            <div className="flex items-center justify-between gap-2 mb-2"><p className="text-[16px] font-semibold">Messages internes</p>
              {inbox?.n > 0 && <span className="rounded-full bg-[#E8EEF9] text-[#1F5FD1] text-xs font-semibold px-2.5 py-1" data-testid="sec-msg-new">{inbox.n} nouveau{inbox.n > 1 ? "x" : ""}</span>}</div>
            {inbox?.last ? <p className="rounded-xl bg-[#F4F6F9] px-3 py-2.5 text-[13px] text-[#34506B] mb-2.5 line-clamp-3" data-testid="sec-msg-last">{titleName(inbox.last.from || dr)} : « {inbox.last.text} »</p>
              : <p className="text-sm text-[#5B6E85] mb-2.5">Aucun message reçu.</p>}
            <Link to="/caisse?tab=messages" className={`${btnGhost} w-full`} data-testid="sec-open-messages">Ouvrir la messagerie</Link>
          </div>
        </aside>
      </div>
      {bridge.on && <ClinicTodayCard bridge={bridge} />}
      {walk && <NewVisitDialog kind="sans_rdv" doctors={bridge.doctors} onClose={() => setWalk(false)} onDone={() => { setWalk(false); bridge.reload(); onChanged(); }} />}
      {payRow && doctor && <EncaisserPanel row={payRow} doctorId={doctor.id} methods={methods} onClose={() => setPayRow(null)} onPaid={() => { setPayRow(null); onChanged(); }} />}
      {receiptRow && <ReceiptDialog row={receiptRow} invoices={invoices} onClose={() => setReceiptRow(null)} />}
      <RescheduleDialog appt={moving} staff onClose={() => setMoving(null)} onDone={() => { setMoving(null); onChanged(); }} />
    </div>
  );
};
