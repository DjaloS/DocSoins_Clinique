import { toast } from "sonner";
import api from "@/lib/api";
import { errText } from "@/lib/clinic";
import { Btn, Empty, ErrorText, useBusy, useLoad, Waiting } from "@/components/clinic/ClinicUi";
import { RequestCard } from "@/components/clinic/ServiceReturns";

const NEXT = {
  labo: { recue: [["en_cours", "Commencer"], ["non_faite", "Non faite"]], en_cours: [["a_valider", "À valider"], ["partielle", "Partielle"], ["non_faite", "Non faite"]], a_valider: [["prete", "Résultats prêts"]], partielle: [["en_cours", "Reprendre"]] },
  soins: { recue: [["en_cours", "Commencer"], ["non_faite", "Non fait"]], en_cours: [["faite", "Fait"], ["partielle", "Partiel"], ["non_faite", "Non fait"]], partielle: [["faite", "Fait"]] },
  pharmacie: { recue: [["en_cours", "Préparer"], ["non_faite", "Non délivrée"]], en_cours: [["prete", "Prête"], ["partielle", "Partielle"]], prete: [["delivree", "Délivrée"]], partielle: [["delivree", "Délivrée"]] },
};

// File d'un service (laboratoire, infirmiers, pharmacie) : il ne reçoit que ses demandes.
export const ServiceQueue = ({ service }) => {
  const { data, err, load } = useLoad(() => api.get("/clinic/requests", { params: { service } }).then((r) => r.data.items), [service], 20000);
  const [busy, run] = useBusy();
  if (!data) return <Waiting data={data} err={err} load={load} />;
  const go = (r, s) => run(() => api.post(`/clinic/requests/${r.id}/status`, { status: s }).then(() => { toast.success("Statut mis à jour"); load(); }).catch((e) => toast.error(errText(e))));
  return (
    <div className="space-y-4" data-testid={`service-queue-${service}`}>
      <ErrorText testId="service-error">{err}</ErrorText>
      {!data.length && <Empty title="Aucune demande aujourd'hui." hint="Les demandes des médecins apparaîtront ici dès leur envoi." />}
      {data.map((r) => <RequestCard key={r.id} r={r} testId={`req-${r.id}`} onChange={load}
        actions={<div className="flex flex-wrap gap-2">{(NEXT[service][r.status] || []).map(([s, l]) => <Btn key={s} disabled={busy} kind={s === "non_faite" ? "ghost" : "primary"} onClick={() => go(r, s)} data-testid={`req-${r.id}-to-${s}`}>{l}</Btn>)}</div>} />)}
    </div>
  );
};

// Page « Échanges avec les services » du médecin : fils non lus en tête, propositions d'équivalent à traiter.
export const Threads = ({ onRead }) => {
  const { data: d, err, load } = useLoad(() => api.get("/clinic/threads").then((r) => r.data), [], 30000);
  if (!d) return <Waiting data={d} err={err} load={load} />;
  const read = (r) => api.post(`/clinic/threads/${r.id}/read`).then(() => { load(); onRead(); }).catch(() => {});
  return (
    <div className="space-y-4" data-testid="clinic-threads">
      {err && <ErrorText>{err}</ErrorText>}
      {!d.items.length && <Empty title="Aucun échange pour l'instant." hint="Les commentaires et propositions des services sur vos demandes apparaîtront ici." />}
      {d.items.map((r) => <div key={r.id} onFocus={() => r.unread && read(r)} onMouseEnter={() => r.unread && read(r)}>
        {r.unread && <span className="inline-block mb-1 rounded-full px-2 py-0.5 text-[12px] font-bold bg-[#0B3A5C] text-white" data-testid={`thread-unread-${r.id}`}>Nouveau</span>}
        <RequestCard r={r} quick testId={`thread-${r.id}`} onChange={load} /></div>)}
    </div>
  );
};
