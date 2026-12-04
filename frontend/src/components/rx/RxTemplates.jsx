import { useEffect, useState } from "react";
import { BookmarkPlus, Trash2, BookOpen } from "lucide-react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";

const CACHE = "guidoc_rx_templates";
const btn = "inline-flex items-center gap-1.5 px-3 min-h-[44px] rounded-xl border text-sm";

export const useTemplates = () => {
  const [list, setList] = useState(() => JSON.parse(localStorage.getItem(CACHE) || "[]"));
  const store = (l) => { setList(l); localStorage.setItem(CACHE, JSON.stringify(l)); };
  useEffect(() => {
    const sync = () => setList(JSON.parse(localStorage.getItem(CACHE) || "[]"));
    window.addEventListener("docsoins:rx-templates", sync);
    return () => window.removeEventListener("docsoins:rx-templates", sync);
  }, []);
  return [list, (l) => { store(l); window.dispatchEvent(new Event("docsoins:rx-templates")); }];
};

// Bouton « Modèles » en haut de l'ordonnance (ordonnances types gardées en cache pour le hors connexion).
export const RxTemplatesMenu = ({ onApply }) => {
  const [list, store] = useTemplates();
  const [open, setOpen] = useState(false);
  useEffect(() => { api.get("/drugs/templates").then(({ data }) => store(data.items)).catch(() => {}); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const remove = async (id) => {
    try { await api.delete(`/drugs/templates/${id}`); store(list.filter((t) => t.id !== id)); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
  };

  return (
    <div className="relative" data-testid="rx-templates">
      <button type="button" onClick={() => setOpen(!open)} className={`${btn} border-[#C9D7F2] text-[#1F5FD1] bg-white`} data-testid="rx-templates-btn"><BookOpen className="w-4 h-4" />Modèles{list.length ? ` (${list.length})` : ""}</button>
      {open && (
        <div className="absolute z-30 mt-2 w-80 max-w-[85vw] bg-white rounded-2xl border border-[#E2E8F0] shadow-xl p-2" data-testid="rx-templates-list">
          {list.length === 0 && <p className="text-sm text-[#5B6B7A] p-2">Aucun modèle pour le moment.</p>}
          {list.map((t) => (
            <div key={t.id} className="flex items-center rounded-xl hover:bg-[#F4F6F8]">
              <button type="button" className="flex-1 text-left px-3 min-h-[44px] text-sm text-[#0B3A5C] font-medium" onClick={() => { onApply(t); setOpen(false); }} data-testid={`rx-template-apply-${t.id}`}>{t.name}</button>
              <button type="button" aria-label="Supprimer le modèle" className="w-11 h-11 flex items-center justify-center" onClick={() => remove(t.id)} data-testid={`rx-template-delete-${t.id}`}><Trash2 className="w-4 h-4 text-[#9AA4AE]" /></button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};

// « Enregistrer comme modèle » : en bas, une fois l'ordonnance remplie.
export const RxSaveTemplate = ({ items, notes }) => {
  const [list, store] = useTemplates();
  const [name, setName] = useState("");
  const [open, setOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const lines = items.filter((i) => i.name);
  if (!lines.length) return null;

  const save = async () => {
    setSaving(true);
    try {
      const { data } = await api.post("/drugs/templates", { name, items: lines, notes });
      store([...list, data].sort((a, b) => a.name.localeCompare(b.name)));
      setName(""); setOpen(false); toast.success("Modèle enregistré");
    } catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); } finally { setSaving(false); }
  };

  if (!open) return <button type="button" onClick={() => setOpen(true)} className={`${btn} border-[#E2E8F0] text-[#0B3A5C]`} data-testid="rx-template-open-save"><BookmarkPlus className="w-4 h-4" />Enregistrer comme modèle</button>;
  return (
    <div className="flex gap-2">
      <input value={name} onChange={(e) => setName(e.target.value)} autoFocus placeholder="Nom du modèle (ex. paludisme simple adulte)" className="flex-1 min-w-0 h-11 rounded-xl border border-[#E2E8F0] px-3 text-sm" data-testid="rx-template-name" />
      <button type="button" disabled={saving || name.trim().length < 2} onClick={save} className={`${btn} border-[#1F5FD1] text-[#1F5FD1] disabled:opacity-40`} data-testid="rx-template-save"><BookmarkPlus className="w-4 h-4" />Enregistrer</button>
    </div>
  );
};
