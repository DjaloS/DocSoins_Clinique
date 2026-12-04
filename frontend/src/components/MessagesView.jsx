import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { UserRound } from "lucide-react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { hFmt } from "@/lib/format";
import { BackFromPlus } from "@/components/doctor/StatsView";

const initials = (n) => (n || "?").replace(/^Dr\.?\s+/i, "").split(/\s+/).slice(0, 2).map((w) => w[0]?.toUpperCase()).join("");
const hm = (iso) => hFmt(new Date(iso).toTimeString());
const card = "bg-white rounded-2xl border border-[#E3E9F0] shadow-[0_1px_2px_rgba(11,58,92,.04),0_6px_18px_rgba(11,58,92,.04)]";
const sub = (c) => (c.kind === "group" ? "Tout le cabinet" : `${c.role === "doctor" ? "Médecin" : "Secrétaire"}, ${c.online ? "en ligne" : c.seen_at ? `vu ${new Date(c.seen_at).toDateString() === new Date().toDateString() ? "" : `le ${new Date(c.seen_at).toLocaleDateString("fr-FR")} `}à ${hm(c.seen_at)}` : "hors ligne"}`);

const ConvList = ({ items, active, onPick }) => (
  <aside className="border-b md:border-b-0 md:border-r border-[#E3E9F0] md:w-[280px] shrink-0 flex md:flex-col overflow-x-auto no-scrollbar" data-testid="msg-conversations">
    {items.map((c) => (
      <button key={c.id} type="button" onClick={() => onPick(c)} className={`flex items-center gap-3 px-4 py-3 text-left shrink-0 max-md:max-w-[240px] border-l-4 max-md:border-l-0 max-md:border-b-4 ${active === c.id ? "border-[#1F5FD1] bg-[#F4F8FF]" : "border-transparent"}`} data-testid={`msg-conv-${c.kind === "group" ? "cabinet" : c.id}`}>
        <span className="w-9 h-9 rounded-full bg-[#E8EEF9] text-[#1F5FD1] text-xs font-semibold flex items-center justify-center shrink-0">{c.kind === "group" ? "S" : initials(c.name)}</span>
        <span className="min-w-0"><b className="block text-sm font-semibold truncate">{c.name}</b><span className="text-[12px] text-[#5B6E85]">{sub(c)}</span></span>
        {c.unread > 0 && <span className="ml-auto min-w-[20px] h-5 rounded-full bg-[#F2A516] text-[#0B3A5C] text-[11px] font-bold flex items-center justify-center px-1" data-testid={`msg-unread-${c.id}`}>{c.unread}</span>}
      </button>))}
  </aside>
);

const Bubble = ({ m, onOpenPatient }) => (
  <div className={`flex ${m.mine ? "justify-end" : "justify-start"}`} data-testid={`msg-${m.id}`}>
    <div className={`max-w-[80%] rounded-2xl px-4 py-2.5 ${m.mine ? "bg-[#1F5FD1] text-white" : "bg-white border border-[#E3E9F0] text-[#0B3A5C]"}`}>
      {m.text && <p className="text-sm whitespace-pre-line">{m.text}</p>}
      {m.patient_card && (
        <div className={`mt-2 flex items-center gap-3 rounded-xl p-2.5 ${m.mine ? "bg-white/15" : "bg-[#F4F6F8]"}`} data-testid={`msg-card-${m.id}`}>
          <span className="flex-1 text-sm"><b>{m.patient_card.name}</b><br /><span className="text-xs opacity-80">Rendez-vous à {hFmt(m.patient_card.time)}</span></span>
          {onOpenPatient && <button type="button" onClick={() => onOpenPatient(m.patient_card)} className={`text-sm font-semibold min-h-[40px] ${m.mine ? "text-white underline" : "text-[#1F5FD1]"}`} data-testid={`msg-card-open-${m.id}`}>Ouvrir</button>}
        </div>)}
      <p className={`text-[11px] mt-1 ${m.mine ? "text-white/80 text-right" : "text-[#5B6E85]"}`}>{hm(m.created_at)}</p>
    </div>
  </div>
);

const NoTeam = () => (
  <div className={`${card} p-6 text-sm`} data-testid="msg-no-team">Ajoutez un secrétariat pour échanger ici.{" "}
    <Link to="/medecin?v=cabinet&s=securite" className="font-semibold text-[#1F5FD1]" data-testid="msg-no-team-link">Mon cabinet, Sécurité</Link></div>
);

// Messagerie interne médecin et secrétariat : aucune information médicale.
export const MessagesView = ({ appts = [], onOpenPatient }) => {
  const { user } = useAuth();
  const doc = user?.role === "doctor";
  const [convs, setConvs] = useState(null);
  const [quick, setQuick] = useState([]);
  const [active, setActive] = useState(null);
  const [items, setItems] = useState([]);
  const [text, setText] = useState("");
  const [cardOpen, setCardOpen] = useState(false);
  const [err, setErr] = useState("");
  const end = useRef(null);
  const activeRef = useRef(null);
  activeRef.current = active?.id;
  const loadConvs = useCallback(() => api.get("/messages/conversations").then(({ data }) => {
    const list = data.items.map((c) => (c.id === activeRef.current ? { ...c, unread: 0 } : c));
    setConvs(list); setQuick(data.quick_replies); setActive((a) => (a ? list.find((c) => c.id === a.id) || a : (doc ? list.find((c) => c.kind === "direct") : null) || list[0] || null));
  }).catch((e) => setErr(formatApiErrorDetail(e.response?.data?.detail))), [doc]);
  const loadThread = useCallback(() => { if (active) api.get(`/messages/${active.id}`).then(({ data }) => { setItems(data.items); setConvs((cs) => (cs || []).map((c) => (c.id === active.id ? { ...c, unread: 0 } : c))); window.dispatchEvent(new Event("docsoins:messages-read")); }).catch(() => {}); }, [active]);
  useEffect(() => { loadConvs(); const t = setInterval(loadConvs, 15000); return () => clearInterval(t); }, [loadConvs]);
  useEffect(() => { loadThread(); const t = setInterval(loadThread, 8000); return () => clearInterval(t); }, [loadThread]);
  useEffect(() => { end.current?.scrollIntoView({ block: "end" }); }, [items.length]);
  const send = async (payload) => {
    try { const { data } = await api.post("/messages", { conv_id: active.id, ...payload }); setItems((x) => [...x, data]); setText(""); setCardOpen(false); loadConvs(); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
  };
  const today = new Date().toISOString().slice(0, 10);
  const todays = appts.filter((a) => a.date === today && a.status !== "CANCELLED");
  const noTeam = doc && (err || (convs && !convs.some((c) => c.kind === "direct")));
  return (
    <div className="text-[#0B3A5C]" data-testid="messages-view">
      <BackFromPlus />
      <h1 className="text-2xl sm:text-[28px] font-semibold mb-4">Messages</h1>
      {noTeam ? <NoTeam /> : err ? <div className={`${card} p-6 text-sm text-[#5B6E85]`} data-testid="msg-disabled">{err}</div> : (
        <div className={`${card} flex flex-col md:flex-row overflow-hidden h-[calc(100dvh-264px)] min-h-[380px] md:h-[620px]`}>
          {convs && convs.length > 1 && <ConvList items={convs} active={active?.id} onPick={setActive} />}
          {active && <section className="flex-1 flex flex-col min-w-0 min-h-0">
            <header className="flex items-center gap-3 px-5 py-3.5 border-b border-[#E3E9F0]">
              <span className="w-9 h-9 rounded-full bg-[#E8EEF9] text-[#1F5FD1] text-xs font-semibold flex items-center justify-center">{active.kind === "group" ? "S" : initials(active.name)}</span>
              <span><b className="block text-sm font-semibold" data-testid="msg-thread-title">{active.name}</b><span className="text-[12px] text-[#5B6E85]" data-testid="msg-thread-status">{sub(active)}</span></span>
            </header>
            <div className="flex-1 min-h-0 overflow-y-auto p-5 space-y-3 bg-[#F8FAFC]" data-testid="msg-thread">
              {items.length === 0 && <p className="text-sm text-[#5B6E85]">Aucun message pour l&apos;instant.</p>}
              {items.map((m) => <Bubble key={m.id} m={m} onOpenPatient={onOpenPatient} />)}
              <div ref={end} />
            </div>
            <div className="p-4 border-t border-[#E3E9F0] space-y-2.5">
              <div className="flex gap-2 overflow-x-auto no-scrollbar" data-testid="msg-quick">{quick.map((t) => <button key={t} type="button" onClick={() => send({ text: t })} className="shrink-0 whitespace-nowrap min-h-[36px] px-3.5 rounded-full border border-[#E3E9F0] bg-white text-[13px] font-semibold" data-testid={`msg-quick-${t.slice(0, 10).replace(/[\s']/g, "-")}`}>{t}</button>)}
                <button type="button" onClick={() => setCardOpen(!cardOpen)} className="shrink-0 min-h-[36px] px-3.5 rounded-full border border-[#1F5FD1] text-[13px] font-semibold text-[#1F5FD1] inline-flex items-center gap-1" data-testid="msg-card-toggle"><UserRound className="w-4 h-4" />Carte patient</button></div>
              {cardOpen && <div className="flex flex-wrap gap-2" data-testid="msg-card-picker">{todays.length ? todays.map((a) => <button key={a.id} type="button" onClick={() => send({ text, patient_card: { appointment_id: a.id } })} className="min-h-[40px] px-3 rounded-lg bg-[#F4F6F8] text-sm" data-testid={`msg-card-pick-${a.id}`}>{hFmt(a.start_time)} · {a.patient_name?.split(" ")[0]}</button>) : <span className="text-sm text-[#5B6E85]">Aucun rendez-vous aujourd&apos;hui.</span>}</div>}
              <form onSubmit={(e) => { e.preventDefault(); if (text.trim()) send({ text }); }} className="flex gap-2">
                <input value={text} onChange={(e) => setText(e.target.value)} maxLength={1000} placeholder="Écrire un message" className="flex-1 min-w-0 min-h-[44px] rounded-xl border-[1.5px] border-[#C4D2E4] px-3.5 text-sm focus:outline-none focus:border-[#1F5FD1]" data-testid="msg-input" />
                <button type="submit" className="min-h-[44px] px-5 shrink-0 rounded-xl bg-[#1F5FD1] text-white text-sm font-semibold" data-testid="msg-send">Envoyer</button>
              </form>
              <p className="text-[12px] text-[#5B6E85]" data-testid="msg-privacy">N&apos;écrivez pas d&apos;information médicale : le secrétariat n&apos;y a pas accès.</p>
            </div>
          </section>}
        </div>)}
    </div>
  );
};
