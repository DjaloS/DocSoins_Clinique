import { useState } from "react";
import api, { formatApiErrorDetail } from "@/lib/api";
import { formatDateFr, titleName } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Search, Loader2, UserPlus, CalendarPlus } from "lucide-react";
import { toast } from "sonner";
import { NewPatientDialog } from "@/components/NewPatientDialog";
import { BirthDateField } from "@/components/BirthDateField";

const tab = (on) => `min-h-[44px] px-4 rounded-xl text-sm font-semibold ${on ? "bg-[#1F5FD1] text-white" : "bg-white text-[#0B3A5C] border border-[#E2E8F0]"}`;
const searchBtn = "bg-[#1F5FD1] hover:bg-[#184FB0] min-h-[44px]";

// Mes patients : nom, date ou téléphone, uniquement parmi les patients déjà suivis par le cabinet.
const MyPatients = ({ onPick }) => {
  const [q, setQ] = useState({ name: "", birth_date: "", phone: "" });
  const [results, setResults] = useState(null);
  const [loading, setLoading] = useState(false);
  const search = async (e) => {
    e.preventDefault(); setLoading(true);
    try { const { data } = await api.get("/patients/search", { params: q }); setResults(data.items); }
    catch (err) { toast.error(formatApiErrorDetail(err.response?.data?.detail)); } finally { setLoading(false); }
  };
  return (
    <>
      <form onSubmit={search} className="grid sm:grid-cols-2 gap-2 items-end min-w-0">
        <div><Label className="text-xs">Nom et prénom</Label><Input value={q.name} onChange={(e) => setQ({ ...q, name: e.target.value })} placeholder="Diallo Souleymane" data-testid="find-patient-name" /></div>
        <div><Label className="text-xs">Date de naissance</Label><BirthDateField value={q.birth_date} onChange={(v) => setQ((x) => ({ ...x, birth_date: v }))} testId="find-patient-birth" /></div>
        <div><Label className="text-xs">Téléphone</Label><Input value={q.phone} onChange={(e) => setQ({ ...q, phone: e.target.value })} placeholder="620 00 00 03" data-testid="find-patient-phone" /></div>
        <Button type="submit" disabled={loading} className={searchBtn} data-testid="find-patient-submit">{loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <><Search className="w-4 h-4 mr-1" />Rechercher</>}</Button>
      </form>
      {results && (
        <div className="mt-3 space-y-1.5" data-testid="find-patient-results">
          {results.length === 0 && <p className="text-sm text-[#5F7085]" data-testid="find-patient-empty">Aucun patient suivi par votre cabinet ne correspond. Nouveau patient ? Utilisez l&apos;onglet « Nouveau patient ».</p>}
          {results.map((p) => (
            <button key={p.id} type="button" onClick={() => { onPick(p); setResults(null); }} data-testid={`find-patient-result-${p.id}`}
              className="w-full text-left bg-white rounded-lg border border-[#E2E8F0] hover:border-[#1F5FD1] px-3 py-2 text-sm transition-colors">
              <span className="font-medium text-[#0B3A5C]">{titleName(p.name)}</span>
              <span className="text-xs text-[#5F7085] ml-2">{p.birth_date ? `Né(e) le ${formatDateFr(p.birth_date)}` : "Date de naissance non renseignée"} · {p.phone || "Téléphone non renseigné"}</span>
            </button>
          ))}
        </div>
      )}
    </>
  );
};

// Nouveau patient : téléphone ou e-mail EXACT, résultat réduit à « Prénom I. ».
const NewLookup = ({ onPick, onCreate }) => {
  const [value, setValue] = useState("");
  const [result, setResult] = useState(undefined);
  const [loading, setLoading] = useState(false);
  const search = async (e) => {
    e.preventDefault(); setLoading(true);
    const params = value.includes("@") ? { email: value.trim() } : { phone: value };
    try { const { data } = await api.get("/patients/lookup", { params }); setResult(data.patient); }
    catch (err) { toast.error(formatApiErrorDetail(err.response?.data?.detail)); setResult(undefined); } finally { setLoading(false); }
  };
  return (
    <>
      <form onSubmit={search} className="flex flex-col sm:flex-row gap-2 sm:items-end">
        <div className="flex-1"><Label className="text-xs">Téléphone complet ou e-mail exact</Label>
          <Input value={value} onChange={(e) => { setValue(e.target.value); setResult(undefined); }} placeholder="620 00 00 03 ou nom@exemple.com" data-testid="lookup-input" /></div>
        <Button type="submit" disabled={loading || value.trim().length < 6} className={searchBtn} data-testid="lookup-submit">{loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <><Search className="w-4 h-4 mr-1" />Rechercher</>}</Button>
      </form>
      {result && (
        <div className="mt-3 flex flex-wrap items-center justify-between gap-2 bg-white rounded-lg border border-[#E2E8F0] px-3 py-2" data-testid="lookup-result">
          <span className="font-medium text-[#0B3A5C]" data-testid="lookup-result-name">{result.name}</span>
          <Button type="button" onClick={() => onPick(result)} className={searchBtn} data-testid="lookup-book"><CalendarPlus className="w-4 h-4 mr-1" />Prendre rendez-vous</Button>
        </div>
      )}
      {result === null && (
        <div className="mt-3 flex flex-wrap items-center gap-2" data-testid="lookup-empty">
          <p className="text-sm text-[#5F7085]">Aucun patient avec ce numéro ou cet e-mail exact.</p>
          {onCreate && <Button type="button" variant="outline" onClick={onCreate} className="border-[#1F5FD1] text-[#1F5FD1] min-h-[44px]" data-testid="lookup-create"><UserPlus className="w-4 h-4 mr-1" />Créer un nouveau patient</Button>}
        </div>
      )}
      <p className="text-xs text-[#5F7085] mt-2">Recherche exacte uniquement, limitée à 20 par heure et enregistrée dans le journal d&apos;activité.</p>
    </>
  );
};

export const FindPatient = ({ onSelect, allowCreate = false, onCreate }) => {
  const [mode, setMode] = useState("mine");
  const [creating, setCreating] = useState(false);
  const pick = (p) => { onSelect(p); toast.success(`Patient sélectionné : ${p.masked ? p.name : titleName(p.name)}`); };
  const create = onCreate || (allowCreate ? () => setCreating(true) : null);
  return (
    <div className="bg-[#F4F6F8] rounded-xl p-3 mb-4" data-testid="find-patient">
      <div className="flex flex-wrap gap-2 mb-3">
        <button type="button" className={tab(mode === "mine")} onClick={() => setMode("mine")} data-testid="find-mode-mine">Mes patients</button>
        <button type="button" className={tab(mode === "new")} onClick={() => setMode("new")} data-testid="find-mode-new">Nouveau patient</button>
      </div>
      {mode === "mine" ? <MyPatients onPick={pick} /> : <NewLookup onPick={pick} onCreate={create} />}
      {allowCreate && !onCreate && <NewPatientDialog open={creating} onOpenChange={setCreating} onCreated={pick} />}
    </div>
  );
};
