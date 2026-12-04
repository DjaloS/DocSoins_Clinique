import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import api from "@/lib/api";
import { errText, fmtDateTime } from "@/lib/clinic";
import { Btn, ErrorText, useBusy } from "@/components/clinic/ClinicUi";

// Document chiffré côté serveur, chargé avec la session puis affiché en mémoire seulement.
const DocThumb = ({ rid, ph, action }) => {
  const [url, setUrl] = useState(null);
  useEffect(() => {
    let u = null;
    api.get(`/clinic/lab/requests/${rid}/photos/${ph.id}`, { responseType: "blob" }).then(({ data }) => { u = URL.createObjectURL(data); setUrl(u); }).catch(() => setUrl(""));
    return () => { if (u) URL.revokeObjectURL(u); };
  }, [rid, ph.id]);
  const pdf = ph.content_type === "application/pdf";
  const box = "w-[140px] h-[140px] rounded-xl border border-[#E3E9F0] bg-[#F4F6F8] flex items-center justify-center text-[12px] text-[#34506B] text-center px-2";
  return (
    <figure className="w-[140px]" data-testid={`lab-doc-${ph.id}`}>
      {!url ? <div className={box}>{url === "" ? "Document indisponible" : "Chargement…"}</div>
        : <a href={url} target="_blank" rel="noreferrer" data-testid={`lab-doc-open-${ph.id}`}>{pdf ? <div className={`${box} font-semibold text-[#1F5FD1]`}>Ouvrir le PDF{ph.filename && <br />}{ph.filename}</div>
          : <img src={url} alt="Résultat importé" className="w-[140px] h-[140px] object-cover rounded-xl border border-[#E3E9F0]" />}</a>}
      <figcaption className="text-[12px] text-[#34506B] mt-1">Importé par {ph.by_name}, {fmtDateTime(ph.at)}</figcaption>
      {action}
    </figure>
  );
};

const History = ({ photos }) => {
  const old = photos.filter((x) => x.replaced);
  if (!old.length) return null;
  return <ul className="text-[12px] text-[#5F7085] space-y-0.5" data-testid="lab-doc-history">{old.map((x) => <li key={x.id}>Import du {fmtDateTime(x.at)} par {x.by_name}, remplacé par {x.replaced_by_name} le {fmtDateTime(x.replaced_at)}</li>)}</ul>;
};

export const PhotoList = ({ rid, photos }) => {
  const cur = (photos || []).filter((x) => !x.replaced);
  if (!cur.length) return null;
  return <div className="space-y-1" data-testid={`lab-photos-${rid}`}><p className="text-[13px] font-semibold text-[#0B3A5C]">Résultat importé</p>
    <div className="flex flex-wrap gap-3">{cur.map((ph) => <DocThumb key={ph.id} rid={rid} ph={ph} />)}</div><History photos={photos} /></div>;
};

// Laboratoire : importer le résultat (appareil photo, photo ou scan, PDF), remplaçable avant validation.
export const LabPhotos = ({ r, onDone }) => {
  const cam = useRef(null);
  const pick = useRef(null);
  const target = useRef(null);
  const [err, setErr] = useState("");
  const [busy, run] = useBusy();
  const open = (input, replace) => { target.current = replace || null; input.current?.click(); };
  const send = (e) => {
    const f = e.target.files?.[0];
    e.target.value = "";
    if (!f) return;
    const fd = new FormData(); fd.append("file", f);
    if (target.current) fd.append("replace", target.current);
    run(() => api.post(`/clinic/lab/requests/${r.id}/photo`, fd).then(() => { toast.success(target.current ? "Import remplacé, historique conservé" : "Résultat importé : à valider"); setErr(""); onDone(); }).catch((x) => setErr(errText(x))));
  };
  const editable = r.status !== "prete";
  const cur = (r.photos || []).filter((x) => !x.replaced);
  return (
    <div className="space-y-2 rounded-xl border border-[#E3E9F0] p-3" data-testid={`lab-photo-box-${r.id}`}>
      <p className="text-[13px] font-semibold text-[#0B3A5C]">Importer le résultat (photo, scan ou PDF)</p>
      {cur.length > 0 && <div className="flex flex-wrap gap-3">{cur.map((ph) => <DocThumb key={ph.id} rid={r.id} ph={ph}
        action={editable && <button type="button" disabled={busy} onClick={() => open(pick, ph.id)} className="min-h-[44px] text-[13px] font-semibold text-[#1F5FD1]" data-testid={`lab-doc-replace-${ph.id}`}>Remplacer</button>} />)}</div>}
      <History photos={r.photos || []} />
      {editable && <div className="flex flex-wrap gap-2">
        <Btn kind="ghost" disabled={busy} onClick={() => open(cam)} data-testid={`lab-photo-take-${r.id}`}>{busy ? "Envoi…" : "Prendre une photo"}</Btn>
        <Btn kind="ghost" disabled={busy} onClick={() => open(pick)} data-testid={`lab-photo-attach-${r.id}`}>Joindre une photo, un scan ou un PDF</Btn>
      </div>}
      <input ref={cam} type="file" accept="image/*" capture="environment" className="hidden" onChange={send} data-testid={`lab-photo-camera-input-${r.id}`} />
      <input ref={pick} type="file" accept="image/*,application/pdf" className="hidden" onChange={send} data-testid={`lab-photo-file-input-${r.id}`} />
      <ErrorText>{err}</ErrorText>
    </div>
  );
};
