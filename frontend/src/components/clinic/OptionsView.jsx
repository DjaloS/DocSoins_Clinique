import { useEffect, useState } from "react";
import { toast } from "sonner";
import api from "@/lib/api";
import { Switch } from "@/components/ui/switch";
import { errText, TIMEZONES } from "@/lib/clinic";
import { Btn, Card, ErrorText, Field, INPUT } from "@/components/clinic/ClinicUi";
import { ListsEditor } from "@/components/clinic/ListsEditor";
import { ThresholdsEditor } from "@/components/clinic/VitalsCard";

const InfoForm = ({ clinic, onSaved }) => {
  const [f, setF] = useState(clinic);
  const [err, setErr] = useState("");
  const save = async () => {
    setErr("");
    try { await api.put("/clinic/options", { name: f.name, address: f.address || "", city: f.city, phone: f.phone || "", timezone: f.timezone }); toast.success("Informations enregistrées"); onSaved(); }
    catch (e) { setErr(errText(e)); }
  };
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  return (
    <Card testId="clinic-info-form" className="space-y-3">
      <h2 className="font-heading text-lg font-bold text-[#0B3A5C]">Informations de la clinique</h2>
      <p className="text-[13px] text-[#5F7085]">Le nom et l&apos;adresse apparaissent en en-tête des documents.</p>
      <div className="grid sm:grid-cols-2 gap-3">
        <Field label="Nom"><input className={INPUT} value={f.name || ""} onChange={set("name")} data-testid="clinic-info-name" /></Field>
        <Field label="Téléphone"><input className={INPUT} value={f.phone || ""} onChange={set("phone")} data-testid="clinic-info-phone" /></Field>
        <Field label="Adresse"><input className={INPUT} value={f.address || ""} onChange={set("address")} data-testid="clinic-info-address" /></Field>
        <Field label="Ville"><input className={INPUT} value={f.city || ""} onChange={set("city")} data-testid="clinic-info-city" /></Field>
        <Field label="Fuseau horaire"><select className={INPUT} value={f.timezone} onChange={set("timezone")} data-testid="clinic-info-tz">{TIMEZONES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></Field>
      </div>
      <ErrorText testId="clinic-info-error">{err}</ErrorText>
      <Btn onClick={save} data-testid="clinic-info-save">Enregistrer</Btn>
    </Card>
  );
};

export const OptionsView = ({ onChanged }) => {
  const [d, setD] = useState(null);
  const [err, setErr] = useState("");
  const load = () => api.get("/clinic/options").then(({ data }) => setD(data)).catch((e) => setErr(errText(e)));
  useEffect(() => { load(); }, []);
  const toggle = async (k, v) => {
    setErr("");
    try { const { data } = await api.put("/clinic/options", { modules: { [k]: v } }); setD({ ...d, modules: data.modules }); toast.success("Module mis à jour"); onChanged(); }
    catch (e) { setErr(errText(e)); }
  };
  if (!d) return <ErrorText>{err}</ErrorText>;
  return (
    <div className="space-y-5" data-testid="clinic-options">
      <Card testId="clinic-modules">
        <h2 className="font-heading text-lg font-bold text-[#0B3A5C] mb-1">Modules</h2>
        <p className="text-[13px] text-[#5F7085] mb-2">Un module coupé masque ses menus pour cette clinique seulement.</p>
        {d.catalog.map((m) => (
          <div key={m.key} className="flex items-center justify-between gap-4 py-3 border-b border-[#EEF2F6] last:border-0">
            <div><p className="font-medium text-[#0B3A5C]">{m.label}</p>{m.locked && <p className="text-[12px] text-[#5F7085]">Pas encore disponible</p>}</div>
            <Switch checked={!!d.modules[m.key]} disabled={m.locked} onCheckedChange={(v) => toggle(m.key, v)} data-testid={`clinic-module-${m.key}`} />
          </div>))}
        <ErrorText testId="clinic-options-error">{err}</ErrorText>
      </Card>
      <InfoForm clinic={d.clinic} onSaved={() => { load(); onChanged(); }} />
      <ListsEditor />
      <ThresholdsEditor />
    </div>
  );
};
