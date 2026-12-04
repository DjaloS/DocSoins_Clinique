import { useEffect, useState } from "react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import { Switch } from "@/components/ui/switch";
import { titleName } from "@/lib/format";

const TYPES = [["cabinet", "Cabinet"], ["centre", "Centre médical"], ["clinique", "Clinique"], ["hopital", "Hôpital"]];
const list = (s) => s.split(",").map((x) => x.trim()).filter(Boolean);

// Admin « Annuaire » : spécialités + synonymes, type des établissements et urgences 24 h/24.
export const AdminDirectory = () => {
  const [specs, setSpecs] = useState([]);
  const [clinics, setClinics] = useState([]);
  const [secondary, setSecondary] = useState([]);
  const loadSec = () => api.get("/search/admin/secondary").then(({ data }) => setSecondary(data.items)).catch(() => {});
  const review = async (d, specialty, action) => {
    try { await api.put(`/search/admin/doctors/${d.id}/secondary`, { specialty, action }); toast.success(action === "remove" ? "Spécialité retirée" : "Spécialité vérifiée"); loadSec(); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
  };
  useEffect(() => {
    api.get("/search/admin/specialties").then(({ data }) => setSpecs(data.items)).catch(() => {});
    api.get("/search/admin/clinics").then(({ data }) => setClinics(data.items)).catch(() => {});
    loadSec();
  }, []);
  const edit = (i, k, v) => setSpecs((s) => s.map((x, j) => (j === i ? { ...x, [k]: v } : x)));
  const save = async () => {
    try { const { data } = await api.put("/search/admin/specialties", { items: specs }); setSpecs(data.items); toast.success("Spécialités enregistrées"); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
  };
  const saveClinic = async (c, patch) => {
    const next = { ...c, ...patch };
    setClinics((l) => l.map((x) => (x.id === c.id ? next : x)));
    try { await api.put(`/search/admin/clinics/${c.id}`, { type: next.type || "cabinet", specialties: next.specialties || [], emergency_24h: !!next.emergency_24h, listed: true }); toast.success("Établissement enregistré"); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
  };
  return (
    <div className="space-y-6 max-w-5xl" data-testid="admin-directory">
      <section className="bg-white rounded-2xl border border-[#E2E8F0] p-4" data-testid="dir-secondary">
        <h3 className="font-heading font-semibold text-[#0B3A5C] mb-2">Spécialités secondaires déclarées</h3>
        {secondary.length === 0 && <p className="text-sm text-[#5B6B7A]">Aucune spécialité secondaire déclarée.</p>}
        {secondary.map((d) => (
          <div key={d.id} className="border-t border-[#F1F4F8] py-2" data-testid={`dir-secondary-${d.id}`}>
            <p className="text-sm font-semibold text-[#0B3A5C]">{titleName(d.name)} <span className="font-normal text-[#5B6B7A]">· principale : {d.specialty}</span></p>
            <div className="flex flex-wrap gap-2 mt-1">{d.secondary_specialties.map((s) => { const ok = (d.secondary_review || {})[s] === "APPROVED"; return (
              <span key={s} className="inline-flex items-center gap-2 rounded-xl border border-[#E2E8F0] px-3 min-h-[40px] text-sm">{s}
                <span className={`text-xs ${ok ? "text-[#1F5FD1]" : "text-[#8A5A00]"}`}>{ok ? "vérifiée" : "à vérifier"}</span>
                {!ok && <button type="button" onClick={() => review(d, s, "approve")} className="text-xs font-semibold text-[#1F5FD1]" data-testid={`dir-sec-approve-${d.id}-${s}`}>Vérifier</button>}
                <button type="button" onClick={() => review(d, s, "remove")} className="text-xs font-semibold text-[#B42318]" data-testid={`dir-sec-remove-${d.id}-${s}`}>Retirer</button></span>); })}</div>
          </div>))}
      </section>
      <section className="bg-white rounded-2xl border border-[#E2E8F0] p-4">
        <div className="flex items-center justify-between mb-3"><h3 className="font-heading font-semibold text-[#0B3A5C]">Spécialités et synonymes</h3>
          <button type="button" onClick={save} className="min-h-[44px] px-4 rounded-xl bg-[#1F5FD1] text-white text-sm font-semibold" data-testid="dir-specs-save">Enregistrer</button></div>
        <div className="hidden md:grid md:grid-cols-[320px_1fr_1fr] gap-2 text-xs font-semibold text-[#5B6B7A]"><span>Nom affiché</span><span>Synonymes tapés par les patients</span><span>Spécialité sur la fiche médecin</span></div>
        <div className="space-y-2">{specs.map((s, i) => (
          <div key={s.id} className="grid md:grid-cols-[320px_1fr_1fr] gap-2 border-t border-[#F1F4F8] pt-2" data-testid={`dir-spec-${s.id}`}>
            <input value={s.label} onChange={(e) => edit(i, "label", e.target.value)} className="h-10 rounded-lg border border-[#E2E8F0] px-2 text-sm font-semibold" aria-label="Nom affiché" />
            <input value={s.synonyms.join(", ")} onChange={(e) => edit(i, "synonyms", list(e.target.value))} className="h-10 rounded-lg border border-[#E2E8F0] px-2 text-sm" placeholder="Synonymes, séparés par des virgules" data-testid={`dir-spec-syn-${s.id}`} />
            <input value={s.values.join(", ")} onChange={(e) => edit(i, "values", list(e.target.value))} className="h-10 rounded-lg border border-[#E2E8F0] px-2 text-sm" placeholder="Spécialités des fiches médecins" />
          </div>))}</div>
        <p className="text-xs text-[#5B6B7A] mt-2">Colonne 2 : mots tapés par les patients. Colonne 3 : spécialité principale telle qu&apos;écrite sur la fiche du médecin.</p>
      </section>
      <section className="bg-white rounded-2xl border border-[#E2E8F0] p-4">
        <h3 className="font-heading font-semibold text-[#0B3A5C] mb-3">Établissements</h3>
        {clinics.map((c) => (
          <div key={c.id} className="grid md:grid-cols-[1fr_160px_1fr_auto] gap-2 items-center border-t border-[#F1F4F8] py-2" data-testid={`dir-clinic-${c.id}`}>
            <span className="text-sm font-semibold text-[#0B3A5C]">{c.name}<span className="block text-xs font-normal text-[#5B6B7A]">{c.commune}</span></span>
            <select value={c.type || "cabinet"} onChange={(e) => saveClinic(c, { type: e.target.value })} className="h-10 rounded-lg border border-[#E2E8F0] px-2 text-sm" data-testid={`dir-clinic-type-${c.id}`}>{TYPES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
            <input defaultValue={(c.specialties || []).join(", ")} onBlur={(e) => saveClinic(c, { specialties: list(e.target.value) })} className="h-10 rounded-lg border border-[#E2E8F0] px-2 text-sm" placeholder="Spécialités (ex. generaliste, pediatre)" />
            <label className="flex items-center gap-2 text-xs whitespace-nowrap">Urgences 24 h/24<Switch checked={!!c.emergency_24h} onCheckedChange={(v) => saveClinic(c, { emergency_24h: v })} data-testid={`dir-clinic-er-${c.id}`} /></label>
          </div>))}
      </section>
    </div>
  );
};
