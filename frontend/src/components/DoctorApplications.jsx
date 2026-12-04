import { useCallback, useEffect, useState } from "react";
import api, { formatApiErrorDetail } from "@/lib/api";
import { formatDateFr } from "@/lib/format";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Input } from "@/components/ui/input";
import { FileSearch, CheckCircle2, X, Loader2 } from "lucide-react";
import { toast } from "sonner";

export const DoctorApplications = () => {
  const [items, setItems] = useState([]);
  const [reasons, setReasons] = useState({});
  const [busy, setBusy] = useState(null);
  const load = useCallback(() => api.get("/admin/doctor-applications").then(({ data }) => setItems(data.items)), []);
  useEffect(() => { load(); }, [load]);

  const viewFile = async (fileId) => {
    try {
      const { data } = await api.get(`/pro/files/${fileId}`, { responseType: "blob" });
      window.open(URL.createObjectURL(data), "_blank");
    } catch { toast.error("Justificatif indisponible"); }
  };

  const run = async (d, call, okMsg) => {
    setBusy(d.id);
    try {
      const { data } = await call();
      toast.success(`${d.name} : ${okMsg}${data.email_sent ? ". E-mail envoyé." : ""}`);
      await load();
    } catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
    finally { setBusy(null); }
  };
  const approve = (d) => run(d, () => api.post(`/v1/admin/doctors/${d.id}/approve`), "profil activé et visible dans l'annuaire");
  const reject = (d) => run(d, () => api.post(`/admin/doctors/${d.id}/verify`, { approve: false, reason: reasons[d.id] || "" }), "inscription refusée");

  return (
    <div className="bg-white rounded-2xl border border-[#E2E8F0]" data-testid="doctor-applications">
      <p className="p-4 text-sm text-[#5B6B7A]">Médecins en attente de vérification. Vérifiez chaque n° d'Ordre auprès de l'ONMG avant de valider.</p>
      {items.length === 0 ? <p className="px-4 pb-4 text-sm text-[#5B6B7A]" data-testid="no-applications">Aucune inscription en attente.</p> : (
        <div className="overflow-x-auto">
          <Table>
            <TableHeader><TableRow><TableHead>Médecin</TableHead><TableHead>Numéro d'inscription à l'Ordre</TableHead><TableHead>Justificatif</TableHead><TableHead>Action</TableHead></TableRow></TableHeader>
            <TableBody>
              {items.map((d) => (
                <TableRow key={d.id} data-testid={`application-${d.id}`}>
                  <TableCell>
                    <div className="font-medium text-[#0B3A5C]">{d.name}</div>
                    <div className="text-xs text-[#5B6B7A]">{d.specialty} · {d.clinic?.name} ({d.clinic?.commune})</div>
                    <div className="text-xs text-[#5B6B7A]">{d.email} · {d.phone} · le {formatDateFr(d.created_at)}</div>
                  </TableCell>
                  <TableCell className="font-mono-num font-semibold" data-testid={`application-onmg-${d.id}`}>{d.onmg_number}</TableCell>
                  <TableCell>
                    <Button size="sm" variant="link" className="px-0 text-[#1F5FD1]" onClick={() => viewFile(d.license_file_id)} data-testid={`view-license-${d.id}`}><FileSearch className="w-4 h-4 mr-1" />Voir le justificatif</Button>
                  </TableCell>
                  <TableCell>
                    <div className="flex flex-col gap-2 min-w-[240px]">
                      <Button size="sm" className="bg-[#1F5FD1] hover:bg-[#174BB0]" disabled={busy === d.id} onClick={() => approve(d)} data-testid={`approve-doctor-${d.id}`}>
                        {busy === d.id ? <Loader2 className="w-4 h-4 animate-spin" /> : <><CheckCircle2 className="w-4 h-4 mr-1" />Valider &amp; Activer le profil</>}
                      </Button>
                      <div className="flex gap-1">
                        <Input className="h-8 text-xs" placeholder="Motif du refus" value={reasons[d.id] || ""} onChange={(e) => setReasons({ ...reasons, [d.id]: e.target.value })} data-testid={`reject-reason-${d.id}`} />
                        <Button size="sm" variant="outline" className="h-8 text-[#C92A2A] border-[#C92A2A]" disabled={busy === d.id} onClick={() => reject(d)} data-testid={`reject-doctor-${d.id}`}><X className="w-4 h-4" />Refuser</Button>
                      </div>
                    </div>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
    </div>
  );
};
