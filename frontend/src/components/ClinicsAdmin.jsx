import { useEffect, useState } from "react";
import api, { formatApiErrorDetail } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Building2, Plus, Pencil, MapPin, Phone } from "lucide-react";
import { toast } from "sonner";
import { titleName } from "@/lib/format";
import { ClinicDialog } from "@/components/ClinicDialog";

const NONE = "none";

const ClinicSelect = ({ clinics, value, onChange, testId }) => (
  <Select value={value || NONE} onValueChange={(v) => onChange(v === NONE ? null : v)}>
    <SelectTrigger className="w-60" data-testid={testId}><SelectValue /></SelectTrigger>
    <SelectContent>
      <SelectItem value={NONE}>Aucun cabinet</SelectItem>
      {clinics.map((c) => <SelectItem key={c.id} value={c.id}>{c.name}</SelectItem>)}
    </SelectContent>
  </Select>
);

export const ClinicsAdmin = ({ doctors, setDoctors }) => {
  const [clinics, setClinics] = useState([]);
  const [secretaries, setSecretaries] = useState([]);
  const [editing, setEditing] = useState(null);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    api.get("/admin/clinics").then(({ data }) => setClinics(data.items));
    api.get("/admin/secretaries").then(({ data }) => setSecretaries(data.items));
  }, []);

  const onSaved = (c) => { setClinics((l) => (l.some((x) => x.id === c.id) ? l.map((x) => (x.id === c.id ? c : x)) : [...l, c])); toast.success("Cabinet enregistré"); };

  const patchDoctor = async (id, body) => {
    try {
      const { data } = await api.patch(`/admin/doctors/${id}`, body);
      setDoctors(doctors.map((d) => (d.id === id ? data : d)));
      toast.success("Médecin mis à jour");
    } catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
  };

  const patchSecretary = async (id, clinic_id) => {
    try {
      await api.patch(`/admin/secretaries/${id}`, { clinic_id });
      setSecretaries(secretaries.map((s) => (s.id === id ? { ...s, clinic_id } : s)));
      toast.success("Secrétaire rattachée");
    } catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
  };

  return (
    <div className="space-y-6" data-testid="clinics-admin">
      <div className="flex items-center justify-between">
        <h3 className="font-heading font-semibold text-[#0B3A5C]">Cabinets & structures</h3>
        <Button onClick={() => { setEditing(null); setOpen(true); }} className="bg-[#1F5FD1] hover:bg-[#174BB0]" data-testid="new-clinic-btn"><Plus className="w-4 h-4 mr-1" />Nouveau cabinet</Button>
      </div>
      <div className="grid md:grid-cols-2 gap-4" data-testid="clinics-list">
        {clinics.length === 0 && <p className="text-sm text-[#5B6B7A]">Aucun cabinet enregistré.</p>}
        {clinics.map((c) => (
          <div key={c.id} className="bg-white rounded-2xl border border-[#E2E8F0] p-4" data-testid={`clinic-card-${c.id}`}>
            <div className="flex items-start justify-between gap-2">
              <div className="flex items-center gap-2 font-medium text-[#0B3A5C]"><Building2 className="w-4 h-4 text-[#1F5FD1]" />{c.name}</div>
              <Button variant="ghost" size="sm" onClick={() => { setEditing(c); setOpen(true); }} data-testid={`edit-clinic-${c.id}`}><Pencil className="w-4 h-4" /></Button>
            </div>
            <p className="text-xs text-[#5B6B7A] mt-1 flex items-center gap-1"><MapPin className="w-3 h-3" />{[c.quartier, c.commune, c.ville].filter(Boolean).join(", ") || "Adresse non renseignée"}</p>
            <p className="text-xs text-[#5B6B7A] flex items-center gap-1"><Phone className="w-3 h-3" />{c.phone || "Téléphone non renseigné"} {c.email && `· ${c.email}`}</p>
            <p className="text-xs text-[#5B6B7A]">Agrément : {c.approval_number || <span className="text-[#C92A2A]">non renseigné</span>}</p>
            <p className="text-xs text-[#1F5FD1] mt-1">{doctors.filter((d) => d.clinic_id === c.id).length} médecin(s) · {secretaries.filter((s) => s.clinic_id === c.id).length} secrétaire(s)</p>
          </div>
        ))}
      </div>

      <div className="bg-white rounded-2xl border border-[#E2E8F0] divide-y divide-[#E2E8F0]" data-testid="clinic-doctors-list">
        <h4 className="font-semibold text-[#0B3A5C] p-4">Médecins</h4>
        {doctors.map((d) => (
          <div key={d.id} className="p-4 flex items-center justify-between flex-wrap gap-3">
            <div><div className="font-medium text-[#0B3A5C]">{titleName(d.name)}</div><div className="text-xs text-[#5B6B7A]">{d.specialty}</div></div>
            <div className="flex items-center gap-2 flex-wrap">
              <Input className="w-44" placeholder="N° ONMG" defaultValue={d.onmg_number || ""} data-testid={`doctor-onmg-${d.id}`}
                onBlur={(e) => e.target.value !== (d.onmg_number || "") && patchDoctor(d.id, { onmg_number: e.target.value })} />
              <ClinicSelect clinics={clinics} value={d.clinic_id} onChange={(v) => patchDoctor(d.id, { clinic_id: v })} testId={`doctor-clinic-${d.id}`} />
            </div>
          </div>
        ))}
      </div>

      <div className="bg-white rounded-2xl border border-[#E2E8F0] divide-y divide-[#E2E8F0]" data-testid="clinic-secretaries-list">
        <h4 className="font-semibold text-[#0B3A5C] p-4">Secrétaires</h4>
        {secretaries.length === 0 && <p className="text-sm text-[#5B6B7A] p-4">Aucun compte secrétaire.</p>}
        {secretaries.map((s) => (
          <div key={s.id} className="p-4 flex items-center justify-between flex-wrap gap-3">
            <div><div className="font-medium text-[#0B3A5C]">{titleName(s.name)}</div><div className="text-xs text-[#5B6B7A]">{s.email}</div></div>
            <ClinicSelect clinics={clinics} value={s.clinic_id} onChange={(v) => patchSecretary(s.id, v)} testId={`secretary-clinic-${s.id}`} />
          </div>
        ))}
      </div>
      <ClinicDialog clinic={editing} open={open} onOpenChange={setOpen} onSaved={onSaved} />
    </div>
  );
};
