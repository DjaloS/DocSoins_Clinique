import { useCallback, useEffect, useState } from "react";
import { Sparkles } from "lucide-react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import { formatDateFr } from "@/lib/format";
import { Switch } from "@/components/ui/switch";

const card = "bg-white rounded-2xl border border-[#E2E8F0] p-4";
const err = (e) => { if (e?.response?.status !== 499) toast.error(formatApiErrorDetail(e.response?.data?.detail)); };

// Console admin de l'assistant de rédaction : interrupteur général, quotas, activation par médecin, suivi sans contenu médical.
export const AdminAi = () => {
  const [s, setS] = useState(null);
  const [quota, setQuota] = useState("");
  const [filter, setFilter] = useState("");
  const [docs, setDocs] = useState([]);
  const [sel, setSel] = useState([]);
  const [stats, setStats] = useState(null);
  const [activity, setActivity] = useState([]);
  const [hist, setHist] = useState([]);

  const load = useCallback(() => {
    api.get("/admin/ai/settings").then(({ data }) => { setS(data); setQuota(String(data.default_quota)); });
    api.get("/admin/ai/doctors", { params: { ai: filter } }).then(({ data }) => setDocs(data.items));
    api.get("/admin/ai/stats").then(({ data }) => setStats(data));
    api.get("/admin/ai/activity").then(({ data }) => setActivity(data.items));
    api.get("/admin/ai/settings-log").then(({ data }) => setHist(data.items));
  }, [filter]);
  useEffect(() => { load(); }, [load]);

  const save = (enabled, q) => api.put("/admin/ai/settings", { enabled, default_quota: Number(q) }).then(() => { toast.success("Réglages de l'assistant enregistrés"); load(); }).catch(err);
  const setDoc = (id, body) => api.put(`/admin/ai/doctors/${id}`, body).then(load).catch(err);
  const bulk = (enabled) => api.post("/admin/ai/doctors/bulk", { doctor_ids: sel, enabled }).then(() => { toast.success(`${sel.length} médecin(s) mis à jour`); setSel([]); load(); }).catch(err);

  if (!s) return null;
  return (
    <div className="space-y-4 max-w-4xl" data-testid="admin-ai">
      <div className={card}>
        <h3 className="font-heading font-semibold text-[#0B3A5C] flex items-center gap-2"><Sparkles className="w-4 h-4 text-[#1F5FD1]" />Assistant de rédaction (dictée automatique incluse)</h3>
        <label className="flex items-center justify-between gap-3 min-h-[48px] mt-2">
          <span className="text-sm">Assistant de rédaction activé sur la plateforme</span>
          <Switch checked={s.enabled} onCheckedChange={(v) => save(v, quota)} data-testid="ai-global-switch" />
        </label>
        <div className="flex items-end gap-2">
          <label className="flex-1"><span className="text-xs text-[#5B6B7A]">Quota par défaut (documents / mois / médecin)</span>
            <input type="number" min="1" value={quota} onChange={(e) => setQuota(e.target.value)} className="h-11 w-full rounded-xl border border-[#E2E8F0] px-3 text-sm" data-testid="ai-default-quota" /></label>
          <button type="button" onClick={() => save(s.enabled, quota)} className="min-h-[44px] px-4 rounded-xl bg-[#1F5FD1] text-white text-sm" data-testid="ai-save-quota">Enregistrer</button>
        </div>
        <p className="text-xs text-[#5B6B7A] mt-2">Fonctions prévues : {Object.values(s.feature_labels).join(" · ")}. Liaison à un forfait payant : non activée.</p>
      </div>

      {stats && (
        <div className={`${card} grid grid-cols-3 gap-2 text-center`} data-testid="ai-stats">
          <div><p className="text-xl font-bold">{stats.today}</p><p className="text-xs text-[#5B6B7A]">aujourd&apos;hui</p></div>
          <div><p className="text-xl font-bold">{stats.month_total}</p><p className="text-xs text-[#5B6B7A]">ce mois-ci</p></div>
          <div><p className="text-xl font-bold">{stats.est_credits_month}</p><p className="text-xs text-[#5B6B7A]">crédits estimés</p></div>
          <p className="col-span-3 text-xs text-left text-[#5B6B7A]">Par médecin ce mois : {stats.by_doctor.map((d) => `${d.doctor_name} (${d.n})`).join(", ") || "aucun"} · Par jour : {stats.by_day.map((d) => `${d.day.slice(5)} : ${d.n}`).join(", ") || "aucun"}</p>
        </div>
      )}

      <div className={card}>
        <div className="flex flex-wrap items-center gap-2 mb-3">
          <select value={filter} onChange={(e) => setFilter(e.target.value)} className="h-11 rounded-xl border border-[#E2E8F0] px-3 text-sm" data-testid="ai-filter">
            <option value="">Tous les médecins</option><option value="on">Assistant activé</option><option value="off">Assistant désactivé</option>
          </select>
          <button type="button" disabled={!sel.length} onClick={() => bulk(true)} className="min-h-[44px] px-3 rounded-xl border border-[#1F5FD1] text-[#1F5FD1] text-sm disabled:opacity-40" data-testid="ai-bulk-on">Activer la sélection</button>
          <button type="button" disabled={!sel.length} onClick={() => bulk(false)} className="min-h-[44px] px-3 rounded-xl border border-[#E2E8F0] text-sm disabled:opacity-40" data-testid="ai-bulk-off">Désactiver la sélection</button>
        </div>
        <ul className="divide-y divide-[#F1F4F8]">
          {docs.map((d) => (
            <li key={d.id} className="flex flex-wrap items-center gap-3 py-2" data-testid={`ai-doctor-${d.id}`}>
              <input type="checkbox" className="w-5 h-5 accent-[#1F5FD1]" checked={sel.includes(d.id)} onChange={(e) => setSel(e.target.checked ? [...sel, d.id] : sel.filter((x) => x !== d.id))} data-testid={`ai-select-${d.id}`} />
              <div className="flex-1 min-w-[160px] text-sm">
                <p className="font-medium">{d.name} <span className="text-xs text-[#5B6B7A]">{d.specialty}</span></p>
                <p className="text-xs text-[#5B6B7A]">{d.ai_enabled ? `Activé${d.enabled_at ? ` le ${formatDateFr(d.enabled_at)}` : ""}` : "Désactivé"} · {d.used_month} / {d.quota} ce mois</p>
              </div>
              <input type="number" min="1" placeholder="Quota perso" defaultValue={d.custom_quota ?? ""} onBlur={(e) => { const v = e.target.value === "" ? null : Number(e.target.value); if (v !== (d.custom_quota ?? null)) setDoc(d.id, { quota: v }); }}
                className="h-11 w-28 rounded-xl border border-[#E2E8F0] px-2 text-sm" data-testid={`ai-quota-${d.id}`} />
              <Switch checked={d.ai_enabled} onCheckedChange={(v) => setDoc(d.id, { enabled: v })} data-testid={`ai-switch-${d.id}`} />
            </li>
          ))}
        </ul>
      </div>

      <div className="grid md:grid-cols-2 gap-4">
        <div className={card} data-testid="ai-activity"><h4 className="font-semibold text-sm mb-2">Journal d&apos;activité</h4>
          {activity.length === 0 && <p className="text-xs text-[#5B6B7A]">Aucune utilisation.</p>}
          {activity.slice(0, 50).map((a, i) => <p key={i} className="text-xs py-1">{formatDateFr(a.at)} · {a.doctor_name} · {a.kind_label}</p>)}
        </div>
        <div className={card} data-testid="ai-settings-log"><h4 className="font-semibold text-sm mb-2">Historique des réglages</h4>
          {hist.length === 0 && <p className="text-xs text-[#5B6B7A]">Aucun changement.</p>}
          {hist.slice(0, 50).map((h, i) => <p key={i} className="text-xs py-1">{formatDateFr(h.at)} · {h.admin} · {{ enable: "a activé", disable: "a désactivé", quota: "a changé le quota de", settings: "a modifié les réglages généraux" }[h.action]} {h.doctor_name || ""}</p>)}
        </div>
      </div>
    </div>
  );
};
