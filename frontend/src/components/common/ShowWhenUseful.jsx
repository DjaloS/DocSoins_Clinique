import { useCallback, useEffect, useRef, useState } from "react";

// Règle commune « afficher seulement si utile » : rien n'est rendu sans données.
export const isUseful = (v) => (Array.isArray(v) ? v.length > 0 : typeof v === "number" ? v > 0
  : v && typeof v === "object" ? Object.values(v).some(isUseful) : Boolean(v));

export const Useful = ({ when, children }) => (isUseful(when) ? (typeof children === "function" ? children(when) : children) : null);

// Onglets : garde ceux qui ont des éléments ; moins de `min` types utiles = aucun onglet.
export const usefulTabs = (tabs, min = 2) => {
  const kept = tabs.filter((t) => !t.always && isUseful(t.count));
  return kept.length >= min ? tabs.filter((t) => t.always || isUseful(t.count)) : [];
};

// Liste paginée côté serveur : fetchPage(offset, limit) -> { items, total } ; `key` change = retour à la première page.
export const usePagedList = (fetchPage, key, size = 8) => {
  const [s, setS] = useState({ items: null, total: 0 });
  const [busy, setBusy] = useState(false);
  const ref = useRef(fetchPage);
  ref.current = fetchPage;
  const reload = useCallback(() => ref.current(0, size).then((r) => setS({ items: r.items, total: r.total })).catch(() => setS({ items: [], total: 0 })), [size]);
  useEffect(() => { reload(); }, [key, reload]);
  const more = () => {
    setBusy(true);
    ref.current(s.items.length, size).then((r) => setS((o) => ({ items: [...o.items, ...r.items], total: r.total }))).finally(() => setBusy(false));
  };
  return { items: s.items, total: s.total, more, busy, reload };
};

export const ShowMore = ({ shown, total, onMore, busy, testId }) => (shown < total ? (
  <div className="flex flex-col items-center gap-1 pt-3" data-testid={testId}>
    <button type="button" disabled={busy} onClick={onMore} data-testid={`${testId}-btn`}
      className="min-h-[44px] px-6 rounded-xl border-[1.5px] border-[#1F5FD1] text-[#1F5FD1] bg-white text-sm font-semibold hover:bg-[#EEF3FC] disabled:opacity-60">Afficher plus</button>
    <span className="text-[13px] text-[#5F7085]" data-testid={`${testId}-count`}>{shown} lignes affichées sur {total}</span>
  </div>) : null);
