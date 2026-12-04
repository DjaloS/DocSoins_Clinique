import { useState } from "react";
import { toast } from "sonner";
import { ClipboardList, Info, User } from "lucide-react";
import api from "@/lib/api";
import { errText, dayHm } from "@/lib/clinic";
import { titleName } from "@/lib/format";
import { Card } from "@/components/clinic/ClinicUi";
import { BTN_BLUE, BTN_LINE, H1 } from "@/components/clinic/NurseKit";
import { isUseful, Useful } from "@/components/common/ShowWhenUseful";

const match = (m, f) => f === "all" || (f === "unread" ? !m.read : m.category === f);
const FILTERS = [["all", "Tout"], ["unread", "Non lus"], ["prep", "Préparation"], ["soins", "Soins"]];

const Detail = ({ m, onRead, onSee, seeLabel, note }) => {
  const rows = [["Protocole", m.protocol], ["Horaire prévu", m.scheduled], ["Destinataire", m.recipient]].filter(([, v]) => v);
  return <Card testId="msg-detail" className="space-y-4">
    <div className="min-w-0"><h2 className="font-heading text-2xl font-bold text-[#0B3A5C] [overflow-wrap:anywhere]">{m.title}</h2><p className="text-sm text-[#5F7085]">{m.author} · {m.created_at ? dayHm(m.created_at) : m.hm}</p></div>
    {m.patient_name && <div className="flex items-center gap-3 rounded-xl border border-[#E3E9F0] p-3"><User className="w-6 h-6 text-[#1F5FD1]" />
      <div><p className="font-bold text-[#0B3A5C]" data-testid="msg-detail-patient">{titleName(m.patient_name)}</p><p className="text-[13px] text-[#5F7085]">{m.exam_number ? `N° d'examen ${m.exam_number}` : `n° ${m.tracking_number}`}</p></div></div>}
    <p className="text-[#34506B] [overflow-wrap:anywhere]" data-testid="msg-detail-text">{m.text}</p>
    {rows.length > 0 && <dl className="rounded-xl border border-[#E3E9F0] divide-y divide-[#EEF2F6] px-3">{rows.map(([k, v]) =>
      <div key={k} className="flex gap-3 py-2 text-sm"><dt className="w-32 shrink-0 text-[#5F7085]">{k} :</dt><dd className="font-bold text-[#0B3A5C]">{v}</dd></div>)}</dl>}
    <div className="flex flex-wrap gap-2">
      {m.patient_name && m.category !== "autre" && <button type="button" onClick={() => onSee(m)} className={BTN_BLUE} data-testid="msg-see-care">{seeLabel}</button>}
      {!m.read && <button type="button" onClick={() => onRead(m)} className={BTN_LINE} data-testid="msg-mark-read">Marquer comme lu</button>}
    </div>
    <p className="flex items-center gap-2 rounded-xl bg-[#F4F6F8] px-3 py-2 text-[13px] text-[#34506B]"><Info className="w-4 h-4 shrink-0" />{note}</p>
  </Card>;
};

export const NurseMessages = ({ data, reload, onSee, filterList = FILTERS, readBase = "/clinic/nursing/messages", seeLabel = "Voir le soin", note = "Lire une notification ne valide pas la réalisation du soin." }) => {
  const [f, setF] = useState("all");
  const [sel, setSel] = useState(null);
  const filters = filterList.filter(([k]) => k === "all" || data.items.some((m) => match(m, k)));
  const cf = filters.some(([k]) => k === f) ? f : "all";
  const items = data.items.filter((m) => match(m, cf));
  const cur = items.find((m) => m.id === sel);
  const read = (m) => api.post(`${readBase}/${m.id}/read`).then(reload).catch((e) => toast.error(errText(e)));
  return (
    <div className="space-y-5" data-testid="nurse-messages">
      <div className="flex flex-wrap items-center gap-3"><H1 sub="Notifications internes et suivi des demandes">Messages</H1>
        <Useful when={data.unread}><span className="rounded-full bg-[#E8EEF9] text-[#1A52B8] px-3 py-1 text-sm font-semibold" data-testid="msg-unread">{data.unread} non lu{data.unread > 1 ? "s" : ""}</span></Useful></div>
      {!isUseful(data.items) && <p className="text-[#34506B]" data-testid="msg-empty">Aucun message</p>}
      <Useful when={data.items}><div className={`grid gap-4 items-start ${cur ? "grid-cols-[minmax(0,1fr)] lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]" : "grid-cols-[minmax(0,1fr)]"}`}>
        <Card testId="msg-list" className="space-y-3 min-w-0">
          <Useful when={filters.length > 1 ? filters : []}><div className="flex flex-wrap gap-2">{filters.map(([k, l]) => <button key={k} type="button" onClick={() => setF(k)} data-testid={`msg-filter-${k}`}
            className={`min-h-[40px] px-4 rounded-xl text-sm font-semibold border ${cf === k ? "bg-[#1F5FD1] border-[#1F5FD1] text-white" : "border-[#DCE4EE] text-[#34506B] bg-white"}`}>{l}</button>)}</div></Useful>
          {items.map((m) => <button key={m.id} type="button" onClick={() => setSel(m.id)} data-testid={`msg-item-${m.id}`}
            className={`w-full min-w-0 text-left flex gap-3 rounded-xl border p-3 transition-colors ${cur?.id === m.id ? "border-[#1F5FD1] bg-[#EEF3FC]" : "border-[#E3E9F0] hover:bg-[#F8FAFC]"}`}>
            <span className="w-9 h-9 rounded-lg bg-[#EEF3FC] flex items-center justify-center shrink-0">{m.category === "prep" ? <User className="w-5 h-5 text-[#1F5FD1]" /> : <ClipboardList className="w-5 h-5 text-[#1F5FD1]" />}</span>
            <span className="flex-1 min-w-0"><span className="flex justify-between gap-2 min-w-0"><b className="min-w-0 text-[#0B3A5C] text-sm [overflow-wrap:anywhere]">{m.title}</b><span className="text-[12px] text-[#5F7085] shrink-0" data-testid={`msg-when-${m.id}`}>{m.created_at ? dayHm(m.created_at) : m.hm}</span></span>
              <span className="flex justify-between gap-2 min-w-0 text-[13px] text-[#5F7085]"><span className="min-w-0 line-clamp-2 [overflow-wrap:anywhere]" data-testid={`msg-preview-${m.id}`}>{[titleName(m.patient_name), m.exam_number || m.tracking_number].filter(Boolean).join(" · ") || m.text}</span>
                {!m.read && <span className="w-2.5 h-2.5 rounded-full bg-[#1F5FD1] shrink-0 mt-1" data-testid={`msg-dot-${m.id}`} />}</span></span>
          </button>)}
        </Card>
        {cur && <Detail m={cur} onRead={read} onSee={onSee} seeLabel={seeLabel} note={note} />}
      </div></Useful>
    </div>
  );
};
