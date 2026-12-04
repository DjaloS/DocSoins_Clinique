// Session : prolongation silencieuse, et requêtes mises en attente pendant la reconnexion (rien n'est perdu).
let active = false;
let refreshing = null;
let waiters = [];
const listeners = new Set();
export const state = { expired: false, expiresAt: null };

const emit = () => listeners.forEach((fn) => fn({ ...state }));
export const onSession = (fn) => { listeners.add(fn); fn({ ...state }); return () => listeners.delete(fn); };

export const setActive = (on) => {
  active = on;
  if (!on) { state.expired = false; state.expiresAt = null; waiters.forEach((w) => w.reject(new Error("logout"))); waiters = []; emit(); }
};
export const isActive = () => active;

export const setExpiry = (iso) => { state.expiresAt = iso ? new Date(iso).getTime() : null; emit(); };

export const refreshSession = (api, extend = false) => {
  refreshing = refreshing || api.post("/auth/refresh", null, { _noSession: true })
    .then(({ data }) => { if (extend || !state.expiresAt) setExpiry(data.session_expires_at); return true; })
    .catch(() => false)
    .finally(() => { setTimeout(() => { refreshing = null; }, 0); });
  return refreshing;
};

// Requête bloquée : attend la reconnexion puis repart.
export const waitForLogin = () => new Promise((resolve, reject) => {
  waiters.push({ resolve, reject });
  if (!state.expired) { state.expired = true; emit(); }
});

export const markExpired = () => { if (active && !state.expired) { state.expired = true; emit(); } };

export const relogged = (iso) => {
  state.expired = false;
  setExpiry(iso || new Date(Date.now() + 12 * 3600 * 1000).toISOString());
  const w = waiters; waiters = [];
  w.forEach((x) => x.resolve());
};
