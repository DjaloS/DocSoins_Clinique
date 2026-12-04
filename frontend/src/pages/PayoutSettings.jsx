import { useCallback, useEffect, useState } from "react";
import { Loader2, ShieldCheck, Wallet, History } from "lucide-react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";

const NUMS = [["orange", "Numéro Orange Money marchand", "+224 62X XX XX XX"], ["mtn", "Numéro MTN MoMo marchand", "+224 66X XX XX XX"]];
const STATUS = { COMPLETE: "Complet", INCOMPLETE: "À compléter", PENDING_CHANGE: "Modification en attente de votre confirmation" };

const Pending = ({ p, onConfirm, onReject, busy }) => (
  <div className="rounded-2xl border border-[#E09F00] bg-[#FFF8E6] p-4 space-y-2" data-testid="payout-pending">
    <p className="text-sm font-medium">Modification préparée par {p.by} le {new Date(p.created_at).toLocaleString("fr-FR")}</p>
    <p className="text-xs text-[#5A6E65]">Espèces : {p.cash ? "oui" : "non"} · Carte : {p.card ? "oui" : "non"} · Orange : {p.orange || "aucun"} · MTN : {p.mtn || "aucun"} · RIB : {p.rib || "aucun"}</p>
    <div className="flex gap-2">
      <button type="button" onClick={onConfirm} disabled={busy} className="px-4 min-h-[44px] rounded-xl bg-[#0A6E4F] text-white text-sm" data-testid="payout-pending-confirm">Confirmer avec mon code</button>
      <button type="button" onClick={onReject} disabled={busy} className="px-4 min-h-[44px] rounded-xl border border-[#E2E8F0] text-sm" data-testid="payout-pending-reject">Refuser</button>
    </div>
  </div>
);

const Log = ({ rows }) => rows.length > 0 && (
  <details className="bg-white rounded-2xl border border-[#E2E8F0] p-4" data-testid="payout-log">
    <summary className="text-sm font-medium cursor-pointer flex items-center gap-2"><History className="w-4 h-4" />Journal des modifications</summary>
    <ul className="mt-2 space-y-1 text-xs text-[#5A6E65]">
      {rows.map((r) => <li key={r.id}>{new Date(r.at).toLocaleString("fr-FR")} · {r.by} ({r.by_role}) · {r.field} : {String(r.old ?? "vide")} → {String(r.new ?? "vide")} · {r.status}</li>)}
    </ul>
  </details>
);

// Médecin validé : moyens d'encaissement (chiffrés). L'argent des consultations va directement au médecin.
export default function PayoutSettings() {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [form, setForm] = useState({ cash: false, card: false, orange: "", mtn: "", rib: "" });
  const [busy, setBusy] = useState(false);
  const [active, setActive] = useState(["CASH"]);
  useEffect(() => { api.get("/doctors/payment-methods/active").then(({ data: a }) => setActive(a.active)).catch(() => {}); }, []);
  const soon = (m) => !active.includes(m);
  const Badge = ({ m }) => soon(m) && <span className="ml-2 text-[10px] rounded-full bg-[#FFF4DB] text-[#8A5A00] px-2 py-0.5" data-testid={`payout-soon-${m}`}>En cours d&apos;intégration</span>;
  const load = useCallback(() => api.get("/payout/me").then(({ data: d }) => { setData(d); setForm({ cash: d.cash, card: d.card, orange: "", mtn: "", rib: "" }); })
    .catch((e) => setError(formatApiErrorDetail(e.response?.data?.detail))), []);
  useEffect(() => { load(); }, [load]);
  const run = async (fn, msg) => { setBusy(true); try { await fn(); toast.success(msg); await load(); } catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); } finally { setBusy(false); } };
  const save = (e) => { e.preventDefault(); run(() => api.put("/payout/me", { cash: form.cash, card: form.card, orange: form.orange || null, mtn: form.mtn || null, rib: form.rib || null }), "Moyens d'encaissement enregistrés (chiffrés)"); };
  const remove = (k) => run(() => api.put("/payout/me", { cash: form.cash, card: form.card, [k]: "" }), "Supprimé");

  if (error) return <p className="text-sm text-[#8A5A00] bg-[#FFF4DB] rounded-xl p-4 max-w-xl" data-testid="payout-error">{error}</p>;
  if (!data) return <Loader2 className="w-5 h-5 animate-spin text-[#0A6E4F]" />;
  return (
    <div className="max-w-xl space-y-4" data-testid="payout-page">
      <div>
        <h1 className="font-heading text-2xl font-bold text-[#1A2E26] flex items-center gap-2"><Wallet className="w-6 h-6 text-[#0A6E4F]" />Mes moyens d&apos;encaissement</h1>
        <p className="text-sm text-[#5A6E65] mt-1">Vos patients vous paient directement : DocSoins ne reçoit jamais l&apos;argent des consultations. Ils voient seulement les moyens acceptés, jamais vos numéros.</p>
        <p className="text-xs mt-2" data-testid="payout-status">Statut : <b>{STATUS[data.status]}</b></p>
      </div>
      {data.pending && <Pending p={data.pending} busy={busy} onConfirm={() => run(() => api.post("/payout/me/pending/confirm"), "Modification confirmée")} onReject={() => run(() => api.post("/payout/me/pending/reject"), "Modification refusée")} />}
      <form onSubmit={save} className="bg-white rounded-2xl border border-[#E2E8F0] p-4 space-y-4">
        {[["cash", "Espèces au cabinet", "CASH"], ["card", "J'accepte la carte à mon cabinet", "CARD"]].map(([k, l, m]) => (
          <label key={k} className={`flex items-center justify-between gap-3 min-h-[44px] text-sm ${soon(m) ? "opacity-60" : ""}`}><span>{l}<Badge m={m} /></span><Switch checked={form[k]} onCheckedChange={(v) => setForm({ ...form, [k]: v })} data-testid={`payout-${k}`} /></label>
        ))}
        {(soon("ORANGE_MONEY") || soon("MTN_MOMO")) && <p className="text-xs text-[#8A5A00] bg-[#FFF8E6] rounded-lg p-2" data-testid="payout-soon-note">Le paiement par Orange Money et MTN MoMo sera bientôt disponible. Vous pouvez déjà renseigner vos numéros marchands pour une activation plus rapide.</p>}
        <p className="text-[11px] text-[#5A6E65] -mt-2">Aucun numéro de carte n&apos;est demandé ni enregistré.</p>
        {NUMS.map(([k, l, ph]) => (
          <div key={k} className={soon(k === "orange" ? "ORANGE_MONEY" : "MTN_MOMO") ? "opacity-60" : ""}>
            <Label>{l}<Badge m={k === "orange" ? "ORANGE_MONEY" : "MTN_MOMO"} /></Label>
            {data[k] && <p className="text-xs text-[#5A6E65] flex items-center gap-2" data-testid={`payout-${k}-current`}>Actuel : <span className="font-mono-num">{data[k]}</span><button type="button" onClick={() => remove(k)} className="underline min-h-[32px]" data-testid={`payout-${k}-remove`}>Supprimer</button></p>}
            <Input className="h-11 font-mono-num" inputMode="tel" value={form[k]} onChange={(e) => setForm({ ...form, [k]: e.target.value })} placeholder={data[k] ? "Nouveau numéro (laisser vide = inchangé)" : ph} data-testid={`payout-${k}-input`} />
          </div>
        ))}
        <div>
          <Label>Compte bancaire (RIB), facultatif</Label>
          <p className="text-[11px] text-[#5A6E65]">Prévu pour un futur versement direct par Djomy. Aucun versement n&apos;est fait aujourd&apos;hui.</p>
          {data.rib && <p className="text-xs text-[#5A6E65]" data-testid="payout-rib-current">Actuel : <span className="font-mono-num">{data.rib}</span> <button type="button" onClick={() => remove("rib")} className="underline" data-testid="payout-rib-remove">Supprimer</button></p>}
          <Input className="h-11 font-mono-num" value={form.rib} onChange={(e) => setForm({ ...form, rib: e.target.value })} placeholder={data.rib ? "Nouveau RIB (laisser vide = inchangé)" : "RIB"} data-testid="payout-rib-input" />
        </div>
        <p className="text-xs text-[#5A6E65] flex items-start gap-1.5"><ShieldCheck className="w-4 h-4 shrink-0 text-[#0A6E4F]" />Changer un numéro ou un RIB demande votre code de double authentification (si elle est activée) et vous envoie un e-mail d&apos;alerte.</p>
        <button type="submit" disabled={busy} className="w-full min-h-[48px] rounded-xl bg-[#0A6E4F] text-white font-medium" data-testid="payout-save">{busy ? <Loader2 className="w-4 h-4 animate-spin mx-auto" /> : "Enregistrer"}</button>
      </form>
      <Log rows={data.log} />
    </div>
  );
}
