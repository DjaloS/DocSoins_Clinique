import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

export const uniquePatients = (appts) => {
  const map = new Map();
  appts.forEach((a) => { if (a.patient_id && !map.has(a.patient_id)) map.set(a.patient_id, a.patient_name); });
  return [...map.entries()].map(([id, name]) => ({ id, name }));
};

export const PatientPicker = ({ patients, value, onChange, testId }) => (
  <Select value={value || undefined} onValueChange={(id) => onChange(patients.find((p) => p.id === id))}>
    <SelectTrigger className="h-11" data-testid={testId}>
      <SelectValue placeholder={patients.length ? "Choisir un patient" : "Aucun patient dans l'agenda"} />
    </SelectTrigger>
    <SelectContent>
      {patients.map((p) => (
        <SelectItem key={p.id} value={p.id} data-testid={`${testId}-option-${p.id}`}>{p.name}</SelectItem>
      ))}
    </SelectContent>
  </Select>
);
