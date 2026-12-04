import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import api, { formatApiErrorDetail, isNetworkError } from "@/lib/api";
import { enqueue, putSecure, getSecure } from "@/lib/offlineQueue";
import { subscribe } from "@/lib/syncManager";
import { useAuth } from "@/context/AuthContext";
import { formatGNF, formatDateFr, STATUS_LABELS, isUpcomingAppt, statusBadgeClass, titleName, statusText, hFmt } from "@/lib/format";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle } from "@/components/ui/alert-dialog";
import { Video, MapPin, Phone, Building2, XCircle, Loader2, CalendarClock, Info, ChevronDown, ClipboardList, Stethoscope } from "lucide-react";
import { EmptyState } from "@/components/EmptyState";
import { toast } from "sonner";
import { RescheduleDialog } from "@/components/RescheduleDialog";
import { OnlinePayPanel } from "@/components/OnlinePayPanel";
import { ReviewForm } from "@/components/Reviews";
import { downloadIcs } from "@/components/NextAppointment";
import { ApptTabs } from "@/components/PatientFile";

const PAGE = 5;

const Blocked = ({ a, reason, testId }) => (
  <p className="text-xs text-[#9A6D00] flex items-center gap-1 w-full" data-testid={testId}>
    <Info className="w-3 h-3 shrink-0" />{reason}{reason.startsWith("Moins") && a.clinic_phone && <> · <Phone className="w-3 h-3" /><a href={`tel:${a.clinic_phone}`} className="underline">{a.clinic_phone}</a></>}
  </p>
);

const StatusBadge = ({ a }) => (
  <Badge className={statusBadgeClass(a.status)} data-testid={`appt-status-${a.id}`}>{statusText(a)}</Badge>
);


const Guidelines = ({ a }) => (
  <div className="rounded-xl bg-[#F7FAF8] border border-[#E2E8F0] p-4" data-testid="appt-guidelines">
    <div className="flex items-center gap-2 font-semibold text-sm text-[#1A2E26] mb-2"><ClipboardList className="w-4 h-4 text-[#0A6E4F]" />Consignes</div>
    <ul className="text-sm text-[#5A6E65] space-y-1 list-disc pl-5">
      {a.mode === "VIDEO"
        ? <><li>Connectez-vous 5 minutes avant, dans un endroit calme et bien éclairé.</li><li>Vérifiez votre connexion internet et la batterie de votre téléphone.</li></>
        : <><li>Présentez-vous 10 minutes avant l'heure du rendez-vous.</li><li>Munissez-vous d'une pièce d'identité.</li></>}
      <li>Apportez vos ordonnances et résultats d'examens récents.</li>
    </ul>
  </div>
);

const btnO = "min-h-[44px] px-3 rounded-xl border border-[#E2E8F0] bg-white text-sm font-semibold whitespace-nowrap disabled:opacity-50";
const initials = (n) => titleName(n).replace(/^Dr\s+/, "").split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join("");
const Avatar = ({ n }) => <span className="w-11 h-11 rounded-full bg-[#E8EEF9] text-[#1F5FD1] font-bold text-sm flex items-center justify-center shrink-0">{initials(n)}</span>;

// Rendez-vous à venir : médecin, cabinet, date, tarif et actions directes.
const UpcomingRow = ({ a, open, onOpen, onMove, onCancel, busy, children }) => (
  <div className="bg-white rounded-2xl border border-[#E2E8F0] p-4" data-testid={`appt-card-${a.id}`}>
    <div className="flex flex-col lg:flex-row lg:items-center gap-3">
      <button type="button" onClick={() => onOpen(a)} aria-expanded={open} className="flex items-start gap-3 text-left flex-1 min-w-0" data-testid={`appt-open-${a.id}`}>
        <Avatar n={a.doctor_name} />
        <div className="min-w-0"><p className="font-heading font-bold text-[#0B3A5C]">{titleName(a.doctor_name)}</p>
          <p className="text-sm text-[#5F7085] break-words">{[a.specialty, a.clinic_name, a.mode === "VIDEO" ? "Téléconsultation" : a.clinic_address].filter(Boolean).join(" · ")}</p></div>
      </button>
      <div className="lg:w-56 shrink-0"><p className="font-heading font-bold text-[#0B3A5C]" data-testid={`appt-when-${a.id}`}>{formatDateFr(a.date)} · {hFmt(a.start_time)}</p>
        <p className="text-sm text-[#5F7085]">{a.fee_gnf ? `${formatGNF(a.fee_gnf)} à régler au cabinet` : "Tarif au cabinet"} <StatusBadge a={a} /></p></div>
      <div className="grid grid-cols-3 lg:flex gap-2 shrink-0">
        <button type="button" onClick={() => downloadIcs(a)} className={`${btnO} text-[#0B3A5C]`} data-testid={`appt-ics-${a.id}`}><span className="sm:hidden">Agenda</span><span className="hidden sm:inline">Ajouter à mon agenda</span></button>
        <button type="button" disabled={!a.can_move || busy} onClick={() => onMove(a)} className={`${btnO} text-[#0B3A5C]`} data-testid={`appt-move-${a.id}`}>Déplacer</button>
        {a.payment_status !== "PAID" && <button type="button" disabled={!a.can_cancel || busy} onClick={() => onCancel(a)} className={`${btnO} text-[#B42318]`} data-testid={`appt-cancel-${a.id}`}>{busy ? <Loader2 className="w-4 h-4 animate-spin mx-auto" /> : "Annuler"}</button>}
      </div>
    </div>
    {children && <div className="mt-4">{children}</div>}
  </div>
);

// Rendez-vous passé : documents d'une consultation terminée, badge « Annulé », ou reprendre rendez-vous.
const PastRow = ({ a, open, onOpen, children }) => (
  <div className="bg-white rounded-2xl border border-[#E2E8F0] p-4" data-testid={`appt-card-${a.id}`}>
    <div className="flex flex-wrap items-center gap-3">
      <button type="button" onClick={() => onOpen(a)} aria-expanded={open} className="flex items-center gap-3 text-left flex-1 min-w-[180px]" data-testid={`appt-open-${a.id}`}>
        <Avatar n={a.doctor_name} />
        <div className="min-w-0"><p className="font-heading font-bold text-[#0B3A5C]">{titleName(a.doctor_name)}</p><p className="text-sm text-[#5F7085]">{formatDateFr(a.date)} · {hFmt(a.start_time)}</p></div>
      </button>
      {a.status === "NO_SHOW" && <Badge className="bg-[#FDECEA] text-[#B42318] hover:bg-[#FDECEA]" data-testid={`appt-noshow-${a.id}`}>Absent</Badge>}
      {a.status === "CANCELLED" && <Badge className="bg-[#FDECEA] text-[#B42318] hover:bg-[#FDECEA]" data-testid={`appt-cancelled-${a.id}`}>Annulé</Badge>}
      {a.status === "COMPLETED" ? <Link to="/patient?tab=documents" className="min-h-[44px] px-3 inline-flex items-center text-sm font-semibold text-[#1F5FD1]" data-testid={`appt-docs-${a.id}`}>Documents</Link>
        : <Link to={`/medecin/${a.doctor_id}`} className="min-h-[44px] px-3 inline-flex items-center text-sm font-semibold text-[#1F5FD1]" data-testid={`appt-rebook-${a.id}`}>Reprendre rendez-vous</Link>}
    </div>
    {children && <div className="mt-4">{children}</div>}
  </div>
);

// Panneau de droite « Informations du rendez-vous ».
const ApptDetails = ({ a, onCancel, onMove, busy, onPaid, onReviewed }) => {
  if (!a) {
    return null;
  }
  return (
    <div className="bg-white rounded-2xl border-2 border-[#0A6E4F] p-5 sm:p-6 space-y-5" data-testid="appt-details">
      <div className="flex items-start justify-between gap-3 flex-wrap">
        <div>
          <p className="text-xs uppercase tracking-wider text-[#5A6E65]">Informations du rendez-vous</p>
          <h3 className="font-heading text-xl font-bold text-[#1A2E26] mt-1" data-testid="appt-details-datetime">{formatDateFr(a.date)} · <span className="font-mono-num">{hFmt(a.start_time)}</span></h3>
        </div>
        <div className="flex flex-col items-end gap-1.5">
          <StatusBadge a={a} />
          <Badge variant="outline" className={a.payment_status === "PAID" ? "border-[#0A6E4F] text-[#0A6E4F]" : "border-[#E09F00] text-[#9A6D00]"}>{a.payment_status === "PAID" ? "Payé" : a.online_payment_required ? "À payer en ligne" : "À payer au cabinet"}</Badge>
        </div>
      </div>
      <div className="flex items-start gap-3">
        <span className="w-11 h-11 rounded-xl bg-[#E6F4EE] flex items-center justify-center shrink-0"><Stethoscope className="w-5 h-5 text-[#0A6E4F]" /></span>
        <div className="min-w-0">
          <div className="font-semibold text-[#1A2E26]" data-testid="appt-details-doctor">{titleName(a.doctor_name)}</div>
          <div className="text-sm text-[#5A6E65]" data-testid="appt-details-specialty">{a.specialty}</div>
          {a.clinic_name && <div className="text-xs text-[#5A6E65] mt-1 flex items-center gap-1"><Building2 className="w-3 h-3" />{a.clinic_name}</div>}
          <div className="text-xs text-[#5A6E65] flex items-center gap-1">
            {a.mode === "VIDEO" ? <><Video className="w-3 h-3" />Téléconsultation vidéo</> : <><MapPin className="w-3 h-3" />{a.clinic_address || "Au cabinet"}</>}
          </div>
        </div>
        <span className="ml-auto font-mono-num font-bold text-[#0A6E4F]">{formatGNF(a.fee_gnf)}</span>
      </div>
      {a.is_upcoming && <Guidelines a={a} />}
      {a.status === "COMPLETED" && !a.reviewed && <ReviewForm appt={a} onDone={() => onReviewed(a.id)} />}
      {a.reviewed && <p className="text-sm text-[#0A6E4F]" data-testid="appt-reviewed">Merci, votre avis a été publié.</p>}
      {a.is_upcoming && a.online_payment_required && a.payment_status !== "PAID" && (
        <div data-testid={`appt-online-pay-${a.id}`}><OnlinePayPanel appt={a} onPaid={onPaid} /></div>
      )}
      {a.is_upcoming && (
        <div className="space-y-2">
          <div className="grid sm:grid-cols-2 gap-2">
            <Button className="h-12 sm:h-12 bg-[#0A6E4F] hover:bg-[#00432A] text-white" disabled={!a.can_move || busy} onClick={() => onMove(a)} data-testid={`move-appt-${a.id}`}>
              <CalendarClock className="w-4 h-4 mr-1.5" />Déplacer le RDV
            </Button>
            {a.payment_status !== "PAID" && (
              <Button variant="outline" className="h-12 sm:h-12 border-[#C92A2A] text-[#C92A2A] hover:bg-[#FDECEC]" disabled={!a.can_cancel || busy} onClick={() => onCancel(a)} data-testid={`cancel-appt-${a.id}`}>
                {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <><XCircle className="w-4 h-4 mr-1.5" />Annuler le RDV</>}
              </Button>
            )}
          </div>
          {a.move_block_reason ? <Blocked a={a} reason={a.move_block_reason} testId={`cancel-blocked-${a.id}`} />
            : a.cancel_block_reason && <Blocked a={a} reason={a.cancel_block_reason} testId={`paid-no-refund-${a.id}`} />}
        </div>
      )}
    </div>
  );
};

export const MyAppointments = () => {
  const { user } = useAuth();
  const [upcoming, setUpcoming] = useState([]);
  const [past, setPast] = useState([]);
  const [pastMeta, setPastMeta] = useState({ total: 0, has_more: false });
  const [loadingMore, setLoadingMore] = useState(false);
  const [selectedId, setSelectedId] = useState(null);
  const [confirm, setConfirm] = useState(null);
  const [cancelReason, setCancelReason] = useState("");
  const [busy, setBusy] = useState(null);
  const [moving, setMoving] = useState(null);
  const detailsRef = useRef(null);
  const [loaded, setLoaded] = useState(false);

  const load = useCallback(async () => {
    let up, ps;
    try {
      [up, ps] = await Promise.all([
        api.get("/appointments/mine", { params: { scope: "upcoming" } }),
        api.get("/appointments/mine", { params: { scope: "past", skip: 0, limit: PAGE } }),
      ]);
      putSecure("appts:mine", { up: up.data, ps: ps.data });
    } catch (e) {
      const c = await getSecure("appts:mine");
      if (!c) throw e;
      up = { data: c.up }; ps = { data: c.ps };
    }
    setUpcoming(up.data.items);
    setPast(ps.data.items);
    setPastMeta({ total: ps.data.total, has_more: ps.data.has_more });
    setLoaded(true);
  }, []);
  useEffect(() => { load().catch(() => {}); }, [load]);
  useEffect(() => subscribe((_, ev) => { if (ev?.type === "synced" && ev.items.some((i) => ["book", "cancel"].includes(i.kind))) load().catch(() => {}); }), [load]);
  const [, setTick] = useState(0);
  useEffect(() => { const t = setInterval(() => setTick((n) => n + 1), 60000); return () => clearInterval(t); }, []);

  const loadMore = async () => {
    setLoadingMore(true);
    try {
      const { data } = await api.get("/appointments/mine", { params: { scope: "past", skip: past.length, limit: PAGE } });
      setPast((p) => [...p, ...data.items]);
      setPastMeta({ total: data.total, has_more: data.has_more });
    } catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
    finally { setLoadingMore(false); }
  };


  const doCancel = async () => {
    const a = confirm; setConfirm(null); setBusy(a.id);
    const queueIt = async () => {
      await enqueue("cancel", user.id, { client_ref: `cancel-${a.id}`, appointment_id: a.id });
      setUpcoming((list) => {
        const next = list.map((x) => (x.id === a.id ? { ...x, status: "CANCELLED" } : x));
        getSecure("appts:mine").then((c) => c && putSecure("appts:mine", { ...c, up: { ...c.up, items: next } }));
        return next;
      });
      toast.success("Hors ligne : annulation en attente d'envoi");
    };
    try {
      if (!navigator.onLine) { await queueIt(); return; }
      await api.post(`/appointments/${a.id}/cancel`, { reason: cancelReason }); setCancelReason(""); toast.success("Rendez-vous annulé, le créneau a été libéré"); await load();
    }
    catch (e) { if (isNetworkError(e)) await queueIt(); else toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
    finally { setBusy(null); }
  };

  const liveUpcoming = upcoming.filter(isUpcomingAppt);
  const pastAll = [...upcoming.filter((a) => !isUpcomingAppt(a)), ...past];
  const selected = [...upcoming, ...past].find((a) => a.id === selectedId) || null;
  const [tab, setTab] = useState("up");
  const open = (a) => setSelectedId((id) => (id === a.id ? null : a.id));

  return (
    <div className="space-y-3 max-w-5xl" data-testid="my-appointments-list">
      <div><ApptTabs tab={tab} setTab={setTab} counts={{ up: liveUpcoming.length, past: pastMeta.total + pastAll.length - past.length }} testId="patient-appt-tabs" /></div>
      {tab === "up" ? (
        <section className="space-y-3" data-testid="upcoming-appointments">
          {liveUpcoming.length === 0 ? <div className="bg-white rounded-2xl border border-[#E2E8F0] p-6 text-center space-y-3" data-testid="upcoming-empty"><p className="font-heading font-semibold text-[#0B3A5C]">Aucun rendez-vous à venir</p><Link to="/annuaire" className="inline-flex items-center min-h-[44px] px-5 rounded-xl bg-[#1F5FD1] text-white text-sm font-semibold" data-testid="patient-book-appt-btn">Prendre rendez-vous</Link></div>
            : liveUpcoming.map((a) => <UpcomingRow key={a.id} a={a} open={a.id === selectedId} onOpen={open} onMove={setMoving} onCancel={setConfirm} busy={busy === a.id}>
              {a.id === selectedId && <ApptDetails a={a} onCancel={setConfirm} onMove={setMoving} busy={busy === a.id} onPaid={load} onReviewed={() => {}} />}</UpcomingRow>)}
          <p className="text-xs text-[#5A6E65]" data-testid="appt-policy">Annulation gratuite à tout moment avant l'heure du rendez-vous. Déplacement jusqu'à 48 h avant. Le paiement se fait directement auprès du médecin, en espèces au cabinet.</p>
        </section>
      ) : (
        <section className="space-y-3" data-testid="past-appointments">
          {pastAll.length === 0 ? <div className="bg-white rounded-2xl border border-[#E2E8F0] p-6 text-center" data-testid="past-empty"><p className="font-heading font-semibold text-[#0B3A5C]">Aucun rendez-vous passé</p></div>
            : pastAll.map((a) => <PastRow key={a.id} a={a} open={a.id === selectedId} onOpen={open}>
              {a.id === selectedId && <ApptDetails a={a} onCancel={setConfirm} onMove={setMoving} busy={false} onPaid={load} onReviewed={(id) => setPast((p) => p.map((x) => (x.id === id ? { ...x, reviewed: true } : x)))} />}</PastRow>)}
          {pastMeta.has_more && (
            <Button variant="ghost" onClick={loadMore} disabled={loadingMore} className="w-full h-12 sm:h-12 mt-3 text-[#0A6E4F] hover:bg-[#E6F4EE]" data-testid="past-load-more-btn">
              {loadingMore ? <Loader2 className="w-4 h-4 animate-spin" /> : <><ChevronDown className="w-4 h-4 mr-1" />Voir plus</>}
            </Button>
          )}
        </section>
      )}
      <span ref={detailsRef} hidden>{selected?.id}</span>
      <RescheduleDialog appt={moving} onClose={() => setMoving(null)} onDone={() => { setMoving(null); load(); }} />
      <AlertDialog open={!!confirm} onOpenChange={(o) => !o && setConfirm(null)}>
        <AlertDialogContent data-testid="cancel-confirm-dialog">
          <AlertDialogHeader>
            <AlertDialogTitle>Annuler ce rendez-vous ?</AlertDialogTitle>
            <AlertDialogDescription>{confirm && `${titleName(confirm.doctor_name)}, le ${formatDateFr(confirm.date)} à ${hFmt(confirm.start_time)}. Le créneau sera libéré pour un autre patient.`}</AlertDialogDescription>
          </AlertDialogHeader>
          <textarea value={cancelReason} onChange={(e) => setCancelReason(e.target.value)} maxLength={200} rows={2} placeholder="Motif (facultatif)"
            className="w-full rounded-xl border border-[#E2E8F0] p-3 text-sm" data-testid="cancel-reason-input" />
          <AlertDialogFooter>
            <AlertDialogCancel data-testid="cancel-confirm-no">Garder le RDV</AlertDialogCancel>
            <AlertDialogAction onClick={doCancel} className="bg-[#C92A2A] hover:bg-[#A61E1E]" data-testid="cancel-confirm-yes">Oui, annuler</AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
};
