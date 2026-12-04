import { useState } from "react";
import { toast } from "sonner";
import api from "@/lib/api";
import { errText, fmtDateTime, fmtTime } from "@/lib/clinic";
import { Btn, Card, CHIP, ConfirmBtn, Empty, ErrorText, INPUT, useBusy, useLoad, Waiting } from "@/components/clinic/ClinicUi";
import { PhotoList } from "@/components/clinic/LabPhoto";
import { card } from "@/components/consult/ConsultLayout";

export const SERVICE_LABEL = { labo: "Laboratoire", soins: "Soins infirmiers", pharmacie: "Pharmacie" };
const QUICK = ["D'accord", "Non, garder le produit prescrit", "Appelez-moi"];

const lineText = (l) => [l.name, l.posology, l.dose, l.duration, l.quantity, (l.times || []).map((t) => `${parseInt(t, 10)} h ${t.slice(3)}`).join(", ")].filter(Boolean).join(" · ");

// Proposition d'équivalent de la pharmacie : le médecin accepte ou garde le produit prescrit.
const Proposals = ({ r, onChange, testId }) => {
  const [busy, run] = useBusy();
  const [err, setErr] = useState("");
  if (!r.proposals?.length) return null;
  const decide = (pr, decision) => run(() => api.post(`/clinic/requests/${r.id}/lines/${pr.line_id}/equivalent`, { decision })
    .then(({ data }) => { toast.success(decision === "accept" ? "Équivalent accepté : ordonnance mise à jour, pharmacie prévenue" : "Produit prescrit gardé, pharmacie prévenue"); setErr(""); onChange(data); })
    .catch((e) => setErr(errText(e))));
  return <div className="space-y-2" data-testid={`${testId}-proposals`}>
    {r.proposals.map((pr) => <div key={pr.id} className="rounded-xl border-2 border-[#7FA6F0] bg-[#EEF3FC] p-3 space-y-2" data-testid={`${testId}-proposal-${pr.line_id}`}>
      <p className="text-sm text-[#0B3A5C]"><b>Proposition de la pharmacie</b> ({pr.by_name}, {fmtDateTime(pr.at)}) : <b>{pr.product}</b> à la place de <b>{pr.line_name}</b>{pr.reason && `. Raison : ${pr.reason}`}</p>
      {pr.state === "pending" ? <div className="flex flex-wrap gap-2">
        <ConfirmBtn disabled={busy} onConfirm={() => decide(pr, "accept")} data-testid={`${testId}-accept-${pr.line_id}`} title="Accepter l'équivalent ?" ok="Accepter"
          text={`L'ordonnance passe à une nouvelle version avec ${pr.product}. L'ancienne version est conservée et la pharmacie est prévenue.`}>Accepter l&apos;équivalent</ConfirmBtn>
        <Btn kind="ghost" disabled={busy} onClick={() => decide(pr, "keep")} data-testid={`${testId}-keep-${pr.line_id}`}>Garder le produit prescrit</Btn></div>
        : <p className="text-[13px] font-semibold text-[#1F5FD1]" data-testid={`${testId}-proposal-state-${pr.line_id}`}>{pr.state_label}{pr.decided_by_name && ` par ${pr.decided_by_name}, ${fmtDateTime(pr.decided_at)}`}</p>}
    </div>)}
    <ErrorText>{err}</ErrorText>
  </div>;
};

// Carte d'une demande : lignes, statut, commentaires, réponses rapides et actions.
export const RequestCard = ({ r, onChange, actions, quick, quickTexts, testId, examLabel = false }) => {
  const [text, setText] = useState("");
  const [err, setErr] = useState("");
  const [busy, run] = useBusy();
  const post = (t) => run(() => api.post(`/clinic/requests/${r.id}/comments`, { text: t }).then(({ data }) => { setText(""); setErr(""); toast.success("Commentaire envoyé"); onChange(data); }).catch((e) => setErr(errText(e))));
  return (
    <Card testId={testId} className="space-y-2.5">
      <div className="flex flex-wrap items-center gap-2">
        <p className="flex-1 min-w-[180px] font-heading font-bold text-[#0B3A5C]">{SERVICE_LABEL[r.service]} · {examLabel && r.exam_number ? `N° d'examen ${r.exam_number}` : `n° ${r.tracking_number}`}{r.priority === "urgente" && <span className="ml-2 rounded-full px-2 py-0.5 text-[12px] bg-[#0B3A5C] text-white">Urgente</span>}</p>
        <span className="rounded-full px-2.5 py-1 text-[12.5px] font-semibold bg-[#E8EEF9] text-[#1A52B8]" data-testid={`${testId}-status`}>{r.status_label}</span>
      </div>
      <ul className="text-[13.5px] text-[#34506B] space-y-1">{r.lines.map((l) => <li key={l.id}>{lineText(l)}{l.equivalent_of && <span className="ml-1.5 text-[12.5px]">(équivalent de {l.equivalent_of})</span>}{l.off_list && <span className="ml-1.5 text-[12.5px] font-semibold text-[#1F5FD1]">À préciser</span>}</li>)}</ul>
      {r.note && <p className="text-[13px] text-[#34506B]">Consigne : {r.note}</p>}
      {quick && <Proposals r={r} onChange={onChange} testId={testId} />}
      {r.comments.map((c) => <p key={c.id} className={`text-[13px] rounded-xl px-3 py-2 ${c.from_service ? "bg-[#EEF3FC] text-[#0B3A5C]" : "bg-[#F4F6F8] text-[#34506B]"}`}><b>{c.by_name}</b> ({c.role}), {fmtDateTime(c.at)} : {c.text}</p>)}
      {(quick || quickTexts) && <div className="flex flex-wrap gap-1.5">{(quickTexts || QUICK).map((q, qi) => <button key={q} type="button" disabled={busy} onClick={() => post(q)} className={CHIP} data-testid={`${testId}-quick-${qi}`}>{q}</button>)}</div>}
      <div className="flex gap-2"><input aria-label="Commentaire" className={INPUT} value={text} onChange={(e) => setText(e.target.value)} placeholder="Écrire un commentaire" data-testid={`${testId}-comment`} />
        <Btn disabled={!text.trim() || busy} onClick={() => post(text.trim())} data-testid={`${testId}-comment-send`}>{busy ? "Envoi…" : "Envoyer"}</Btn></div>
      {actions}
      <ErrorText>{err}</ErrorText>
    </Card>
  );
};

// Retours des services : résultats validés du labo, soins faits ou non réalisés, médicaments délivrés (partielle ou substitution).
const DISP = { partiel: "Délivrance partielle", indisponible: "Non délivré" };
const Head = ({ children, right, testId }) => <div className="flex flex-wrap items-center gap-2 pt-4 pb-2 border-b border-[#EEF2F6]" data-testid={testId}><p className="flex-1 min-w-[160px] font-semibold">{children}</p>{right}</div>;
const Tag = ({ red, children }) => <span className={`rounded-full px-2.5 py-1 text-[12.5px] font-semibold ${red ? "bg-[#FDE8E8] text-[#B42318]" : "bg-[#E6F6EC] text-[#166534]"}`}>{children}</span>;
const ref = (x) => [x.ref_low, x.ref_high].filter(Boolean).join("–");

const LabReturns = ({ visitId }) => {
  const { data } = useLoad(() => api.get(`/clinic/visits/${visitId}/results`).then((r) => r.data.items), [visitId], 30000);
  return (data || []).map((r) => { const v = r.versions[r.versions.length - 1]; if (!v) return null; const off = v.rows.filter((x) => x.flag || x.critical).length;
    return <div key={r.id} data-testid={`returns-lab-${r.id}`}>
      <Head right={off > 0 && <Tag red>{off} valeur{off > 1 ? "s" : ""} hors normes</Tag>}>Laboratoire · validé {fmtTime(v.visa_at)}{v.corrected ? " (corrigé)" : ""}</Head>
      <div className="overflow-x-auto"><table className="w-full text-sm min-w-[420px]"><thead><tr className="text-left text-[12.5px] text-[#5B6E85]"><th className="py-2 font-semibold">Test</th><th className="font-semibold">Résultat</th><th className="font-semibold">Unité</th><th className="font-semibold">Référence</th></tr></thead>
        <tbody>{v.rows.map((x, i) => { const bad = x.flag || x.critical; return <tr key={i} className="border-t border-[#EEF2F6]" data-testid={`returns-lab-row-${i}`}><td className="py-2 pr-2">{x.analyte}</td>
          <td className={`pr-2 font-semibold ${bad ? "text-[#B42318]" : ""}`}>{x.value}{x.flag === "haut" ? " ↑" : x.flag === "bas" ? " ↓" : ""}{x.critical ? " · critique" : ""}</td><td className="pr-2 text-[#5B6E85]">{x.unit}</td><td className="text-[#5B6E85]">{ref(x)}</td></tr>; })}</tbody></table></div>
      {v.critical_reason && <p className="text-[13px] text-[#B42318] mt-1">Valeur critique confirmée : {v.critical_reason}</p>}
      <PhotoList rid={r.id} photos={r.photos} />
    </div>; });
};

const Summary = ({ data, visitId }) => {
  const care = data.filter((r) => r.service === "soins").flatMap((r) => (r.doses || []).map((d) => ({ ...d, name: r.lines.find((l) => l.id === d.line_id)?.name })));
  const meds = data.filter((r) => r.service === "pharmacie").flatMap((r) => r.lines.map((l) => ({ ...l, d: (r.dispensing || {})[l.id] })).filter((l) => l.d || l.equivalent_of));
  const ph = data.find((r) => r.service === "pharmacie" && meds.length);
  const phAt = ph && (ph.history || []).slice(-1)[0]?.at;
  return <div className={`${card} px-5 pb-5 pt-1 min-w-0`} data-testid="returns-summary">
    <p className="text-base font-semibold pt-4">Retours des services</p>
    {data.some((r) => r.service === "labo" && r.status === "prete") && <LabReturns visitId={visitId} />}
    {data.filter((r) => r.service === "labo" && r.status === "non_faite").map((r) => <div key={r.id} data-testid={`returns-lab-undone-${r.id}`}><Head right={<Tag red>Non réalisée</Tag>}>Laboratoire · {r.lines.map((l) => l.name).join(", ")}</Head>
      <p className="py-2 text-sm text-[#B42318] font-semibold">Analyse non réalisée{r.undone_reason ? `, motif : ${r.undone_reason}` : ""} · non facturée</p></div>)}
    {care.length > 0 && <><Head right={care.some((d) => d.status === "non_fait") && <Tag red>Soin non réalisé</Tag>}>Soins infirmiers</Head>
      {care.map((d, i) => <div key={i} className={`flex flex-wrap justify-between gap-2 py-2 border-t border-[#EEF2F6] first:border-0 text-sm ${d.status === "non_fait" ? "text-[#B42318] font-semibold" : ""}`} data-testid={`returns-dose-${i}`}>
        <span>{d.name}{d.time !== "unique" && ` (${d.time})`}</span><span>{d.status === "fait" ? "Réalisé" : `Non réalisé, motif : ${d.reason}`} · {d.by_name} · {fmtTime(d.at)}</span></div>)}</>}
    {meds.length > 0 && <><Head right={<Tag red={meds.some((l) => ["partial", "partiel", "partielle", "indisponible", "substitue"].includes(l.d?.state))}>{meds.some((l) => ["partial", "partiel", "partielle", "indisponible", "substitue"].includes(l.d?.state)) ? "Délivrance partielle" : "Délivré"}</Tag>}>Pharmacie{phAt ? ` · ${fmtTime(phAt)}` : ""}</Head>
      {meds.map((l) => <div key={l.id} className="flex flex-wrap justify-between gap-2 py-2 border-t border-[#EEF2F6] first:border-0 text-sm" data-testid={`returns-med-${l.id}`}>
        <span>{l.name}{l.equivalent_of && ` (substitution de ${l.equivalent_of})`}</span><span className="text-[#5B6E85]">{l.d?.state === "substitue" ? `Substitué par ${l.d.equivalent} (${l.d.delivered}), motif : ${l.d.reason}` : l.d?.state === "indisponible" ? `Non délivré${l.d.reason ? `, motif : ${l.d.reason}` : ""}` : DISP[l.d?.state] || (l.d?.delivered ? `${l.d.delivered} délivré${Number(l.d.delivered) > 1 ? "s" : ""}` : "À délivrer")}</span></div>)}</>}
  </div>;
};

// Onglet « Retours des services » du médecin, mis à jour toutes les 15 s.
export const ServiceReturns = ({ visitId }) => {
  const { data, err, load } = useLoad(() => api.get(`/clinic/visits/${visitId}/requests`).then((r) => r.data.items), [visitId], 15000);
  const [busy, run] = useBusy();
  const [aerr, setAerr] = useState("");
  if (!data) return <Waiting data={data} err={err} load={load} />;
  const cancel = (r) => run(() => api.post(`/clinic/requests/${r.id}/cancel`).then(() => { toast.success("Demande annulée"); setAerr(""); load(); }).catch((e) => setAerr(errText(e))));
  if (!data.length) return <Empty testId="returns-empty" title="Aucune demande envoyée aux services pour cette visite." hint="Prescrivez des analyses, des soins ou des médicaments dans l'onglet « Prescriptions »." />;
  return (
    <div className="space-y-4" data-testid="service-returns">
      <ErrorText testId="returns-error">{aerr || err}</ErrorText>
      <Summary data={data} visitId={visitId} />
      <p className="text-sm font-semibold text-[#34506B] pt-1">Demandes et échanges avec les services</p>
      {data.map((r) => <RequestCard key={r.id} r={r} quick testId={`return-${r.service}`} onChange={load}
        actions={r.status === "recue" && <ConfirmBtn kind="ghost" disabled={busy} onConfirm={() => cancel(r)} data-testid={`return-cancel-${r.service}`} title="Annuler cette demande ?" ok="Annuler la demande"
          text="Le service ne recevra plus cette demande. Pour la refaire, il faudra un nouvel envoi.">Annuler ce qui n&apos;est pas encore fait</ConfirmBtn>} />)}
    </div>
  );
};
