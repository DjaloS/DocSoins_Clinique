import { useEffect, useState } from "react";
import { toast } from "sonner";
import api from "@/lib/api";
import { formatGNF, titleName, METHOD_LABELS } from "@/lib/format";
import { receiptPdf } from "@/components/PatientReceipts";
import { setPdfSink } from "@/lib/pdfSink";
import { fieldCls, todayIso } from "@/components/staff/SidePanel";
import { useClinicMe } from "@/lib/clinic";

const g = (v) => formatGNF(v).replace(/[\u202f\u00a0]/g, " ");
const day = (iso) => iso.slice(0, 10);
const yest = () => { const d = new Date(); d.setUTCDate(d.getUTCDate() - 1); return d.toISOString().slice(0, 10); };
const longDay = (d) => new Date(`${d}T12:00:00Z`).toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long", year: "numeric", timeZone: "UTC" }).replace(/^./, (c) => c.toUpperCase());
const head = (d) => (d === todayIso() ? `Aujourd'hui, ${longDay(d).replace(/^\S+ /, "")}` : d === yest() ? `Hier, ${longDay(d).replace(/^\S+ /, "")}` : longDay(d));
const hm = (iso) => { const d = new Date(iso); return `${d.getUTCHours()} h ${String(d.getUTCMinutes()).padStart(2, "0")}`; };

// Export CSV : UTF-8 avec BOM, point-virgule, champs administratifs seulement.
const exportCsv = (rows) => {
  const q = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
  const lines = [["Date", "Heure", "Patient", "Numéro", "Montant (GNF)", "Moyen"].map(q).join(";"),
    ...rows.map((d) => [day(d.receipt.date).split("-").reverse().join("/"), hm(d.receipt.date), titleName(d.patient_name), d.receipt.number, d.receipt.amount_gnf, METHOD_LABELS[d.receipt.method] || d.receipt.method].map(q).join(";"))];
  const url = URL.createObjectURL(new Blob(["\uFEFF" + lines.join("\r\n")], { type: "text/csv;charset=utf-8" }));
  const a = Object.assign(document.createElement("a"), { href: url, download: `recus-${todayIso()}.csv` });
  document.body.appendChild(a); a.click(); a.remove(); URL.revokeObjectURL(url);
};

// Reçus du cabinet groupés par jour, recherche, filtres par moyen de paiement, export.
export const SecReceipts = () => {
  const [cme] = useClinicMe();
  const place = cme?.roles?.includes("secretaire") ? "de la clinique" : "du cabinet";
  const [items, setItems] = useState(null);
  const [q, setQ] = useState("");
  const [m, setM] = useState("all");
  useEffect(() => { api.get("/documents").then(({ data }) => setItems(data.items.filter((d) => d.type === "rec"))).catch(() => setItems([])); }, []);
  const all = items || [];
  const needle = q.trim().toLowerCase();
  const found = all.filter((d) => !needle || titleName(d.patient_name).toLowerCase().includes(needle) || String(d.receipt.number).toLowerCase().includes(needle));
  const methods = [...new Set(all.map((d) => d.receipt.method))];
  const rows = found.filter((d) => m === "all" || d.receipt.method === m).sort((x, y) => y.receipt.date.localeCompare(x.receipt.date));
  const groups = rows.reduce((o, d) => { (o[day(d.receipt.date)] ||= []).push(d); return o; }, {});
  const view = (r) => {
    const w = window.open("", "_blank");
    setPdfSink((_n, blob) => { const u = URL.createObjectURL(blob); if (w) w.location.href = u; else window.location.href = u; });
    try { receiptPdf(r); } catch { w?.close(); toast.error("Reçu indisponible"); } finally { setPdfSink(null); }
  };
  const pill = (on) => `min-h-[36px] px-3.5 rounded-full border text-[13px] font-semibold whitespace-nowrap ${on ? "bg-[#0B3A5C] border-[#0B3A5C] text-white" : "bg-white border-[#DCE4EE]"}`;
  return (
    <div className="space-y-4 text-[#0B3A5C]" data-testid="sec-receipts">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div><h1 className="text-2xl md:text-[28px] font-bold tracking-[-0.3px]">Reçus</h1>
          <p className="text-[13.5px] text-[#34506B]" data-testid="docs-intro">Les reçus de paiement {place}. Les ordonnances et comptes rendus restent réservés au médecin.</p></div>
        <button type="button" onClick={() => exportCsv(rows)} disabled={!rows.length} className="w-full sm:w-auto min-h-[42px] px-4 rounded-xl border border-[#DCE4EE] bg-white text-[13.5px] font-semibold disabled:opacity-50" data-testid="rec-export">Exporter</button>
      </div>
      <section className="bg-white rounded-2xl border border-[#E3E9F0] px-3.5 md:px-5 py-4 space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex gap-1.5 overflow-x-auto no-scrollbar max-w-full" data-testid="rec-filters">
            <button type="button" onClick={() => setM("all")} className={pill(m === "all")} data-testid="rec-filter-all">Tous</button>
            {methods.map((k) => <button key={k} type="button" onClick={() => setM(k)} className={pill(m === k)} data-testid={`rec-filter-${k}`}>{METHOD_LABELS[k] || k} <span className="font-normal">({found.filter((d) => d.receipt.method === k).length})</span></button>)}</div>
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Rechercher un patient ou un numéro" className={`${fieldCls} md:flex-1 md:min-w-[220px]`} data-testid="rec-search" />
          <span className="text-[13px] text-[#5B6E85] whitespace-nowrap" data-testid="rec-count">{rows.length} reçu{rows.length > 1 ? "s" : ""}</span>
        </div>
        {items === null && <p className="text-sm text-[#5B6E85]">Chargement…</p>}
        {items !== null && !rows.length && <p className="py-5 text-center text-sm text-[#5B6E85]" data-testid="rec-empty">Aucun reçu pour cette période</p>}
        {Object.entries(groups).map(([d, list]) => (
          <div key={d} data-testid={`rec-day-${d}`}><p className="text-[13px] font-semibold text-[#34506B] pt-1 pb-1.5">{head(d)}</p>
            <div className="divide-y divide-[#EEF2F6]">{list.map((x) => (
              <div key={x.id} className="flex flex-wrap md:flex-nowrap items-center gap-x-3 gap-y-1 py-2.5" data-testid={`rec-row-${x.id}`}>
                <span className="w-8 h-8 rounded-full bg-[#FFF4DC] text-[#6E5110] text-[11.5px] font-bold flex items-center justify-center shrink-0">R</span>
                <span className="min-w-0 flex-1 basis-[calc(100%-44px)] md:basis-auto"><b className="block text-sm truncate" title={titleName(x.patient_name)}>{titleName(x.patient_name)}</b><span className="text-[12px] text-[#5B6E85] whitespace-nowrap" data-testid={`rec-num-${x.id}`}>{x.receipt.number}</span></span>
                <b className="text-sm whitespace-nowrap pl-11 md:pl-0 md:w-[120px] md:text-right" data-testid={`rec-amount-${x.id}`}>{g(x.receipt.amount_gnf)}</b>
                <span className="text-[12.5px] text-[#5B6E85] whitespace-nowrap md:w-[150px]">{METHOD_LABELS[x.receipt.method] || x.receipt.method}, {hm(x.receipt.date)}</span>
                <button type="button" onClick={() => view(x.receipt)} className="ml-auto min-h-[36px] px-3 rounded-xl border border-[#DCE4EE] text-[12.5px] font-semibold whitespace-nowrap hover:border-[#1F5FD1]" data-testid={`rec-view-${x.id}`}>Voir le reçu</button>
              </div>))}</div></div>))}
      </section>
    </div>
  );
};
