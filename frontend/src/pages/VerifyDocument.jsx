import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { CheckCircle2, XCircle, Loader2 } from "lucide-react";
import api from "@/lib/api";
import { titleName, dateDMY } from "@/lib/format";
import { DocSoinsLogo } from "@/components/DocSoinsLogo";

// Page publique de vérification d'un document signé (QR code / code court).
export default function VerifyDocument() {
  const { code } = useParams();
  const [res, setRes] = useState(null);
  useEffect(() => {
    const rx = () => api.get(`/prescriptions/verify/${code}`).then(({ data }) => ({ ok: data.valid, label: "Ordonnance", doctor: data.doctor_name, at: data.created_at, state: data.state, newer: data.replaced_by_code, initials: data.patient_initials, year: data.patient_birth_year }));
    const rep = () => api.get(`/reports/verify/${code}`).then(({ data }) => ({ ok: data.valid !== false, label: data.label, doctor: data.doctor_name, at: data.validated_at, state: data.state, newer: data.replaced_by_code }));
    rx().catch(rep).then(setRes).catch(() => setRes({ ok: false, notFound: true }));
  }, [code]);
  return (
    <div className="min-h-screen bg-[#F4F6F8] flex items-center justify-center p-4">
      <div className="bg-white rounded-[14px] border border-[#E2E8F0] p-6 max-w-md w-full text-center space-y-3" data-testid="verify-page">
        <div className="text-[28px]"><DocSoinsLogo size="1em" /></div>
        {!res ? <Loader2 className="w-6 h-6 animate-spin mx-auto text-[#1F5FD1]" /> : res.ok ? <>
          <CheckCircle2 className="w-12 h-12 mx-auto text-[#1F5FD1]" />
          <p className="font-heading font-bold text-[#0B3A5C] text-lg" data-testid="verify-valid">Document authentique</p>
          <p className="text-sm text-[#0B3A5C]">{res.label} {/compte rendu/i.test(res.label) ? "signé" : "signée"} par {titleName(res.doctor)} le {dateDMY(res.at)}.</p>
        </> : <>
          <XCircle className="w-12 h-12 mx-auto text-[#B42318]" />
          <p className="font-heading font-bold text-[#0B3A5C] text-lg" data-testid="verify-invalid">{res.notFound ? "Aucun document ne correspond à ce code" : res.state === "REPLACED" ? `${res.label === "Ordonnance" ? "Ordonnance remplacée" : "Document remplacé"} par une nouvelle version` : res.state === "CANCELLED" ? "Ordonnance annulée" : res.state === "EXPIRED" ? "Ordonnance expirée" : "Ordonnance non valide"}</p>
          {res.state === "REPLACED" && res.newer && <p className="text-sm text-[#0B3A5C]" data-testid="verify-newer">Nouvelle version : <strong>{res.newer}</strong></p>}
          {res.doctor && <p className="text-sm text-[#5F7085]">Émise par {titleName(res.doctor)} le {dateDMY(res.at)}.</p>}
        </>}
        {res && res.initials && <p className="text-sm text-[#0B3A5C]" data-testid="verify-patient">Patient : <strong>{res.initials}</strong>{res.year ? ` · né(e) en ${res.year}` : ""}</p>}
        <p className="text-xs text-[#5B6B7A]">Code de vérification : <strong>{code}</strong></p>
      </div>
    </div>
  );
}
