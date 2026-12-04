import axios from "axios";
import { toast } from "sonner";
import { isActive, refreshSession, waitForLogin } from "@/lib/session";
import { titleName } from "@/lib/format";

// Clinique : noms écrits « Prénom Nom » partout, à un seul endroit.
const NAME_KEYS = new Set(["patient_name", "user_name", "doctor_name", "author_name", "by_name", "prescriber_name"]);
const fixNames = (x) => {
  if (Array.isArray(x)) { x.forEach(fixNames); return x; }
  if (x && typeof x === "object") Object.keys(x).forEach((k) => { if (NAME_KEYS.has(k) && typeof x[k] === "string") x[k] = titleName(x[k]); else fixNames(x[k]); });
  return x;
};

const NO_SESSION = ["/auth/login", "/auth/refresh", "/auth/me", "/auth/phone/login", "/auth/mfa", "/auth/logout", "/v1/auth/google"];

export const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const api = axios.create({
  baseURL: API,
  withCredentials: true,
  timeout: 25000,
});

const RETRIES = 3;
const SLOW_MS = 4000;
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const signalSlow = (slow) => window.dispatchEvent(new CustomEvent("docsoins:network", { detail: { slow } }));

api.interceptors.request.use((cfg) => { cfg._t0 = Date.now(); return cfg; });

// Forfait expiré (402) : le médecin est dirigé vers « Mon forfait » ; la secrétaire voit seulement un message.
api.interceptors.response.use((res) => {
  signalSlow(Date.now() - (res.config._t0 || Date.now()) > SLOW_MS);
  if ((res.config.url || "").startsWith("/clinic")) fixNames(res.data);
  return res;
}, async (error) => {
  const cfg = error.config;
  // Coupure ou réseau lent : nouvel essai automatique (lectures uniquement), délai croissant 1 s, 2 s, 4 s.
  const transient = !error.response || [429, 502, 503, 504].includes(error.response.status);
  if (cfg && transient) signalSlow(true);
  if (cfg && transient && (cfg.method || "get") === "get" && navigator.onLine && (cfg._retry || 0) < RETRIES) {
    cfg._retry = (cfg._retry || 0) + 1;
    await wait(1000 * 2 ** (cfg._retry - 1));
    return api(cfg);
  }
  if (error.response?.status === 401 && cfg && !cfg._noSession && !NO_SESSION.some((p) => (cfg.url || "").startsWith(p)) && isActive()) {
    if (!cfg._refreshed && await refreshSession(api)) return api({ ...cfg, _refreshed: true });
    await waitForLogin();
    return api({ ...cfg, _refreshed: true });
  }
  if (error.response?.status === 403 && error.response.data?.detail === "STEP_UP_REQUIRED" && cfg && !cfg._stepped) {
    const { askStepUpCode } = await import("@/lib/stepUp");
    try {
      await askStepUpCode();
      return api({ ...cfg, _stepped: true });
    } catch (e) {
      if (e.message === "cancel") return Promise.reject({ ...error, response: { status: 499, data: { detail: "Action annulée" } } });
      return Promise.reject(e.response ? e : error);
    }
  }
  if (error.response?.status === 409 && String(error.response?.data?.detail || "").startsWith("Ajoutez votre n° d'Ordre")) {
    toast.error(error.response.data.detail, { id: "onmg", duration: 10000, action: { label: "Ouvrir Mon profil", onClick: () => window.location.assign("/medecin?v=cabinet&s=profil") } });
  }
  if (error.response?.status === 402) {
    if (window.location.pathname.startsWith("/caisse")) toast.error("Le forfait du cabinet a expiré. Demandez au médecin de le renouveler.", { id: "plan-expired" });
    else if (!window.location.search.includes("v=forfait")) window.location.assign("/medecin?v=forfait&expired=1");
  }
  return Promise.reject(error);
});

export const isNetworkError = (e) => !e?.response;

export function formatApiErrorDetail(detail) {
  if (detail == null) return navigator.onLine
    ? "Le réseau ne répond pas pour le moment. Réessayez dans un instant."
    : "Vous êtes hors ligne. Réessayez dès le retour du réseau.";
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return "Une erreur est survenue. Réessayez.";
  if (detail && typeof detail.msg === "string") return detail.msg;
  return String(detail);
}

export default api;
