import { useCallback, useEffect, useState } from "react";
import api, { formatApiErrorDetail } from "@/lib/api";
import { formatDateFr } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { UserPlus, ShieldOff, Copy, KeyRound, Loader2, Crown } from "lucide-react";
import { SuperAdminPassword } from "@/components/SuperAdminPassword";
import { toast } from "sonner";

export const TeamManagement = () => {
  const [items, setItems] = useState([]);
  const load = useCallback(() => api.get("/v1/admin/team").then(({ data }) => setItems(data.items)), []);
  useEffect(() => { load(); }, [load]);

  return (
    <div className="space-y-6" data-testid="team-management">
      <div className="grid lg:grid-cols-2 gap-6">
        <AddMemberForm onAdded={load} />
        <SuperAdminPassword />
      </div>
      <TeamTable items={items} onChanged={load} />
    </div>
  );
};

function AddMemberForm({ onAdded }) {
  const [form, setForm] = useState({ first_name: "", last_name: "", email: "" });
  const [busy, setBusy] = useState(false);
  const [created, setCreated] = useState(null);

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      const { data } = await api.post("/v1/admin/team", form);
      setCreated(data);
      setForm({ first_name: "", last_name: "", email: "" });
      onAdded();
    } catch (err) { toast.error(formatApiErrorDetail(err.response?.data?.detail)); }
    finally { setBusy(false); }
  };

  return (
    <form onSubmit={submit} className="bg-white rounded-2xl border border-[#E2E8F0] p-5 space-y-3" data-testid="team-add-form">
      <h3 className="font-heading font-semibold text-[#0B3A5C] flex items-center gap-2"><UserPlus className="w-4 h-4 text-[#1F5FD1]" />Ajouter un membre</h3>
      <div className="grid sm:grid-cols-2 gap-3">
        <div><Label>Nom</Label><Input required value={form.last_name} onChange={(e) => setForm({ ...form, last_name: e.target.value })} data-testid="team-last-name-input" /></div>
        <div><Label>Prénom</Label><Input required value={form.first_name} onChange={(e) => setForm({ ...form, first_name: e.target.value })} data-testid="team-first-name-input" /></div>
      </div>
      <div><Label>E-mail</Label><Input required type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} data-testid="team-email-input" /></div>
      <Button type="submit" disabled={busy} className="w-full sm:w-auto bg-[#1F5FD1] hover:bg-[#174BB0]" data-testid="team-add-submit-btn">
        {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <UserPlus className="w-4 h-4" />}Créer le compte
      </Button>
      <TempPasswordDialog member={created} onClose={() => setCreated(null)} />
    </form>
  );
}

function TempPasswordDialog({ member, onClose }) {
  const copy = () => { navigator.clipboard?.writeText(member.temporary_password); toast.success("Mot de passe copié"); };
  return (
    <Dialog open={!!member} onOpenChange={(o) => !o && onClose()}>
      <DialogContent data-testid="team-temp-password-dialog">
        <DialogHeader>
          <DialogTitle>Compte créé</DialogTitle>
          <DialogDescription>Transmettez ces identifiants à {member?.first_name} de manière sécurisée. Ce mot de passe temporaire ne sera plus jamais affiché.</DialogDescription>
        </DialogHeader>
        <div className="rounded-xl bg-[#F4F6F8] border border-[#E2E8F0] p-4 space-y-2 text-sm">
          <div><span className="text-[#5B6B7A]">E-mail : </span><span className="font-medium" data-testid="team-temp-email">{member?.email}</span></div>
          <div className="flex items-center gap-2 flex-wrap">
            <span className="text-[#5B6B7A]">Mot de passe : </span>
            <code className="font-mono-num font-bold text-[#0B3A5C] bg-white px-2 py-1 rounded border" data-testid="team-temp-password">{member?.temporary_password}</code>
            <Button type="button" variant="outline" size="icon" onClick={copy} aria-label="Copier" data-testid="team-copy-password-btn"><Copy /></Button>
          </div>
        </div>
        <DialogFooter><Button onClick={onClose} className="bg-[#1F5FD1] hover:bg-[#174BB0]" data-testid="team-temp-close-btn">J'ai noté le mot de passe</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function TeamTable({ items, onChanged }) {
  const [target, setTarget] = useState(null);
  return (
    <div className="bg-white rounded-2xl border border-[#E2E8F0] p-5" data-testid="team-table">
      <h3 className="font-heading font-semibold text-[#0B3A5C] mb-3">Équipe administrative</h3>
      <div className="overflow-x-auto">
        <Table className="min-w-[640px]">
          <TableHeader><TableRow>
            <TableHead>Nom</TableHead><TableHead>E-mail</TableHead><TableHead>Rôle</TableHead>
            <TableHead>Statut</TableHead><TableHead className="text-right">Action</TableHead>
          </TableRow></TableHeader>
          <TableBody>
            {items.map((m) => (
              <TableRow key={m.id} data-testid={`team-row-${m.id}`}>
                <TableCell className="font-medium">{m.last_name} {m.first_name}</TableCell>
                <TableCell className="text-xs">{m.email}</TableCell>
                <TableCell>{m.role === "SUPER_ADMIN"
                  ? <Badge className="bg-[#FEF7E6] text-[#9A6D00] hover:bg-[#FEF7E6]"><Crown className="w-3 h-3 mr-1" />Administrateur principal</Badge>
                  : <Badge variant="outline">Membre de l'équipe admin</Badge>}</TableCell>
                <TableCell data-testid={`team-status-${m.id}`}>{m.is_active
                  ? <Badge className="bg-[#E8EEF9] text-[#1F5FD1] hover:bg-[#E8EEF9]">Actif</Badge>
                  : <Badge className="bg-[#FDE8E8] text-[#C92A2A] hover:bg-[#FDE8E8]">Révoqué{m.revoked_at ? ` · ${formatDateFr(m.revoked_at.slice(0, 10))}` : ""}</Badge>}</TableCell>
                <TableCell className="text-right">
                  {m.is_active && m.role !== "SUPER_ADMIN" && (
                    <Button className="h-12 min-w-[48px] bg-[#C92A2A] hover:bg-[#a52020]" onClick={() => setTarget(m)} data-testid={`team-revoke-btn-${m.id}`}>
                      <ShieldOff className="w-4 h-4" />Révoquer l'accès
                    </Button>
                  )}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      <RevokeDialog member={target} onClose={() => setTarget(null)} onDone={() => { setTarget(null); onChanged(); }} />
    </div>
  );
}

function RevokeDialog({ member, onClose, onDone }) {
  const [busy, setBusy] = useState(false);
  const confirm = async () => {
    setBusy(true);
    try {
      await api.patch(`/v1/admin/team/${member.id}/status`, { is_active: false });
      toast.success(`Accès de ${member.first_name} révoqué`);
      onDone();
    } catch (err) { toast.error(formatApiErrorDetail(err.response?.data?.detail)); }
    finally { setBusy(false); }
  };
  return (
    <Dialog open={!!member} onOpenChange={(o) => !o && onClose()}>
      <DialogContent data-testid="team-revoke-dialog">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2 text-[#C92A2A]"><KeyRound className="w-5 h-5" />Révoquer l'accès ?</DialogTitle>
          <DialogDescription>
            {member?.first_name} {member?.last_name} ({member?.email}) sera immédiatement déconnecté(e) et ne pourra plus se connecter. Cette action est définitive.
          </DialogDescription>
        </DialogHeader>
        <DialogFooter className="gap-2">
          <Button variant="outline" className="h-12 sm:h-10" onClick={onClose} data-testid="team-revoke-cancel-btn">Annuler</Button>
          <Button className="h-12 sm:h-10 bg-[#C92A2A] hover:bg-[#a52020]" disabled={busy} onClick={confirm} data-testid="team-revoke-confirm-btn">
            {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <ShieldOff className="w-4 h-4" />}Confirmer la révocation
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
