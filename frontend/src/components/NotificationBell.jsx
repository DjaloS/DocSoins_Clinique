import { useEffect, useRef, useState } from "react";
import { Bell } from "lucide-react";
import api from "@/lib/api";
import { relWhen } from "@/lib/format";
import { SyncChip } from "@/components/OfflineSync";

// Cloche : notifications de l'application (mêmes messages que les e-mails).
export const NotificationBell = ({ side = false, light = false }) => {
  const [data, setData] = useState({ items: [], unread: 0 });
  const [open, setOpen] = useState(false);
  const box = useRef(null);
  useEffect(() => {
    if (!open) return undefined;
    const away = (e) => { if (!box.current?.contains(e.target)) setOpen(false); };
    document.addEventListener("pointerdown", away);
    return () => document.removeEventListener("pointerdown", away);
  }, [open]);
  useEffect(() => {
    const load = () => api.get("/notifications/mine").then(({ data: d }) => setData(d)).catch(() => {});
    load();
    const t = setInterval(load, 60000);
    window.addEventListener("docsoins:messages-read", load);
    return () => { clearInterval(t); window.removeEventListener("docsoins:messages-read", load); };
  }, []);
  const toggle = () => setOpen(!open);
  const readAll = () => api.post("/notifications/mine/read").then(() => { setData((d) => ({ items: d.items.map((n) => ({ ...n, read: true })), unread: 0 })); window.dispatchEvent(new Event("docsoins:messages-read")); }).catch(() => {});
  return (
    <div ref={box} className="relative flex items-center gap-2">
      {!light && <SyncChip />}
      <button type="button" onClick={toggle} aria-label="Notifications" className={`relative w-11 h-11 rounded-full flex items-center justify-center ${light ? "text-[#0B3A5C] hover:bg-[#E8EEF9]" : "hover:bg-white/10"}`} data-testid="notif-bell">
        <Bell className={light ? "w-[21px] h-[21px]" : "w-5 h-5"} />
        {data.unread > 0 && <span className={`absolute top-1 right-1 min-w-[18px] h-[18px] rounded-full text-[10px] font-bold flex items-center justify-center ${light ? "bg-[#F2A516] text-[#0B3A5C] px-1" : "bg-[#F5B81C] text-[#1A2E26]"}`} data-testid="notif-count">{data.unread}</span>}
      </button>
      {open && (
        <div className={`absolute w-80 max-w-[90vw] bg-white text-[#1A2E26] rounded-2xl shadow-xl border border-[#E2E8F0] max-h-96 overflow-y-auto z-50 ${side ? "left-full ml-4 bottom-0" : "right-0 top-full mt-2"}`} data-testid="notif-panel">
          {data.unread > 0 && <div className="sticky top-0 bg-white flex justify-end px-3 py-2 border-b border-[#F1F4F2]"><button type="button" onClick={readAll} className="min-h-[36px] px-3 rounded-full text-[13px] font-semibold text-[#1F5FD1] hover:bg-[#EEF3FC]" data-testid="notif-read-all">Tout marquer comme lu</button></div>}
          {data.items.length === 0 && <p className="p-4 text-sm text-[#5A6E65]">Aucune notification.</p>}
          {data.items.map((n) => (
            <a key={n.id} href={n.link || "#"} className="block px-4 py-3 border-b border-[#F1F4F2] text-sm hover:bg-[#F6FAF7]" data-testid={`notif-${n.id}`}>
              <p className="font-medium">{n.title}</p><p className="text-xs text-[#5A6E65]">{n.body}</p>
              <p className="text-[10px] text-[#8a9a92] mt-0.5" data-testid={`notif-when-${n.id}`}>{relWhen(n.created_at)}</p>
            </a>
          ))}
        </div>
      )}
    </div>
  );
};

// Patient sans e-mail : ajout obligatoire à la connexion (vérification envoyée).
export const EmailPrompt = ({ user, onDone }) => {
  const [email, setEmail] = useState("");
  const [err, setErr] = useState("");
  if (user?.role !== "patient" || user.login_phone || user.signup_method === "phone" || (user.email && !user.email.endsWith(".local"))) return null;
  const save = async (e) => { e.preventDefault(); try { await api.put("/notifications/me/email", { email }); onDone?.(); window.location.reload(); } catch (x) { setErr(x.response?.data?.detail || "Erreur"); } };
  return (
    <div className="fixed inset-0 z-[60] bg-black/40 flex items-center justify-center p-4" data-testid="email-prompt">
      <form onSubmit={save} className="bg-white rounded-2xl p-5 w-full max-w-sm space-y-3">
        <p className="font-heading font-semibold">Ajoutez votre adresse e-mail</p>
        <p className="text-sm text-[#5A6E65]">Vos confirmations de rendez-vous, rappels et reçus sont désormais envoyés par e-mail.</p>
        <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} className="w-full h-11 rounded-xl border border-[#E2E8F0] px-3" placeholder="vous@exemple.com" data-testid="email-prompt-input" />
        {err && <p className="text-sm text-[#C92A2A]">{String(err)}</p>}
        <button type="submit" className="w-full min-h-[48px] rounded-xl bg-[#0A6E4F] text-white" data-testid="email-prompt-save">Enregistrer</button>
      </form>
    </div>
  );
};
