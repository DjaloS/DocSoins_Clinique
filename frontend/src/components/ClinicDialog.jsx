import { useEffect, useState } from "react";
import api, { formatApiErrorDetail } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { Loader2 } from "lucide-react";

const EMPTY = { name: "", quartier: "", commune: "", ville: "Conakry", phone: "", email: "", approval_number: "" };
const FIELDS = [
  ["name", "Nom de la structure", "Clinique Mère et Enfant de Ratoma"],
  ["quartier", "Quartier", "Kipé"], ["commune", "Commune", "Ratoma"], ["ville", "Ville", "Conakry"],
  ["phone", "Téléphone du secrétariat", "+224 6XX XX XX XX"], ["email", "Email du cabinet", "contact@..."],
  ["approval_number", "N° d'agrément (Ministère de la Santé)", ""],
];

export const ClinicDialog = ({ clinic, open, onOpenChange, onSaved }) => {
  const [form, setForm] = useState(EMPTY);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => { if (open) { setForm(clinic ? { ...EMPTY, ...clinic } : EMPTY); setError(""); } }, [open, clinic]);

  const submit = async (e) => {
    e.preventDefault();
    setLoading(true); setError("");
    const body = Object.fromEntries(Object.keys(EMPTY).map((k) => [k, form[k] || ""]));
    try {
      const { data } = clinic ? await api.patch(`/admin/clinics/${clinic.id}`, body) : await api.post("/admin/clinics", body);
      onSaved(data); onOpenChange(false);
    } catch (err) { setError(formatApiErrorDetail(err.response?.data?.detail)); }
    finally { setLoading(false); }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent data-testid="clinic-dialog">
        <DialogHeader>
          <DialogTitle>{clinic ? "Modifier le cabinet" : "Nouveau cabinet"}</DialogTitle>
          <DialogDescription>Ces informations figurent en en-tête des ordonnances.</DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} className="grid grid-cols-2 gap-3">
          {FIELDS.map(([k, label, ph]) => (
            <div key={k} className={["name", "approval_number", "email"].includes(k) ? "col-span-2" : ""}>
              <Label>{label}</Label>
              <Input value={form[k]} placeholder={ph} required={k === "name"} onChange={(e) => setForm({ ...form, [k]: e.target.value })} data-testid={`clinic-${k}-input`} />
            </div>
          ))}
          {error && <p className="col-span-2 text-sm text-[#C92A2A]" data-testid="clinic-error">{error}</p>}
          <Button type="submit" disabled={loading} className="col-span-2 bg-[#0A6E4F] hover:bg-[#00432A]" data-testid="clinic-save-btn">
            {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : "Enregistrer"}
          </Button>
        </form>
      </DialogContent>
    </Dialog>
  );
};
