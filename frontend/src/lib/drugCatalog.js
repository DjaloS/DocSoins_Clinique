import Dexie from "dexie";
import api from "@/lib/api";

// Référentiel médicaments importé par l'admin, gardé en cache sur l'appareil pour la recherche hors connexion.
const db = new Dexie("guidoc_catalog");
db.version(1).stores({ drugs: "id", meta: "k" });

export const norm = (s) => (s || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9]+/g, " ").trim();

export const drugLabel = (d) => [d.brand ? `${d.brand} (${d.dci})` : d.dci, d.form, d.strength].filter(Boolean).join(" · ");

let mem = null;
let meta = { version: "", count: 0, interactions_configured: false };

const index = (items) => items.map((d) => ({ ...d, _s: norm(`${d.dci} ${d.brand || ""}`) }));

export async function loadCatalog() {
  if (!mem) {
    mem = index(await db.drugs.toArray());
    const m = await db.meta.get("meta");
    if (m) meta = m.v;
  }
  if (navigator.onLine) {
    try {
      const { data: m } = await api.get("/drugs/catalog/meta");
      if (m.version !== meta.version || m.count !== mem.length) {
        const { data } = await api.get("/drugs/catalog");
        await db.transaction("rw", db.drugs, db.meta, async () => {
          await db.drugs.clear();
          await db.drugs.bulkPut(data.items);
          await db.meta.put({ k: "meta", v: { version: data.version, count: data.count, interactions_configured: data.interactions_configured } });
        });
        mem = index(data.items);
      }
      meta = { version: m.version, count: m.count, interactions_configured: m.interactions_configured };
    } catch { /* hors connexion : on garde le cache */ }
  }
  return { items: mem, meta };
}

const lev = (a, b, max) => {
  if (Math.abs(a.length - b.length) > max) return max + 1;
  let prev = Array.from({ length: b.length + 1 }, (_, i) => i);
  for (let i = 1; i <= a.length; i += 1) {
    const cur = [i];
    let best = i;
    for (let j = 1; j <= b.length; j += 1) {
      cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
      best = Math.min(best, cur[j]);
    }
    if (best > max) return max + 1;
    prev = cur;
  }
  return prev[b.length];
};

const score = (d, q, tol) => {
  if (d._s.startsWith(q)) return 0;
  const words = d._s.split(" ");
  if (words.some((w) => w.startsWith(q))) return 1;
  if (d._s.includes(q)) return 2;
  if (!tol) return null;
  const dist = Math.min(...words.map((w) => Math.min(lev(q, w.slice(0, q.length), tol), lev(q, w, tol))));
  return dist <= tol ? 2 + dist : null;
};

// Recherche tolérante aux fautes de frappe (DCI ou nom commercial), favoris du médecin en tête.
export function searchDrugs(items, q, favKeys = [], limit = 12) {
  const fav = new Set(favKeys);
  const nq = norm(q);
  if (!nq) return items.filter((d) => fav.has(d.id)).slice(0, limit);
  const tol = nq.length <= 3 ? 0 : nq.length <= 6 ? 1 : 2;
  return items
    .map((d) => ({ d, s: score(d, nq, tol) }))
    .filter((x) => x.s !== null)
    .map((x) => ({ ...x, s: x.s - (fav.has(x.d.id) ? 0.5 : 0) }))
    .sort((a, b) => a.s - b.s || a.d.dci.localeCompare(b.d.dci))
    .slice(0, limit)
    .map((x) => x.d);
}
