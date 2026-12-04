import { useEffect, useMemo, useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import { formatGNF, titleName, hFmt } from "@/lib/format";
import { apptState, StateChip } from "@/components/SecretaryToday";
import { useClinicBridge, visitOf, ClinicChip, ArriveButton, SendChoice, Tags } from "@/components/clinic/ClinicBridge";
import { CSTATES, stateLabel } from "@/lib/clinicStates";
import { toCashRow } from "@/components/CashDesk";
import { RescheduleDialog } from "@/components/RescheduleDialog";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle } from "@/components/ui/alert-dialog";
import { isoOf, todayIso } from "@/components/staff/SidePanel";

const ROW = 56;
const g = (v) => formatGNF(v).replace(/[\u202f\u00a0]/g, " ");
const mins = (t) => Number(t.slice(0, 2)) * 60 + Number(t.slice(3, 5));
const addDays = (iso, n) => { const d = new Date(`${iso}T12:00:00Z`); d.setUTCDate(d.getUTCDate() + n); return isoOf(d); };
const fmt = (iso, o) => new Date(`${iso}T12:00:00Z`).toLocaleDateString("fr-FR", { ...o, timeZone: "UTC" });
const cap = (s) => s.replace(/^./, (c) => c.toUpperCase());
const SEEN = ["ARRIVED", "COMPLETED", "IN_PROGRESS"];
const seen = (a) => SEEN.includes(a.status) || a.in_consultation;
// État affiché : le retard ne compte que pour aujourd'hui.
const agState = (a) => (a.status === "ARRIVED" && a.date < todayIso() ? ["cancel", "Arrivé, non consulté"] : a.date !== todayIso() && ["PENDING", "CONFIRMED"].includes(a.status) && !a.in_consultation ? ["todo", "À venir"] : apptState(a));
const CARD = { todo: "bg-[#E8EEF9] border-l-[3px] border-[#1F5FD1]", wait: "bg-[#FFF4DC] border-l-[3px] border-[#F2A516]", late: "bg-[#FFF4DC] ring-[1.5px] ring-inset ring-[#F2A516]",
  consult: "bg-[#0B3A5C] text-white", done: "bg-[#EEF2F6] text-[#4E6178] border-l-[3px] border-[#9AA9BA]", absent: "bg-white border border-dashed border-[#9AA9BA] text-[#5B6E85]", cancel: "bg-[#EEF2F6] text-[#5B6E85]" };
const LEGEND = [["todo", "À venir"], ["wait", "En salle d'attente"], ["late", "En retard"], ["consult", "En consultation"], ["done", "Terminé"], ["absent", "Non venu"]];
const HATCH = "bg-[repeating-linear-gradient(135deg,#F4F6F9_0_6px,#EBEFF4_6px_8px)]";
const seg = (on) => `min-h-[34px] px-3.5 rounded-lg text-[13px] font-semibold transition-colors ${on ? "bg-[#0B3A5C] text-white" : "text-[#0B3A5C]"}`;

const Money = ({ r, a }) => (r.due <= 0 && r.fee > 0 && (r.paid > 0 || a.payment_status === "PAID") ? `Réglé, ${g(r.paid || r.fee)}` : seen(a) && r.due > 0 ? `${g(r.due)} à régler` : "À l'arrivée");

// Petit panneau d'un rendez-vous : patient, heure, état, règlement, actions.
const ApptPop = ({ a, row, compact, onArrived, onPay, onMove, onCancel, cv, onClinic }) => {
  const [st, label0] = agState(a);
  const label = cv ? (cv.key === "regroupe" ? "Regroupé" : stateLabel(cv.key, cv.v.sent_to_nurse_at)) : label0;
  const look = cv ? CSTATES[cv.key][1] : CARD[st];
  const today = a.date === todayIso();
  const open = ["PENDING", "CONFIRMED"].includes(a.status);
  const btn = "w-full min-h-[38px] rounded-lg text-[13px] font-semibold transition-colors";
  return (
    <Popover>
      <PopoverTrigger asChild>
        <button type="button" className={`w-full h-full text-left rounded-lg px-2 py-1 overflow-hidden ${look} hover:brightness-[.97]`} data-testid={`ag-appt-${a.id}`} title={`${titleName(a.patient_name)}, ${hFmt(a.start_time)}, ${label}`}>
          <b className={`block text-[12.5px] leading-tight truncate ${st === "absent" ? "line-through" : ""}`}>{titleName(a.patient_name)}</b>
          <span className="block text-[11.5px] leading-tight truncate opacity-90">{compact ? label : `${hFmt(a.start_time)} · ${label}`}</span>
        </button>
      </PopoverTrigger>
      <PopoverContent align="start" className="w-[260px] p-3.5 space-y-2.5 text-[#0B3A5C]" data-testid={`ag-pop-${a.id}`}>
        <div><b className="block">{titleName(a.patient_name)}</b><span className="text-[13px] text-[#5B6E85]">{cap(fmt(a.date, { weekday: "long", day: "numeric", month: "long" }))}, {hFmt(a.start_time)}</span></div>
        <div className="flex items-center justify-between gap-2 text-[13px]">{cv ? <ClinicChip c={cv} testId={`ag-pop-state-${a.id}`} /> : <StateChip a={st === "todo" ? { ...a, status: "CONFIRMED", start_time: "23:59" } : a} testId={`ag-pop-state-${a.id}`} />}
          <span className={row.due > 0 && seen(a) ? "font-semibold text-[#5C4510]" : "text-[#34506B]"} data-testid={`ag-pop-money-${a.id}`}><Money r={row} a={a} /></span></div>
        {cv?.key === "confirme" && today && <ArriveButton v={cv.v} onDone={onClinic} full />}
        {cv?.key === "accueil" && <SendChoice v={cv.v} onDone={onClinic} full />}
        {cv && <div className="flex flex-wrap gap-1"><Tags v={cv.v} /></div>}
        {!cv && today && ["todo", "late"].includes(st) && <button type="button" onClick={() => onArrived(a)} className={`${btn} border-[1.5px] border-[#1F5FD1] text-[#1F5FD1]`} data-testid={`ag-arrived-${a.id}`}>Marquer arrivé</button>}
        {seen(a) && row.due > 0 && <button type="button" onClick={() => onPay(a)} className={`${btn} bg-[#1F5FD1] text-white`} data-testid={`ag-pay-${a.id}`}>Encaisser</button>}
        {open && <button type="button" onClick={() => onMove(a)} className={`${btn} border border-[#DCE4EE]`} data-testid={`ag-move-${a.id}`}>Déplacer</button>}
        {open && <button type="button" onClick={() => onCancel(a)} className={`${btn} text-[#5B6E85] underline`} data-testid={`ag-cancel-${a.id}`}>Annuler le rendez-vous</button>}
      </PopoverContent>
    </Popover>
  );
};

const NowLine = ({ top, label }) => (
  <div className="absolute left-0 right-0 z-10 pointer-events-none" style={{ top }} data-testid="ag-now-line">
    <div className="relative h-0 border-t-2 border-[#E2762B]"><span className="absolute -left-1 -top-[5px] w-2 h-2 rounded-full bg-[#E2762B]" />{label && <span className="absolute -top-4 left-1 text-[11px] font-semibold text-[#E2762B]">{label}</span>}</div></div>
);

// Agenda du secrétariat : semaine (lundi à samedi) ou jour, matin / après-midi, créneau libre cliquable.
export const SecAgenda = ({ doctor, doctors, setDoctorId, clinicName, demo, todayAppts, onBook, onPay, preset, onChanged }) => {
  const [anchor, setAnchor] = useState(todayIso());
  const bridge = useClinicBridge();
  useEffect(() => { if (bridge.on) bridge.reload(); }, [todayAppts, bridge.on]); // eslint-disable-line react-hooks/exhaustive-deps
  const [view, setView] = useState("week");
  const [half, setHalf] = useState(new Date().getUTCHours() < 13 ? "am" : "pm");
  const [sel, setSel] = useState(todayIso());
  const [data, setData] = useState(null);
  const [invs, setInvs] = useState([]);
  const [moving, setMoving] = useState(null);
  const [canceling, setCanceling] = useState(null);
  const [, tick] = useState(0);
  useEffect(() => { const t = setInterval(() => tick((n) => n + 1), 60000); return () => clearInterval(t); }, []);
  const base = view === "day" ? sel : anchor;
  const load = () => { if (doctor) api.get(`/schedules/${doctor.id}/week`, { params: { start: base } }).then(({ data: d }) => setData(d)).catch(() => setData(null)); };
  useEffect(load, [doctor?.id, base, todayAppts]); // eslint-disable-line react-hooks/exhaustive-deps
  const days = useMemo(() => (data?.days || []).filter((d) => d.weekday < 6 || !d.closed_reason), [data]);
  const shownDays = view === "day" ? days.filter((d) => d.date === sel) : days;
  const from = view === "day" ? sel : days[0]?.date;
  const to = view === "day" ? sel : days[days.length - 1]?.date;
  useEffect(() => { if (doctor && from && to) api.get("/billing/invoices", { params: { doctor_id: doctor.id, from_date: from, to_date: to } }).then(({ data: d }) => setInvs(d.items)).catch(() => setInvs([])); }, [doctor?.id, from, to, todayAppts]); // eslint-disable-line react-hooks/exhaustive-deps
  const live = Object.fromEntries((todayAppts || []).map((a) => [a.id, a]));
  const appt = (it) => (it?.appointment ? { ...it.appointment, ...(live[it.appointment.id] || {}) } : null);
  const ext = (d) => (d.extra || []).map((a) => ({ ...a, ...(live[a.id] || {}), start_time: a.start_time.slice(0, 5) }));
  const inHalf = (t) => (half === "am" ? t < "13:00" : t >= "13:00");
  const times = [...new Set(shownDays.flatMap((d) => [...d.items.map((i) => i.slot.start_time), ...ext(d).map((a) => a.start_time)]).filter(inHalf))].sort();
  const dur = data?.duration || 30;
  const now = new Date();
  const nowMin = now.getUTCHours() * 60 + now.getUTCMinutes();
  const today = todayIso();
  const nowTop = (() => { if (!times.length) return null; const f = mins(times[0]); const l = mins(times[times.length - 1]) + dur; if (nowMin < f || nowMin > l) return null; let i = times.findIndex((t, k) => mins(t) <= nowMin && (k === times.length - 1 || mins(times[k + 1]) > nowMin)); i = Math.max(i, 0); return i * ROW + Math.min(1, (nowMin - mins(times[i])) / dur) * ROW; })();
  const periodAppts = shownDays.flatMap((d) => [...d.items.map(appt).filter(Boolean), ...ext(d)]).filter((a) => !["CANCELLED", "RESCHEDULED"].includes(a.status));
  const billed = periodAppts.filter(seen);
  const paid = invs.filter((i) => i.status === "SUCCESSFUL");
  const dueRows = billed.map((a) => toCashRow(a, invs)).filter((r) => r.due > 0);
  const arrived = async (a) => {
    try { await api.patch(`/appointments/${a.id}/status`, { status: "ARRIVED" }); toast.success(`${titleName(a.patient_name)} est en salle d'attente`); onChanged(); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
  };
  const cancel = async () => {
    const a = canceling; setCanceling(null);
    try { await api.post(`/appointments/${a.id}/staff-cancel`, { reason: "Autre", detail: "Annulé par le secrétariat" }); toast.success("Rendez-vous annulé, le patient est prévenu"); onChanged(); load(); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
  };
  const step = (n) => { if (view === "day") { setSel(addDays(sel, n)); } else { setAnchor(addDays(anchor, 7 * n)); setSel(addDays(sel, 7 * n)); } };
  const label = view === "day" ? cap(fmt(sel, { weekday: "long", day: "numeric", month: "long", year: "numeric" }))
    : days.length ? `${fmt(days[0].date, { day: "numeric" })} au ${fmt(days[days.length - 1].date, { day: "numeric", month: "long", year: "numeric" })}` : "";
  const popProps = { onArrived: arrived, onPay: (a) => onPay(a, invs), onMove: setMoving, onCancel: setCanceling, onClinic: () => { bridge.reload(); onChanged?.(); } };
  const Cell = ({ d, t }) => {
    const it = d.items.find((i) => i.slot.start_time === t);
    const exs = ext(d).filter((x) => x.start_time === t && !["CANCELLED", "RESCHEDULED"].includes(x.status));
    const a = appt(it) || exs[0];
    const past = d.date < today || (d.date === today && mins(t) + dur <= nowMin) || it?.state === "past";
    const chosen = preset && preset.date === d.date && preset.time === t;
    return (
      <div className={`border-b border-[#EEF2F6] p-[3px] flex gap-[3px] ${past && !a && d.date === today ? HATCH : ""}`} style={{ height: ROW }}>
        {a && !["CANCELLED", "RESCHEDULED"].includes(a.status) ? [a, ...exs.filter((x) => x.id !== a.id)].map((x) => <div key={x.id} className="flex-1 min-w-0"><ApptPop a={x} row={toCashRow(x, invs)} compact={view === "week"} cv={x.date === todayIso() ? visitOf(bridge, x) : null} {...popProps} /></div>)
          : it && it.state === "free" && !past && !d.closed_reason ? <button type="button" onClick={() => onBook({ date: d.date, time: t })} className={`group w-full h-full rounded-lg text-[12.5px] font-semibold text-[#1F5FD1] ${chosen ? "border-2 border-dashed border-[#1F5FD1] bg-[#F4F8FF]" : "hover:border-2 hover:border-dashed hover:border-[#7FA6F0] hover:bg-[#F4F8FF]"}`} data-testid={`ag-free-${d.date}-${t}`}>
            <span className={chosen ? "" : "opacity-0 group-hover:opacity-100"}>+ {hFmt(t)}</span></button> : null}
      </div>
    );
  };
  const selDay = days.find((d) => d.date === sel);
  const dayItems = (selDay ? [...selDay.items.map(appt).filter(Boolean), ...ext(selDay)] : []).filter((a) => a && !["CANCELLED", "RESCHEDULED"].includes(a.status) && inHalf(a.start_time)).sort((x, y) => x.start_time.localeCompare(y.start_time));
  const nowIdx = sel === today ? dayItems.findIndex((a) => mins(a.start_time) > nowMin) : -2;
  return (
    <div className="space-y-4 text-[#0B3A5C]" data-testid="sec-agenda">
      <div><div className="flex flex-wrap items-center gap-x-3 gap-y-1"><h1 className="text-2xl md:text-[28px] font-bold tracking-[-0.3px]">Agenda</h1>
        {demo && <span className="rounded-full bg-[#E8EEF9] text-[#1F5FD1] text-xs font-semibold px-2.5 py-1">Données de démonstration</span>}</div>
        <p className="text-[13.5px] text-[#34506B]">{clinicName || "Cabinet"}</p></div>
      <div className="flex flex-col xl:flex-row xl:items-center gap-2" data-testid="ag-toolbar"><div className="flex items-center gap-2">
        <button type="button" onClick={() => { setAnchor(today); setSel(today); }} className="min-h-[38px] px-3.5 rounded-xl border border-[#DCE4EE] bg-white text-[13px] font-semibold" data-testid="ag-today">Aujourd&apos;hui</button>
        <div className="flex items-center gap-1 rounded-xl border border-[#DCE4EE] bg-white px-1">
          <button type="button" onClick={() => step(-1)} className="w-8 h-9 flex items-center justify-center" aria-label="Précédent" data-testid="ag-prev"><ChevronLeft className="w-4 h-4" /></button>
          <b className="text-[13px] px-1 whitespace-nowrap" data-testid="ag-period">{label}</b>
          <button type="button" onClick={() => step(1)} className="w-8 h-9 flex items-center justify-center" aria-label="Suivant" data-testid="ag-next"><ChevronRight className="w-4 h-4" /></button></div></div>
        <div className="flex flex-1 flex-wrap items-center gap-2">
        <div className="flex gap-0.5 rounded-xl bg-[#E8EEF9] p-0.5">{[["day", "Jour"], ["week", "Semaine"]].map(([k, l]) => <button key={k} type="button" onClick={() => setView(k)} className={seg(view === k)} data-testid={`ag-view-${k}`}>{l}</button>)}</div>
        <div className="flex gap-0.5 rounded-xl bg-[#E8EEF9] p-0.5">{[["am", "Matin"], ["pm", "Après-midi"]].map(([k, l]) => <button key={k} type="button" onClick={() => setHalf(k)} className={seg(half === k)} data-testid={`ag-half-${k}`}>{l}</button>)}</div>
        {doctors.length > 1 && <select value={doctor?.id} onChange={(e) => setDoctorId(e.target.value)} className="min-h-[38px] rounded-xl border border-[#DCE4EE] bg-white px-3 text-[13px] font-semibold" data-testid="ag-doctor">{doctors.map((d) => <option key={d.id} value={d.id}>{titleName(d.name)}</option>)}</select>}
        <button type="button" onClick={() => onBook(null)} className="ml-auto min-h-[38px] px-4 rounded-xl bg-[#1F5FD1] text-white text-[13px] font-semibold hover:bg-[#1A52B8]" data-testid="ag-new">+ Rendez-vous</button></div>
      </div>
      <div className="flex flex-wrap gap-x-4 gap-y-1.5 text-[12px] text-[#34506B]" data-testid="ag-legend">
        {LEGEND.map(([k, l]) => <span key={k} className="inline-flex items-center gap-1.5"><span className={`w-3 h-3 rounded-[3px] ${CARD[k]}`} />{l}</span>)}
        <span className="inline-flex items-center gap-1.5"><span className="w-4 border-t-2 border-[#E2762B]" />Maintenant</span></div>
      {!data ? <p className="text-sm text-[#5B6E85]">Chargement…</p> : <>
        <div className="hidden md:flex bg-white rounded-2xl border border-[#E3E9F0] overflow-hidden" data-testid="ag-grid">
          <div className="w-[56px] shrink-0 border-r border-[#EEF2F6]"><div className="h-[52px] border-b border-[#EEF2F6]" />
            {times.map((t) => <div key={t} className="text-[11.5px] text-[#5B6E85] text-right pr-2 pt-1 border-b border-[#EEF2F6]" style={{ height: ROW }}>{hFmt(t)}</div>)}</div>
          {shownDays.map((d) => {
            const isToday = d.date === today;
            return (
              <div key={d.date} className={`flex-1 min-w-0 border-r border-[#EEF2F6] last:border-r-0 ${d.closed_reason ? "bg-[#F4F6F9]" : d.date < today ? HATCH : isToday ? "bg-[#F7FAFF]" : ""}`} data-testid={`ag-day-${d.date}`}>
                <div className={`h-[52px] border-b px-1 flex flex-col items-center justify-center text-center ${isToday ? "border-b-2 border-[#1F5FD1] text-[#1F5FD1]" : "border-[#EEF2F6]"} ${d.date < today ? "text-[#8A9AAE]" : ""}`}>
                  <b className="text-[13px] whitespace-nowrap">{cap(fmt(d.date, { weekday: "short", day: "numeric" }))}</b>
                  <span className="text-[11px]">{d.closed_reason ? "Fermé" : isToday ? "Aujourd'hui" : fmt(d.date, { month: "short" })}</span></div>
                <div className="relative">
                  {d.closed_reason ? <div className="flex items-center justify-center text-[13px] font-semibold text-[#8A9AAE]" style={{ height: Math.max(times.length, 1) * ROW }} data-testid={`ag-closed-${d.date}`}>Fermé</div>
                    : times.map((t) => <Cell key={t} d={d} t={t} />)}
                  {isToday && nowTop !== null && <NowLine top={nowTop} />}
                </div>
              </div>);
          })}
          {!times.length && <p className="flex-1 p-6 text-sm text-[#5B6E85]">Aucun créneau sur cette période.</p>}
        </div>
        <div className="md:hidden space-y-3" data-testid="ag-mobile">
          <div className="grid grid-cols-6 gap-1.5">{days.slice(0, 6).map((d) => (
            <button key={d.date} type="button" onClick={() => setSel(d.date)} className={`rounded-xl py-1.5 text-center ${sel === d.date ? "bg-[#0B3A5C] text-white" : d.closed_reason ? "bg-[#F4F6F9] text-[#8A9AAE]" : "bg-white border border-[#E3E9F0]"}`} data-testid={`ag-mday-${d.date}`}>
              <span className="block text-[11px]">{cap(fmt(d.date, { weekday: "short" }))}</span><b className="text-[15px]">{fmt(d.date, { day: "numeric" })}</b></button>))}</div>
          <div className="bg-white rounded-2xl border border-[#E3E9F0] p-2.5 space-y-1.5">
            {!dayItems.length && <p className="p-3 text-sm text-[#5B6E85]">Aucun rendez-vous {half === "am" ? "ce matin" : "cet après-midi"}.</p>}
            {dayItems.map((a, i) => <div key={a.id}>
              {i === nowIdx && <NowInline t={nowMin} />}
              <div className="flex items-stretch gap-2"><span className="w-12 shrink-0 text-[12.5px] font-semibold pt-1.5">{hFmt(a.start_time)}</span><div className="flex-1 min-h-[46px]"><ApptPop a={a} row={toCashRow(a, invs)} cv={a.date === todayIso() ? visitOf(bridge, a) : null} {...popProps} /></div></div></div>)}
            {nowIdx === -1 && dayItems.length > 0 && <NowInline t={nowMin} />}
          </div>
        </div>
      </>}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3" data-testid="ag-totals">
        {[["Facturé", g(billed.reduce((s, a) => s + (a.fee_gnf || 0), 0)), `${billed.length} consultation${billed.length > 1 ? "s" : ""}`, "text-[#0B3A5C]", "ag-billed"],
          ["Encaissé", g(paid.reduce((s, i) => s + i.amount_gnf, 0)), `${paid.length} paiement${paid.length > 1 ? "s" : ""}`, "text-[#1F5FD1]", "ag-cashed"],
          ["À encaisser", g(dueRows.reduce((s, r) => s + r.due, 0)), `${dueRows.length} patient${dueRows.length > 1 ? "s" : ""}`, "text-[#5C4510]", "ag-due"]].map(([l, v, s, c, t]) => (
          <div key={t} className="bg-white rounded-2xl border border-[#E3E9F0] px-4 py-3" data-testid={t}><p className="text-[13px] text-[#5B6E85]">{l}</p><p className={`text-[22px] font-bold ${c}`} data-testid={`${t}-value`}>{v}</p><p className="text-[12.5px] text-[#5B6E85]">{s}</p></div>))}
      </div>
      <p className="text-[12.5px] text-[#5B6E85]">Cliquez sur un créneau libre pour ajouter un rendez-vous.</p>
      <RescheduleDialog appt={moving} staff onClose={() => setMoving(null)} onDone={() => { setMoving(null); onChanged(); load(); }} />
      <AlertDialog open={!!canceling} onOpenChange={(o) => !o && setCanceling(null)}>
        <AlertDialogContent data-testid="ag-cancel-confirm">
          <AlertDialogHeader><AlertDialogTitle>Annuler ce rendez-vous ?</AlertDialogTitle>
            <AlertDialogDescription>{canceling && `${titleName(canceling.patient_name)}, ${fmt(canceling.date, { weekday: "long", day: "numeric", month: "long" })} à ${hFmt(canceling.start_time)}. Le patient est prévenu.`}</AlertDialogDescription></AlertDialogHeader>
          <AlertDialogFooter><AlertDialogCancel data-testid="ag-cancel-no">Garder</AlertDialogCancel>
            <AlertDialogAction className="bg-[#1F5FD1] hover:bg-[#1A52B8]" onClick={cancel} data-testid="ag-cancel-yes">Annuler le rendez-vous</AlertDialogAction></AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
};

const NowInline = ({ t }) => (
  <div className="flex items-center gap-2 py-1" data-testid="ag-now-inline"><span className="text-[11.5px] font-semibold text-[#E2762B] w-12">{Math.floor(t / 60)} h {String(t % 60).padStart(2, "0")}</span><span className="flex-1 border-t-2 border-[#E2762B]" /></div>
);
