import { useRef, useState } from "react";
import { Camera, ImagePlus, Trash2, Loader2, RotateCcw } from "lucide-react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import { titleName } from "@/lib/format";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";

const MAX_SIDE = 800, TARGET = 200 * 1024;
const isHeic = (f) => /heic|heif/i.test(f.type) || /\.(heic|heif)$/i.test(f.name);
const ACCEPT = "image/jpeg,image/png,image/webp,image/heic,image/heif,.heic,.heif";

const loadImage = (blob) => new Promise((ok, ko) => { const i = new Image(); i.onload = () => ok(i); i.onerror = ko; i.src = URL.createObjectURL(blob); });

// Recadrage carré (zoom + position) puis compression JPEG ≈ 200 Ko, 800 px max.
const cropToBlob = async (img, { zoom, x, y }) => {
  const side = Math.min(img.width, img.height) / zoom;
  const sx = (img.width - side) * x, sy = (img.height - side) * y;
  const out = Math.min(MAX_SIDE, Math.round(side));
  const c = document.createElement("canvas"); c.width = out; c.height = out;
  c.getContext("2d").drawImage(img, sx, sy, side, side, 0, 0, out, out);
  let q = 0.88, blob;
  do { blob = await new Promise((r) => c.toBlob(r, "image/jpeg", q)); q -= 0.08; } while (blob.size > TARGET && q > 0.4);
  return blob;
};

const Slider = ({ label, value, onChange, min, max, step, testId }) => (
  <label className="block text-sm text-[#0B3A5C]">{label}
    <input type="range" min={min} max={max} step={step} value={value} onChange={(e) => onChange(Number(e.target.value))} className="w-full accent-[#1F5FD1] h-11" data-testid={testId} />
  </label>
);

const CropDialog = ({ img, onCancel, onConfirm }) => {
  const [p, setP] = useState({ zoom: 1, x: 0.5, y: 0.5 });
  const side = img ? Math.min(img.width, img.height) / p.zoom : 1;
  const scale = 240 / side;
  return (
    <Dialog open={!!img} onOpenChange={(o) => !o && onCancel()}>
      <DialogContent data-testid="photo-crop-dialog">
        <DialogHeader><DialogTitle>Recadrer la photo</DialogTitle><DialogDescription>Ajustez le cadrage : l&apos;aperçu rond montre ce que verront les patients.</DialogDescription></DialogHeader>
        {img && <div className="mx-auto w-[240px] h-[240px] rounded-full overflow-hidden relative bg-[#E8EEF9]" data-testid="photo-crop-preview">
          <img src={img.src} alt="Aperçu" className="absolute max-w-none" style={{ width: img.width * scale, height: img.height * scale,
            left: -(img.width - side) * p.x * scale, top: -(img.height - side) * p.y * scale }} />
        </div>}
        <Slider label="Zoom" min={1} max={3} step={0.05} value={p.zoom} onChange={(zoom) => setP({ ...p, zoom })} testId="photo-zoom" />
        <Slider label="Gauche / droite" min={0} max={1} step={0.01} value={p.x} onChange={(x) => setP({ ...p, x })} testId="photo-pos-x" />
        <Slider label="Haut / bas" min={0} max={1} step={0.01} value={p.y} onChange={(y) => setP({ ...p, y })} testId="photo-pos-y" />
        <div className="flex gap-2 justify-end">
          <button type="button" onClick={onCancel} className="min-h-[44px] px-4 rounded-xl border border-[#E2E8F0] text-[#0B3A5C]" data-testid="photo-crop-cancel">Annuler</button>
          <button type="button" onClick={() => onConfirm(p)} className="min-h-[44px] px-4 rounded-xl bg-[#1F5FD1] text-white font-semibold" data-testid="photo-crop-confirm">Utiliser cette photo</button>
        </div>
      </DialogContent>
    </Dialog>
  );
};

const Avatar = ({ url, name }) => url
  ? <img src={url} alt={titleName(name)} className="w-24 h-24 rounded-full object-cover ring-2 ring-[#E2E8F0]" data-testid="profile-photo-img" />
  : <span className="w-24 h-24 rounded-full bg-[#E8EEF9] text-[#1F5FD1] font-heading font-bold text-2xl flex items-center justify-center" data-testid="profile-photo-initials">
      {titleName(name).replace(/^Dr\s+/, "").split(" ").slice(0, 2).map((w) => w[0]).join("")}</span>;

export const PhotoUpload = ({ url, name, onChange }) => {
  const pick = useRef(null), cam = useRef(null);
  const [img, setImg] = useState(null);
  const [pending, setPending] = useState(null);
  const [progress, setProgress] = useState(null);
  const [error, setError] = useState("");

  const onFile = async (e) => {
    const f = e.target.files?.[0]; e.target.value = "";
    if (!f) return;
    setError("");
    if (!/^image\//.test(f.type) && !isHeic(f)) { setError("Format non accepté : choisissez une photo JPG, PNG, WEBP ou HEIC."); return; }
    try {
      let blob = f;
      if (isHeic(f)) { const heic2any = (await import("heic2any")).default; blob = await heic2any({ blob: f, toType: "image/jpeg", quality: 0.9 }); }
      setImg(await loadImage(blob));
    } catch { setError("Impossible de lire cette photo. Essayez une autre image (JPG ou PNG)."); }
  };

  const upload = async (blob) => {
    setError(""); setProgress(0);
    const fd = new FormData(); fd.append("file", blob, "photo.jpg");
    try {
      const { data } = await api.post("/doctors/me/photo", fd, { timeout: 60000, onUploadProgress: (ev) => ev.total && setProgress(Math.round((ev.loaded / ev.total) * 100)) });
      setPending(null); onChange(data.photo_url); toast.success("Photo de profil mise à jour");
    } catch (err) {
      setPending(blob);
      setError(err.response ? formatApiErrorDetail(err.response.data?.detail) : "La connexion a été coupée pendant l'envoi.");
    } finally { setProgress(null); }
  };

  const confirm = async (p) => { const blob = await cropToBlob(img, p); setImg(null); upload(blob); };
  const remove = async () => {
    try { await api.delete("/doctors/me/photo"); onChange(null); toast.success("Photo supprimée"); }
    catch (err) { toast.error(formatApiErrorDetail(err.response?.data?.detail)); }
  };
  const btn = "inline-flex items-center justify-center gap-1.5 min-h-[44px] px-4 rounded-xl text-sm font-medium whitespace-nowrap";

  return (
    <div className="flex flex-col sm:flex-row sm:flex-wrap items-center gap-4" data-testid="photo-upload">
      <Avatar url={url} name={name} />
      <div className="space-y-2 min-w-0 w-full sm:w-auto sm:flex-1 text-center sm:text-left">
        <div className="flex flex-wrap items-center justify-center sm:justify-start gap-2">
          <button type="button" onClick={() => pick.current.click()} disabled={progress !== null} className={`${btn} bg-[#1F5FD1] text-white`} data-testid="photo-pick-btn"><ImagePlus className="w-4 h-4" />{url ? "Changer la photo" : "Ajouter une photo"}</button>
          <button type="button" onClick={() => cam.current.click()} disabled={progress !== null} className={`${btn} border-[1.5px] border-[#C4D2E4] text-[#0B3A5C] bg-white`} data-testid="photo-camera-btn"><Camera className="w-4 h-4" />Prendre une photo</button>
          {url && <button type="button" onClick={remove} className={`${btn} border-[1.5px] border-[#C4D2E4] text-[#B42318] bg-white`} data-testid="photo-delete-btn"><Trash2 className="w-4 h-4" />Supprimer la photo</button>}
          <p className="text-xs text-[#5B6E85] w-full lg:w-auto lg:ml-2" data-testid="photo-hint">JPG, PNG ou HEIC. La photo est recadrée automatiquement.</p>
        </div>
        {progress !== null && <div className="h-2 rounded-full bg-[#E8EEF9] overflow-hidden max-w-xs" data-testid="photo-progress"><div className="h-full bg-[#1F5FD1] transition-[width]" style={{ width: `${progress}%` }} /></div>}
        {progress !== null && <p className="text-xs text-[#0B3A5C] flex items-center gap-1"><Loader2 className="w-3 h-3 animate-spin" />Envoi… {progress} %</p>}
        {error && <div className="text-sm text-[#B42318] flex flex-wrap items-center gap-2" data-testid="photo-error">{error}
          {pending && <button type="button" onClick={() => upload(pending)} className={`${btn} border border-[#E2E8F0] text-[#0B3A5C] bg-white`} data-testid="photo-retry-btn"><RotateCcw className="w-4 h-4" />Réessayer</button>}</div>}
      </div>
      <input ref={pick} type="file" accept={ACCEPT} className="hidden" onChange={onFile} data-testid="photo-file-input" />
      <input ref={cam} type="file" accept="image/*" capture="environment" className="hidden" onChange={onFile} data-testid="photo-camera-input" />
      <CropDialog img={img} onCancel={() => setImg(null)} onConfirm={confirm} />
    </div>
  );
};
