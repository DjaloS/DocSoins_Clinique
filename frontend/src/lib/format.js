// « Dr. AMINATA DIALLO » → « Dr Aminata Diallo » ; « sd DI » → « Sd Di ».
// Durée lisible : « 12 min », « 9 h 04 » (jamais « 544 min »).
export const fmtDur = (m) => (m === null || m === undefined ? "" : m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, "0")}`);
// Date relative courte : « Aujourd'hui · 9 h 24 », « Hier · 21 h 32 », « 29 nov. · 8 h 05 ».
export const relWhen = (iso) => {
  if (!iso) return "";
  const d = new Date(iso), day = (x) => x.toLocaleDateString("en-CA", { timeZone: "Africa/Conakry" });
  const t = d.toLocaleTimeString("fr-FR", { hour: "numeric", minute: "2-digit", timeZone: "Africa/Conakry" }).replace(":", " h ");
  const y = new Date(Date.now() - 864e5);
  const lab = day(d) === day(new Date()) ? "Aujourd'hui" : day(d) === day(y) ? "Hier" : d.toLocaleDateString("fr-FR", { day: "numeric", month: "short", timeZone: "Africa/Conakry" });
  return `${lab} · ${t}`;
};

export const titleName = (n) => (n || "").trim().replace(/^dr\.?\s+/i, "Dr ").split(/\s+/)
  .map((w) => (w === "Dr" ? w : w.toLowerCase().replace(/(^|[-'’])(\p{L})/gu, (_m, s, c) => s + c.toUpperCase()))).join(" ");
// ISO → JJ/MM/AAAA
export const dateDMY = (iso) => (iso ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}` : "");

// « 09:00 » → « 9 h 00 »
export const hFmt = (t) => (t ? `${Number(t.slice(0, 2))} h ${t.slice(3, 5)}` : "");
// « mercredi 3 décembre 2026 à 9 h 30 »
export const longDateTime = (date, time) => {
  if (!date) return "";
  const d = new Date(`${date}T12:00:00`).toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
  return time ? `${d} à ${hFmt(time)}` : d;
};

// « +224620000003 » → « +224 620 00 00 03 »
export const formatPhone = (p) => {
  const d = (p || "").replace(/\D/g, "");
  if (d.startsWith("224") && d.length === 12) return `+224 ${d.slice(3, 6)} ${d.slice(6, 8)} ${d.slice(8, 10)} ${d.slice(10)}`;
  return p || "";
};

export function formatGNF(amount) {
  if (amount == null || isNaN(amount)) return "0 GNF";
  return new Intl.NumberFormat("fr-FR").format(Math.round(amount)).replace(/\u202f/g, "\u00a0") + "\u00a0GNF";
}

export function formatDateFr(iso) {
  if (!iso) return "";
  try {
    const d = new Date(iso.length === 10 ? iso + "T00:00:00" : iso);
    return d.toLocaleDateString("fr-FR", { day: "2-digit", month: "2-digit", year: "numeric" });
  } catch {
    return iso;
  }
}

export const ROLE_LABELS = {
  patient: "Espace Patient",
  doctor: "Espace Médecin",
  secretary: "Secrétariat & Caisse",
  admin: "Administration",
};

// Badges d'état : bleu nuit sur bleu très clair (confirmé/terminé/payé), jaune (en attente), rouge discret (annulé/échec).
export const statusBadgeClass = (status) => {
  if (["CANCELLED", "FAILED", "NO_SHOW"].includes(status)) return "bg-[#FDECEA] text-[#B42318] hover:bg-[#FDECEA]";
  if (["PENDING", "PENDING_PAYMENT"].includes(status)) return "bg-[#F2A516] text-[#0B3A5C] hover:bg-[#F2A516]";
  return "bg-[#E8EEF9] text-[#0B3A5C] hover:bg-[#E8EEF9]";
};


export const STATUS_LABELS = {
  PENDING: "En attente",
  CONFIRMED: "Confirmé",
  ARRIVED: "Arrivé",
  COMPLETED: "Terminé",
  CANCELLED: "Annulé",
  NO_SHOW: "Absent",
  PAST: "Passé",
  RESCHEDULED: "Déplacé",
  SUCCESSFUL: "Réussi",
  FAILED: "Échoué",
  PAID: "Payé",
};

export const METHOD_LABELS = {
  CASH: "Espèces",
  ORANGE_MONEY: "Orange Money",
  MTN_MOMO: "MTN MoMo",
  CARD: "Carte / PayCard",
};

// Conakry = UTC+0 : un créneau est passé dès que son heure de début est atteinte.
export const statusText = (a) => (a?.status === "COMPLETED" && a.completed_at ? `✓ Terminé à ${hFmt(new Date(a.completed_at).toTimeString())}`
  : a?.status === "CANCELLED" && a.cancel_reason ? `Annulé : ${a.cancel_reason}` : STATUS_LABELS[a?.status] || a?.status);
const CH_FR = { portal: "dans l'espace patient", email: "par e-mail", whatsapp: "par WhatsApp", sms: "par SMS" };
const ST_FR = { sent: "envoyé", delivered: "délivré", failed: "échec", skipped: "non envoyé" };
export const deliveryText = (d) => { if (!d?.at) return ""; const t = new Date(d.at); return `Envoyé ${CH_FR[d.channel] || ""} le ${String(t.getDate()).padStart(2, "0")}/${String(t.getMonth() + 1).padStart(2, "0")} à ${t.toTimeString().slice(0, 5)} · ${ST_FR[d.status] || d.status}`; };
export const isPastSlot = (s) => new Date(`${s.date}T${s.start_time}:00Z`).getTime() <= Date.now();
export const INACTIVE_STATUS = ["CANCELLED", "RESCHEDULED", "NO_SHOW", "COMPLETED", "PAST"];
export const isUpcomingAppt = (a) => !INACTIVE_STATUS.includes(a.status) && !isPastSlot(a);
// Durée de l'essai gratuit (réglage admin, en jours) : « 2 mois (60 jours) ».
export const trialText = (days = 60) => (days % 30 === 0 ? `${days / 30} mois (${days} jours)` : `${days} jours`);
export const withTrial = (s, days) => (typeof s === "string" ? s.replace(/\{essai\}/g, trialText(days || 60)) : s);

