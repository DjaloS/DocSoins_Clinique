import { useState } from "react";
import api, { formatApiErrorDetail } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { PasswordInput } from "@/components/PasswordInput";
import { Label } from "@/components/ui/label";
import { PasswordChecklist } from "@/components/PasswordChecklist";
import { Lock, Loader2 } from "lucide-react";
import { toast } from "sonner";

export const SuperAdminPassword = () => {
  const [form, setForm] = useState({ current_password: "", new_password: "", confirm: "" });
  const [busy, setBusy] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    if (form.new_password !== form.confirm) { toast.error("Les mots de passe ne correspondent pas"); return; }
    setBusy(true);
    try {
      await api.post("/v1/admin/team/super-admin/password", { current_password: form.current_password, new_password: form.new_password });
      toast.success("Mot de passe administrateur mis à jour");
      setForm({ current_password: "", new_password: "", confirm: "" });
    } catch (err) { toast.error(formatApiErrorDetail(err.response?.data?.detail)); }
    finally { setBusy(false); }
  };

  return (
    <form onSubmit={submit} className="bg-white rounded-2xl border border-[#E2E8F0] p-5 space-y-3" data-testid="super-admin-password-form">
      <h3 className="font-heading font-semibold text-[#1A2E26] flex items-center gap-2"><Lock className="w-4 h-4 text-[#C92A2A]" />Mon mot de passe administrateur</h3>
      <div><Label>Mot de passe actuel</Label><PasswordInput required autoComplete="current-password" value={form.current_password} onChange={(e) => setForm({ ...form, current_password: e.target.value })} data-testid="sa-current-password-input" /></div>
      <div><Label>Nouveau mot de passe</Label><PasswordInput required autoComplete="new-password" value={form.new_password} onChange={(e) => setForm({ ...form, new_password: e.target.value })} data-testid="sa-new-password-input" /></div>
      <PasswordChecklist password={form.new_password} />
      <div><Label>Confirmer</Label><PasswordInput required autoComplete="new-password" value={form.confirm} onChange={(e) => setForm({ ...form, confirm: e.target.value })} data-testid="sa-confirm-password-input" /></div>
      <Button type="submit" disabled={busy} className="w-full sm:w-auto bg-[#1A2E26] hover:bg-[#00432A]" data-testid="sa-password-submit-btn">
        {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <Lock className="w-4 h-4" />}Modifier mon mot de passe
      </Button>
    </form>
  );
};
