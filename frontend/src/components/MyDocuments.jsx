import { useEffect, useState } from "react";
import api, { formatApiErrorDetail } from "@/lib/api";
import { putSecure, getSecure } from "@/lib/offlineQueue";
import { formatDateFr, titleName } from "@/lib/format";
import { downloadPrescriptionPDF } from "@/lib/prescriptionPdf";
import { downloadReportPDF } from "@/lib/reportPdf";
import { receiptPdf } from "@/components/PatientReceipts";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { Pill, Download, Loader2, MoreHorizontal, ChevronDown, QrCode, FileText } from "lucide-react";
import { EmptyState } from "@/components/EmptyState";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";

const PAGE = 10;

export const downloadDeliveredDoc = async (type, data) => (type === "rx" ? downloadPrescriptionPDF(data) : type === "receipt" ? receiptPdf(data) : downloadReportPDF(data));

// Documents envoyés par le cabinet (ordonnance, compte rendu, reçu, certificat), toujours dernière version.
const Received = ({ onCount }) => {
  const [items, setItems] = useState([]);
  const [busy, setBusy] = useState(null);
  useEffect(() => { api.get("/deliveries/mine").then(({ data }) => { const l = data.items.filter((x) => x.type !== "rx"); setItems(l); onCount?.(l.length); }).catch(() => onCount?.(0)); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const dl = async (it) => {
    setBusy(it.id);
    try { const { data } = await api.get(`/deliveries/doc/${it.type}/${it.ref_id}`); await downloadDeliveredDoc(it.type, data.data); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
    finally { setBusy(null); }
  };
  if (!items.length) return null;
  return (
    <div className="bg-white rounded-2xl border border-[#E2E8F0] mb-4 divide-y divide-[#EEF1F5]" data-testid="received-documents">
      <p className="px-4 py-3 font-heading font-semibold text-[#0B3A5C]">Documents reçus de vos médecins</p>
      {items.map((it) => (
        <div key={it.id} className="flex items-center gap-3 px-4 py-3" data-testid={`received-${it.type}-${it.ref_id}`}>
          <span className="flex-1 min-w-0"><b className="text-[#0B3A5C]">{it.label}</b><span className="block text-xs text-[#5B6B7A]">{titleName(it.doctor_name)} · envoyé le {formatDateFr(it.sent_at)}</span></span>
          <Button variant="outline" onClick={() => dl(it)} disabled={busy === it.id} className="min-h-[44px]" data-testid={`received-download-${it.ref_id}`}>{busy === it.id ? <Loader2 className="w-4 h-4 animate-spin" /> : <><Download className="w-4 h-4 mr-1" />PDF</>}</Button>
        </div>))}
    </div>
  );
};

// « Mes documents » : tableau paginé de 10 en 10, menu (...) pour télécharger le PDF.
export const MyDocuments = () => {
  const navigate = useNavigate();
  const [items, setItems] = useState(null);
  const [recv, setRecv] = useState(null);
  const [hasMore, setHasMore] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [downloading, setDownloading] = useState(null);

  const fetchPage = async (skip) => {
    try {
      const { data } = await api.get("/prescriptions/mine", { params: { skip, limit: PAGE } });
      if (!skip) putSecure("rx:mine", data);
      setHasMore(data.has_more);
      return data.items;
    } catch (e) {
      const c = !skip && (await getSecure("rx:mine"));
      if (!c) throw e;
      return c.items;
    }
  };
  useEffect(() => { fetchPage(0).then(setItems).catch(() => setItems([])); }, []);

  const more = async () => {
    setLoadingMore(true);
    try { const next = await fetchPage(items.length); setItems((p) => [...p, ...next]); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
    finally { setLoadingMore(false); }
  };

  const download = async (id) => {
    setDownloading(id);
    try {
      let data = await getSecure(`rx:doc:${id}`);
      if (!data || navigator.onLine) {
        try { ({ data } = await api.get(`/prescriptions/${id}/document`)); putSecure(`rx:doc:${id}`, data); }
        catch (e) { if (!data) throw e; }
      }
      await downloadPrescriptionPDF(data);
    } catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
    finally { setDownloading(null); }
  };

  if (items === null) return <div className="h-40 rounded-2xl bg-[#EEF3F0] animate-pulse" data-testid="documents-loading" />;
  if (items.length === 0 && recv === 0) return <EmptyState icon={FileText} title="Pas encore de document" testId="documents-empty-state"
    text="Après votre consultation, vos ordonnances, comptes rendus et reçus arrivent ici. Ils restent lisibles même sans réseau." />;

  return (
    <>
    <Received onCount={setRecv} />
    <div className="bg-white rounded-2xl border border-[#E2E8F0]" data-testid="my-prescriptions-list">
      {items.length === 0 ? <p className="text-[#5F7085] p-6" data-testid="documents-empty">Vos ordonnances apparaîtront ici après votre consultation.</p> : (
        <div className="overflow-x-auto">
          <Table className="sm:min-w-[680px]">
            <TableHeader>
              <TableRow><TableHead>Nom du document</TableHead><TableHead>Créé le</TableHead><TableHead className="hidden sm:table-cell">Créé par</TableHead><TableHead className="hidden sm:table-cell">Patient concerné</TableHead><TableHead className="text-right">Actions</TableHead></TableRow>
            </TableHeader>
            <TableBody>
              {items.map((p) => (
                <TableRow key={p.id} data-testid={`document-row-${p.id}`}>
                  <TableCell className="py-4"><div className="flex items-center gap-3 font-medium text-[#1A2E26]"><span className="w-9 h-9 rounded-lg bg-[#E6F4EE] hidden sm:flex items-center justify-center shrink-0"><Pill className="w-4 h-4 text-[#0A6E4F]" /></span>Ordonnance de médicaments</div></TableCell>
                  <TableCell className="whitespace-nowrap">{formatDateFr(p.created_at)}</TableCell>
                  <TableCell className="whitespace-nowrap hidden sm:table-cell">{titleName(p.doctor_name)}</TableCell>
                  <TableCell className="whitespace-nowrap hidden sm:table-cell">{titleName(p.patient_name)}</TableCell>
                  <TableCell className="text-right">
                    <DropdownMenu>
                      <DropdownMenuTrigger asChild>
                        <Button variant="ghost" className="w-12 h-12 sm:h-12 p-0" aria-label="Actions" data-testid={`document-actions-${p.id}`}>
                          {downloading === p.id ? <Loader2 className="w-5 h-5 animate-spin" /> : <MoreHorizontal className="w-5 h-5" />}
                        </Button>
                      </DropdownMenuTrigger>
                      <DropdownMenuContent align="end" className="min-w-[220px]">
                        <DropdownMenuItem className="min-h-[48px] cursor-pointer" onSelect={() => navigate(`/patient?tab=documents&rx=${p.id}`)} data-testid={`view-prescription-${p.id}`}>
                          <QrCode className="w-4 h-4 mr-2 text-[#1F5FD1]" />Voir · QR pharmacie
                        </DropdownMenuItem>
                        <DropdownMenuItem className="min-h-[48px] cursor-pointer" onSelect={() => download(p.id)} data-testid={`download-prescription-${p.id}`}>
                          <Download className="w-4 h-4 mr-2 text-[#0A6E4F]" />Télécharger l'ordonnance (PDF)
                        </DropdownMenuItem>
                      </DropdownMenuContent>
                    </DropdownMenu>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
      {hasMore && (
        <div className="border-t border-[#E2E8F0] p-3">
          <Button variant="ghost" onClick={more} disabled={loadingMore} className="w-full h-12 sm:h-12 text-[#0A6E4F] hover:bg-[#E6F4EE]" data-testid="documents-load-more-btn">
            {loadingMore ? <Loader2 className="w-4 h-4 animate-spin" /> : <><ChevronDown className="w-4 h-4 mr-1" />Afficher plus de documents</>}
          </Button>
        </div>
      )}
    </div>
    </>
  );
};
