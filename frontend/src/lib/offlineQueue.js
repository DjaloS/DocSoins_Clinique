import Dexie from "dexie";
import api from "@/lib/api";

const LS_FALLBACK = "guidoc_offline_rx";
const OLD_DB = "nymba_offline";
const dexie = new Dexie("guidoc_offline");
dexie.version(1).stores({ pending: "ref, ownerId, createdAt" });
dexie.version(2).stores({ pending: "ref, ownerId, createdAt, kind", drafts: "key, ownerId" });
dexie.version(3).stores({ pending: "ref, ownerId, createdAt, kind", drafts: "key, ownerId", keys: "id", cache: "key" });

let memKey = null;
let useLocal = false;
// Reprise des ordonnances hors-ligne enregistrées sous l'ancien nom de base (rien n'est perdu).
async function migrateOld() {
  if (!(await Dexie.exists(OLD_DB))) return;
  const old = new Dexie(OLD_DB);
  old.version(2).stores({ pending: "ref, ownerId, createdAt, kind", drafts: "key, ownerId" });
  await old.open();
  await dexie.table("pending").bulkPut(await old.table("pending").toArray());
  await dexie.table("drafts").bulkPut(await old.table("drafts").toArray());
  old.close();
  await Dexie.delete(OLD_DB);
}
const ready = dexie.open().then(() => migrateOld().catch(() => {})).catch(() => { useLocal = true; });

// Stockage : IndexedDB (Dexie) avec repli localStorage si indisponible.
const lsAll = () => { try { return JSON.parse(localStorage.getItem(LS_FALLBACK) || "[]"); } catch { return []; } };
const store = {
  put: async (rec) => { await ready; if (!useLocal) return dexie.pending.put(rec); localStorage.setItem(LS_FALLBACK, JSON.stringify([...lsAll().filter((r) => r.ref !== rec.ref), rec])); },
  list: async (ownerId) => { await ready; return useLocal ? lsAll().filter((r) => r.ownerId === ownerId) : dexie.pending.where("ownerId").equals(ownerId).sortBy("createdAt"); },
  remove: async (ref) => { await ready; if (!useLocal) return dexie.pending.delete(ref); localStorage.setItem(LS_FALLBACK, JSON.stringify(lsAll().filter((r) => r.ref !== ref))); },
};

const b64 = (buf) => btoa(String.fromCharCode(...new Uint8Array(buf)));
const unb64 = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));

// Clé AES-GCM non exportable, conservée dans IndexedDB pour rouvrir l'app hors ligne ; supprimée à la déconnexion.
async function cryptoKey() {
  if (memKey) return memKey;
  await ready;
  if (!useLocal) {
    const rec = await dexie.keys.get("k");
    if (rec?.key) return (memKey = rec.key);
  }
  const { data } = await api.get("/v1/prescriptions/offline-key");
  memKey = await crypto.subtle.importKey("raw", unb64(data.key), "AES-GCM", false, ["encrypt", "decrypt"]);
  if (!useLocal) await dexie.keys.put({ id: "k", key: memKey });
  return memKey;
}

export const primeOfflineKey = () => cryptoKey().catch(() => null);
export const clearOfflineKey = () => { memKey = null; };

async function seal(payload) {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const ct = await crypto.subtle.encrypt({ name: "AES-GCM", iv }, await cryptoKey(), new TextEncoder().encode(JSON.stringify(payload)));
  return { iv: b64(iv), data: b64(ct) };
}

// kind : "rx" | "note" | "record" | "consult" | "book" | "cancel" | "cash"
export async function enqueue(kind, ownerId, payload) {
  await store.put({ ref: payload.client_ref, kind, ownerId, createdAt: Date.now(), ...(await seal(payload)) });
  window.dispatchEvent(new Event("docsoins:queued"));
}

export const enqueuePrescription = (ownerId, payload) => enqueue("rx", ownerId, payload);

// Brouillons DMP chiffrés (sauvegarde automatique pendant la saisie).
export async function saveDraft(ownerId, patientId, draft) {
  await ready;
  const key = `${ownerId}:${patientId}`;
  if (useLocal) return;
  if (!draft) return dexie.drafts.delete(key);
  await dexie.drafts.put({ key, ownerId, updatedAt: Date.now(), ...(await seal(draft)) });
}

export async function loadDraft(ownerId, patientId) {
  await ready;
  if (useLocal) return null;
  const rec = await dexie.drafts.get(`${ownerId}:${patientId}`);
  return rec ? decryptRecord(rec) : null;
}

export const clearDraft = async (ownerId, patientId) => { await ready; if (!useLocal) await dexie.drafts.delete(`${ownerId}:${patientId}`); };

export async function decryptRecord(rec) {
  const pt = await crypto.subtle.decrypt({ name: "AES-GCM", iv: unb64(rec.iv) }, await cryptoKey(), unb64(rec.data));
  return JSON.parse(new TextDecoder().decode(pt));
}

// Cache chiffré des données personnelles consultées (rendez-vous, ordonnances, agenda) pour l'ouverture hors ligne.
export async function putSecure(key, data) {
  await ready;
  if (useLocal) return;
  try { await dexie.cache.put({ key, t: Date.now(), ...(await seal(data)) }); } catch { /* clé indisponible */ }
}

export async function getSecure(key) {
  await ready;
  if (useLocal) return null;
  const rec = await dexie.cache.get(key);
  try { return rec ? await decryptRecord(rec) : null; } catch { return null; }
}

export async function countPendingAll() {
  await ready;
  return useLocal ? lsAll().length : dexie.pending.count();
}

// Déconnexion : effacement de toutes les données gardées sur l'appareil.
export async function clearLocalData() {
  memKey = null;
  await ready;
  if (!useLocal) await Promise.all(["pending", "drafts", "keys", "cache"].map((t) => dexie.table(t).clear()));
  localStorage.removeItem(LS_FALLBACK);
  Object.keys(localStorage).filter((k) => k.startsWith("guidoc_cache:")).forEach((k) => localStorage.removeItem(k));
  Object.keys(sessionStorage).filter((k) => k.startsWith("docsoins_form:")).forEach((k) => sessionStorage.removeItem(k));
}

export const pendingFor = (ownerId) => store.list(ownerId);
export const removePending = (ref) => store.remove(ref);
export const markFailed = (rec, error, extra = {}) => store.put({ ...rec, failed: true, error, ...extra });
export const retryPending = (rec) => store.put({ ...rec, failed: false, error: null, suggestions: null, status: null });
