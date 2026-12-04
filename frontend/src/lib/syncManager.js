import api, { formatApiErrorDetail } from "@/lib/api";
import { pendingFor, decryptRecord, removePending, markFailed, retryPending } from "@/lib/offlineQueue";

// Envoie automatiquement les actions faites hors ligne dès le retour du réseau (identifiant unique = pas de doublon).
const listeners = new Set();
let state = { pending: 0, failed: 0, syncing: false, lastSynced: null, items: [], sent: [] };
let ownerId = null;
let running = false;

const emit = (patch, event) => {
  state = { ...state, ...patch };
  listeners.forEach((fn) => fn(state, event));
};

// Coupure réseau, serveur indisponible ou session à rafraîchir : on garde l'action et on réessaie automatiquement.
const isRetryable = (e) => !e.response || [401, 408, 429].includes(e.response.status) || e.response.status >= 500;
// Refus qui peut disparaître seul (compte réactivé, n° d'Ordre ajouté, accès accordé) : nouvel essai à chaque ouverture.
const RESOLVABLE = [403, 409];

const SEND = {
  rx: (p) => api.post("/v1/prescriptions", p),
  note: (p) => api.post("/records/note", p),
  record: ({ client_ref, ...p }) => api.put("/records", p),
  consult: (p) => api.post("/consultations/finish", p),
  book: ({ slot_id, mode, reason, client_ref }) => api.post("/appointments/book", { slot_id, mode, reason, client_ref }),
  cancel: ({ appointment_id }) => api.post(`/appointments/${appointment_id}/cancel`),
  cash: ({ label, ...p }) => api.post("/billing/cash", p),
};

export const KIND_LABELS = { rx: "Ordonnance", note: "Note de consultation", record: "Dossier médical", consult: "Fin de consultation",
  book: "Réservation", cancel: "Annulation", cash: "Encaissement" };

// Créneau pris entre-temps : les 3 créneaux libres les plus proches de celui demandé.
async function nearestSlots(p) {
  try {
    const { data } = await api.get("/slots", { params: { doctor_id: p.doctor_id } });
    const want = new Date(`${p.date}T${p.start_time}`).getTime();
    return data.items.filter((s) => !s.is_booked && s.id !== p.slot_id)
      .sort((a, b) => Math.abs(new Date(`${a.date}T${a.start_time}`) - want) - Math.abs(new Date(`${b.date}T${b.start_time}`) - want))
      .slice(0, 3).map((s) => ({ id: s.id, date: s.date, start_time: s.start_time, doctor_id: p.doctor_id }));
  } catch { return []; }
}

async function refreshCounts() {
  if (!ownerId) return;
  const all = await pendingFor(ownerId);
  const names = await Promise.all(all.map((r) => ((r.kind || "rx") === "rx" ? decryptRecord(r).then((p) => p.patient_name).catch(() => null) : null)));
  emit({ pending: all.filter((r) => !r.failed).length, failed: all.filter((r) => r.failed).length,
    items: all.map(({ ref, kind, createdAt, failed, error, suggestions, status, patientId }, i) => ({ ref, kind: kind || "rx", createdAt, failed, error, suggestions, status, patientId, patientName: names[i] })) });
}

export async function flush() {
  if (!ownerId || running || !navigator.onLine) return refreshCounts();
  running = true;
  const synced = [];
  try {
    const queue = (await pendingFor(ownerId)).filter((r) => !r.failed);
    if (queue.length) emit({ syncing: true });
    emit({ network: false });
    for (const rec of queue) {
      const kind = rec.kind || "rx";
      let payload;
      try {
        payload = await decryptRecord(rec);
        const { data } = await SEND[kind](payload);
        await removePending(rec.ref);
        synced.push({ ref: rec.ref, kind, patientId: payload.patient_id, data, prescription: data, at: Date.now() });
      } catch (e) {
        if (isRetryable(e)) { emit({ network: true }); break; }
        const status = e.response?.status;
        const conflict = kind === "book" && status === 400 && payload && /plus disponible/i.test(String(e.response?.data?.detail || ""));
        const detail = e.response?.data?.detail;
        const msg = conflict ? "Ce créneau n'est plus libre." : (typeof detail === "string" || Array.isArray(detail)) ? formatApiErrorDetail(detail)
          : detail?.message || `Refusé par le serveur (code ${status}).`;
        await markFailed(rec, msg, { status, patientId: payload?.patient_id, ...(conflict ? { suggestions: await nearestSlots(payload) } : {}) });
      }
    }
  } finally {
    running = false;
    emit({ syncing: false, sent: [...synced, ...state.sent].slice(0, 10),
      ...(synced.length ? { lastSynced: { count: synced.length, at: Date.now() } } : {}) },
    synced.length ? { type: "synced", items: synced } : null);
    await refreshCounts();
  }
}

export async function retry(ref) {
  const rec = (await pendingFor(ownerId)).find((r) => r.ref === ref);
  if (rec) await retryPending(rec);
  return flush();
}

export async function retryAll(onlyResolvable = false) {
  for (const rec of (await pendingFor(ownerId)).filter((r) => r.failed && (!onlyResolvable || !r.status || RESOLVABLE.includes(r.status)))) {
    await retryPending(rec);
  }
  return flush();
}

// Ordonnance en attente rechargée dans le formulaire (même identifiant : pas de doublon à la signature).
export async function loadPending(ref) {
  const rec = (await pendingFor(ownerId)).find((r) => r.ref === ref);
  return rec ? decryptRecord(rec) : null;
}

export async function discard(ref) {
  await removePending(ref);
  return refreshCounts();
}

export function startSync(userId) {
  ownerId = userId;
  const queued = () => refreshCounts();
  const online = () => setTimeout(flush, 2500);
  window.addEventListener("online", online);
  window.addEventListener("docsoins:queued", queued);
  const timer = setInterval(flush, 30000);
  retryAll(true);
  return () => { window.removeEventListener("online", online); window.removeEventListener("docsoins:queued", queued); clearInterval(timer); ownerId = null; };
}

export function subscribe(fn) {
  listeners.add(fn);
  fn(state, null);
  return () => listeners.delete(fn);
}
