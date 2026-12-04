import { useCallback, useEffect, useState } from "react";
import { Loader2 } from "lucide-react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import { Switch } from "@/components/ui/switch";

const card = "bg-white rounded-2xl border border-[#E3E9F0] shadow-[0_1px_2px_rgba(11,58,92,.04),0_6px_18px_rgba(11,58,92,.04)] p-5";
const input = "mt-1.5 w-full min-h-[44px] rounded-xl border-[1.5px] border-[#C4D2E4] bg-white px-3.5 text-sm text-[#0B3A5C] focus:outline-none focus:border-[#1F5FD1]";
const ROWS = [["cash", "Espèces au cabinet"], ["orange_on", "Orange Money", "orange", "Numéro Orange Money marchand"], ["mtn_on", "MTN MoMo", "mtn", "Numéro MTN MoMo marchand"], ["card", "Carte bancaire"]];

const Toggle = ({ k, label, on, onChange }) => (
  <label className="flex items-center justify-between gap-3 min-h-[52px] text-sm font-medium">{label}
    <Switch checked={on} onCheckedChange={onChange} aria-label={label} data-testid={`pay-${k}`} /></label>
);

const Pending = ({ p, busy, onConfirm, onReject }) => (
  <div className="rounded-xl bg-[#FFF4DC] text-[#6E5110] p-4 mb-4 text-sm" data-testid="payout-pending">
    <p className="font-semibold">Modification préparée par {p.by} le {new Date(p.created_at).toLocaleDateString("fr-FR")}</p>
    <div className="flex flex-wrap gap-2 mt-2">
      <button type="button" onClick={onConfirm} disabled={busy} className="min-h-[44px] px-4 rounded-xl bg-[#1F5FD1] text-white font-semibold" data-testid="payout-pending-confirm">Confirmer avec mon code</button>
      <button type="button" onClick={onReject} disabled={busy} className="min-h-[44px] px-4 rounded-xl border-[1.5px] border-[#C4D2E4] bg-white text-[#0B3A5C] font-semibold" data-testid="payout-pending-reject">Refuser</button>
    </div>
  </div>
);

// « Mes moyens d'encaissement » : le médecin enregistre les moyens qu'il accepte (numéros chiffrés côté serveur).
export const PayTab = () => {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [f, setF] = useState(null);
  const [busy, setBusy] = useState(false);
  const load = useCallback(() => api.get("/payout/me").then(({ data: d }) => { setData(d); setF({ cash: d.cash, card: d.card, orange_on: d.orange_on, mtn_on: d.mtn_on, orange: "", mtn: "", rib: "" }); })
    .catch((e) => setError(formatApiErrorDetail(e.response?.data?.detail))), []);
  useEffect(() => { load(); }, [load]);
  const run = async (fn, msg) => { setBusy(true); try { await fn(); toast.success(msg); await load(); } catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); } finally { setBusy(false); } };
  if (error) return <p className={`${card} max-w-[640px] text-sm`} data-testid="payout-error">{error}</p>;
  if (!f) return <Loader2 className="w-5 h-5 animate-spin text-[#1F5FD1]" />;
  const save = (e) => {
    e.preventDefault();
    const miss = ROWS.find(([k, , n]) => n && f[k] && !data[n] && !f[n].trim());
    if (miss) { toast.error(`Renseignez le ${miss[3].toLowerCase()}`); return; }
    run(() => api.put("/payout/me", { cash: f.cash, card: f.card, orange_on: f.orange_on, mtn_on: f.mtn_on, orange: f.orange.trim() || null, mtn: f.mtn.trim() || null, rib: f.rib.trim() || null }), "Moyens d'encaissement enregistrés");
  };
  return (
    <form onSubmit={save} className={`${card} max-w-[640px]`} data-testid="cabinet-payout">
      <p className="text-base font-semibold">Mes moyens d&apos;encaissement</p>
      <p className="text-[13px] text-[#5B6E85] mt-0.5 mb-2">Vos patients vous paient directement. DocSoins ne reçoit jamais l&apos;argent de vos consultations.</p>
      {data.pending && <Pending p={data.pending} busy={busy} onConfirm={() => run(() => api.post("/payout/me/pending/confirm"), "Modification confirmée")} onReject={() => run(() => api.post("/payout/me/pending/reject"), "Modification refusée")} />}
      {ROWS.map(([k, label, n, nl]) => (
        <div key={k} className="border-t border-[#EEF2F6] first-of-type:border-t-0">
          <Toggle k={k} label={label} on={!!f[k]} onChange={(v) => setF({ ...f, [k]: v })} />
          {n && f[k] && <label className="block text-[13px] font-semibold pb-3">{nl}
            <input className={input} inputMode="tel" value={f[n]} onChange={(e) => setF({ ...f, [n]: e.target.value })} placeholder={data[n] ? `Enregistré : ${data[n]}` : "+224 6•• •• •• ••"} data-testid={`pay-${n}-input`} />
            {data[n] && <span className="block text-[12px] font-normal text-[#5B6E85] mt-1">Laissez vide pour garder ce numéro.</span>}</label>}
        </div>))}
      <label className="block text-[13px] font-semibold border-t border-[#EEF2F6] pt-3">Compte bancaire (RIB), facultatif
        <input className={input} value={f.rib} onChange={(e) => setF({ ...f, rib: e.target.value })} placeholder={data.rib ? `Enregistré : ${data.rib}` : "RIB"} data-testid="pay-rib-input" /></label>
      <p className="text-[12.5px] text-[#5B6E85] mt-1.5">Prévu pour un futur versement direct. Aucun versement n&apos;est fait aujourd&apos;hui.</p>
      <p className="text-[12.5px] text-[#5B6E85] mt-3">Changer un numéro ou le RIB demande le code de double authentification.</p>
      <button type="submit" disabled={busy} className="mt-4 inline-flex items-center gap-1.5 min-h-[44px] px-5 rounded-xl bg-[#1F5FD1] text-white text-sm font-semibold disabled:opacity-60" data-testid="pay-save">{busy && <Loader2 className="w-4 h-4 animate-spin" />}Enregistrer</button>
    </form>
  );
};
