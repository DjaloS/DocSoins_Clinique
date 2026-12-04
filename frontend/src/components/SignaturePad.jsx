import { useEffect, useRef, useState } from "react";
import api, { formatApiErrorDetail } from "@/lib/api";
import { Loader2 } from "lucide-react";
import { toast } from "sonner";

const W = 480;
const H = 180;

export const SignaturePad = ({ onSaved }) => {
  const canvas = useRef(null);
  const drawing = useRef(false);
  const [dirty, setDirty] = useState(false);
  const [saved, setSaved] = useState(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    api.get("/doctors/me/signature").then(({ data }) => {
      setSaved(data);
      if (!data?.data_url || !canvas.current) return;
      const img = new Image();
      img.onload = () => canvas.current?.getContext("2d").drawImage(img, 0, 0, W, H);
      img.src = data.data_url;
    }).catch(() => setSaved({}));
    const ctx = canvas.current.getContext("2d");
    ctx.lineWidth = 2.2; ctx.lineCap = "round"; ctx.lineJoin = "round"; ctx.strokeStyle = "#0B3A5C";
  }, []);

  const pos = (e) => {
    const r = canvas.current.getBoundingClientRect();
    return [(e.clientX - r.left) * (W / r.width), (e.clientY - r.top) * (H / r.height)];
  };
  const down = (e) => { drawing.current = true; canvas.current.setPointerCapture(e.pointerId); const ctx = canvas.current.getContext("2d"); ctx.beginPath(); ctx.moveTo(...pos(e)); };
  const move = (e) => { if (!drawing.current) return; const ctx = canvas.current.getContext("2d"); ctx.lineTo(...pos(e)); ctx.stroke(); setDirty(true); };
  const up = () => { drawing.current = false; };
  const clear = () => { canvas.current.getContext("2d").clearRect(0, 0, W, H); setDirty(false); };

  const save = async () => {
    setSaving(true);
    try {
      const { data } = await api.put("/doctors/me/signature", { data_url: canvas.current.toDataURL("image/png") });
      setSaved(data); setDirty(false); onSaved?.();
      toast.success("Signature enregistrée. Elle figurera sur vos prochaines ordonnances.");
    } catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
    finally { setSaving(false); }
  };

  return (
    <div className="min-w-0 text-[#0B3A5C]" data-testid="signature-pad">
      <p className="text-base font-semibold">Ma signature</p>
      <p className="text-[13px] text-[#5B6E85] mt-1 mb-4">Dessinez votre signature au doigt ou à la souris. Elle sera apposée sur chaque nouvelle ordonnance et chaque compte rendu. Les documents déjà signés gardent leur signature d&apos;origine.</p>
      <canvas ref={canvas} width={W} height={H} onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerLeave={up}
        className="w-full aspect-[480/180] border-[1.5px] border-[#DCE4EE] rounded-xl bg-white touch-none cursor-crosshair" data-testid="signature-canvas" />
      <div className="flex flex-wrap gap-2.5 mt-3">
        <button type="button" onClick={clear} className="min-h-[44px] px-4 rounded-xl border-[1.5px] border-[#C4D2E4] bg-white text-sm font-semibold" data-testid="signature-clear-btn">Effacer</button>
        <button type="button" onClick={save} disabled={!dirty || saving} className="inline-flex items-center gap-1.5 min-h-[44px] px-5 rounded-xl bg-[#1F5FD1] text-white text-sm font-semibold disabled:opacity-60" data-testid="signature-save-btn">
          {saving && <Loader2 className="w-4 h-4 animate-spin" />}Enregistrer la signature</button>
      </div>
    </div>
  );
};
