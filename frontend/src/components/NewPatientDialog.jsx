import { useState } from "react";
import api, { formatApiErrorDetail } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Loader2, CalendarPlus } from "lucide-react";
import { BirthDateField } from "@/components/BirthDateField";

const EMPTY = { first_name: "", last_name: "", birth_date: "", phone: "", email: "", sex: null };

export const NewPatientDialog = ({ open, onOpenChange, onCreated }) => {
  const [form, setForm] = useState(EMPTY);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [existing, setExisting] = useState(null);
  const upd = (k) => (e) => { setExisting(null); setForm({ ...form, [k]: e.target.value }); };
  const close = (o) => { if (!o) { setExisting(null); setError(""); } onOpenChange(o); };
  const bookExisting = () => { const p = existing; setForm(EMPTY); close(false); onCreated(p); };

  const submit = async (e) => {
    e.preventDefault();
    setError(""); setExisting(null); setLoading(true);
    try {
      const { data } = await api.post("/patients", { ...form, email: form.email || null });
      setForm(EMPTY); onOpenChange(false); onCreated(data);
    } catch (err) {
      const d = err.response?.data?.detail;
      if (d?.code === "PATIENT_EXISTS") setExisting(d.patient); else setError(formatApiErrorDetail(d));
    }
    finally { setLoading(false); }
  };

  return (
    <Dialog open={open} onOpenChange={close}>
      <DialogContent data-testid="new-patient-dialog">
        <DialogHeader><DialogTitle>Nouvelle fiche patient</DialogTitle></DialogHeader>
        <form onSubmit={submit} className="space-y-3">
          <div className="grid grid-cols-2 gap-2">
            <div><Label>Prénom</Label><Input value={form.first_name} onChange={upd("first_name")} required data-testid="new-patient-first-name" /></div>
            <div><Label>Nom</Label><Input value={form.last_name} onChange={upd("last_name")} required data-testid="new-patient-last-name" /></div>
          </div>
          <div><Label>Sexe</Label><div className="flex gap-2 mt-1">{[["F", "Femme"], ["M", "Homme"]].map(([v, l]) => (
            <button key={v} type="button" onClick={() => setForm({ ...form, sex: v })} className={`flex-1 min-h-[44px] rounded-xl border text-sm font-medium ${form.sex === v ? "bg-[#1F5FD1] text-white border-[#1F5FD1]" : "border-[#E2E8F0] text-[#0B3A5C]"}`} data-testid={`new-patient-sex-${v}`}>{l}</button>))}</div></div>
          <div><Label>Date de naissance</Label><BirthDateField value={form.birth_date} onChange={(v) => setForm((f) => ({ ...f, birth_date: v }))} approx={!!form.birth_date_approx} onApprox={(a) => setForm((f) => ({ ...f, birth_date_approx: a }))} testId="new-patient-birth" /></div>
          <div><Label>Téléphone</Label><Input value={form.phone} onChange={upd("phone")} placeholder="+224 6XX XX XX XX" required data-testid="new-patient-phone" /></div>
          <div><Label>E-mail (facultatif)</Label><Input type="email" value={form.email} onChange={upd("email")} data-testid="new-patient-email" /></div>
          {error && <p className="text-sm text-[#C92A2A]" data-testid="new-patient-error">{error}</p>}
          {existing && (
            <div className="rounded-xl border border-[#1F5FD1]/30 bg-[#EEF3FC] p-3 space-y-2" data-testid="new-patient-existing">
              <p className="text-sm text-[#0B3A5C]">Ce patient a déjà une fiche DocSoins avec ce téléphone ou cet e-mail : <b data-testid="new-patient-existing-name">{existing.name}</b>{existing.name.endsWith(".") ? "" : "."} Pas besoin de créer une fiche en double.</p>
              <Button type="button" onClick={bookExisting} className="w-full bg-[#1F5FD1] hover:bg-[#184FB0] min-h-[44px]" data-testid="new-patient-existing-book"><CalendarPlus className="w-4 h-4 mr-1" />Prendre rendez-vous</Button>
            </div>
          )}
          {!existing && <Button type="submit" disabled={loading || !form.birth_date} className="w-full bg-[#1F5FD1] hover:bg-[#184FB0]" data-testid="new-patient-submit">
            {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : "Créer la fiche"}
          </Button>}
        </form>
      </DialogContent>
    </Dialog>
  );
};
