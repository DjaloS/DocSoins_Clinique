import api from "@/lib/api";

const PREFIX = "guidoc_cache:";
const TTL_MS = 24 * 60 * 60 * 1000;

const keyOf = (url, params) => PREFIX + url + "?" + new URLSearchParams(params || {}).toString();

export const readCache = (url, params) => {
  try {
    const raw = localStorage.getItem(keyOf(url, params));
    if (!raw) return null;
    const { t, data } = JSON.parse(raw);
    return Date.now() - t < TTL_MS ? data : null;
  } catch { return null; }
};

// Stale-while-revalidate : renvoie le cache immédiatement puis rafraîchit en arrière-plan.
export const cachedGet = async (url, params, onData) => {
  const cached = readCache(url, params);
  if (cached) onData(cached, true);
  try {
    const { data } = await api.get(url, { params });
    try { localStorage.setItem(keyOf(url, params), JSON.stringify({ t: Date.now(), data })); } catch { /* quota */ }
    onData(data, false);
  } catch (e) {
    if (!cached) throw e;
  }
};
