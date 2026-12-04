import { useEffect, useState } from "react";
import { toast } from "sonner";
import api from "@/lib/api";
import { errText, fmtTime } from "@/lib/clinic";
import { Btn, ErrorText } from "@/components/clinic/ClinicUi";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { LabColumn, CareColumn, RxColumn } from "@/components/clinic/PrescribeColumns";
import { SERVICE_LABEL } from "@/components/clinic/ServiceReturns";
import { printSheet } from "@/components/clinic/CatalogSearch";
import { downloadPrescriptionPDF } from "@/lib/prescriptionPdf";

const viewRx = async (id) => { try { await downloadPrescriptionPDF((await api.get(`/prescriptions/${id}/document`)).data); } catch (e) { toast.error(errText(e)); } };

const newKey = () => (window.crypto?.randomUUID ? window.crypto.randomUUID() : `${Date.now()}-${Math.random()}`);
const EMPTY = { lab: { items: [], priority: "normale", note: "", clinical_info: "", urgent_reason: "" }, care: { items: [], priority: "normale", note: "" }, rx: { items: [], priority: "normale", note: "", dispense_internal: true, renewals: 0 } };
const REASONS = ["Allergie ancienne non confirmée", "Pas d'alternative", "Autre raison médicale"];
const SVC = { labo: "le laboratoire", soins: "les infirmiers", pharmacie: "la pharmacie" };
const pl = (n, one, many) => `${n} ${n > 1 ? many : one}`;

const AllergyDialog = ({ info, onRemove, onConfirm, onClose }) => {
  const [reason, setReason] = useState("");
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-md" data-testid="allergy-dialog">
        <DialogHeader><DialogTitle className="font-heading text-[#0B3A5C]">Allergie connue</DialogTitle></DialogHeader>
        <p className="text-sm text-[#B42318] border border-[#F3B4B4] bg-[#FDE8E8] rounded-xl px-3 py-2" data-testid="allergy-message">{info.message}</p>
        <div className="flex flex-wrap gap-2">{info.drugs.map((d) => <Btn key={d} kind="ghost" onClick={() => onRemove(d)} data-testid={`allergy-remove-${d}`}>Retirer {d}</Btn>)}</div>
        <p className="text-[13px] font-semibold text-[#34506B]">Confirmer quand même : motif obligatoire</p>
        <div className="flex flex-col gap-1.5">{REASONS.map((r) => <label key={r} className="flex items-center gap-2 text-sm text-[#34506B]"><input type="radio" name="reason" checked={reason === r} onChange={() => setReason(r)} data-testid={`allergy-reason-${REASONS.indexOf(r)}`} />{r}</label>)}</div>
        <Btn disabled={!reason} onClick={() => onConfirm(reason)} data-testid="allergy-confirm">Confirmer quand même</Btn>
      </DialogContent>
    </Dialog>
  );
};

// Suivi des demandes : état de chaque service avec l'heure, soins non réalisés en rouge.
const Tracking = ({ reqs, onReturns }) => {
  if (!reqs.length) return null;
  return <div className="flex flex-wrap items-center gap-2 text-[13px] rounded-2xl border border-[#E3E9F0] bg-white px-4 py-3" data-testid="send-tracking"><b className="text-[#0B3A5C]">Suivi des demandes :</b>
    {reqs.map((r) => { const last = (r.history || []).slice(-1)[0]; return <span key={r.id} className="rounded-lg px-2 py-0.5 bg-[#E8EEF9] text-[#1A52B8] font-semibold">{SERVICE_LABEL[r.service]} · {r.status_label}{last?.at && ` ${fmtTime(last.at)}`}</span>; })}
    {reqs.flatMap((r) => (r.doses || []).filter((d) => d.status === "non_fait").map((d, i) => <span key={`${r.id}-${i}`} className="rounded-lg px-2 py-0.5 bg-[#FDE8E8] text-[#B42318] font-semibold">Soin non réalisé : {d.reason}</span>))}
    {reqs.some((r) => r.status !== "recue") && <button type="button" onClick={onReturns} className="font-semibold text-[#1F5FD1] underline" data-testid="send-see-returns">Voir les retours des services</button>}</div>;
};

const Pill = ({ n, empty, label, to, testId }) => <span className={`rounded-lg px-2.5 py-1 text-[12.5px] font-semibold ${n ? "bg-[#E8EEF9] text-[#1A52B8]" : "bg-[#EEF2F6] text-[#8A99AB]"}`} data-testid={testId}>{n ? label : empty} → {to}</span>;

export const Prescribe = ({ data, reqs = [], onSent, onReturns, onPrev, left = "md:left-64" }) => {
  const v = data.visit;
  const [st, setSt] = useState(() => { const s = data.draft ? { ...EMPTY, ...data.draft } : EMPTY; return { ...s, lab: { ...EMPTY.lab, ...s.lab, clinical_info: s.lab.clinical_info || v.motif || "" } }; });
  const [panels, setPanels] = useState([]);
  const [frequent, setFrequent] = useState([]);
  const [tab, setTab] = useState("lab");
  const [key, setKey] = useState(newKey);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [allergy, setAllergy] = useState(null);
  const [done, setDone] = useState(null);
  useEffect(() => {
    api.get("/clinic/catalog/panel").then(({ data: d }) => setPanels(d.items)).catch(() => {});
    api.get("/clinic/catalog/lab").then(({ data: d }) => setFrequent(d.items)).catch(() => {});
  }, []);
  const m = data.modules;
  const n = { lab: st.lab.items.length, care: m.nursing ? st.care.items.length : 0, rx: st.rx.items.length };
  const urgentMissing = n.lab > 0 && st.lab.priority === "urgente" && !st.lab.urgent_reason?.trim();
  const send = async (override) => {
    setErr(""); setBusy(true);
    try {
      const note = [st.lab.priority === "urgente" && `Urgent : ${st.lab.urgent_reason.trim()}`, st.lab.note].filter(Boolean).join(" · ");
      const body = { idempotency_key: key, lab: { ...st.lab, note }, care: m.nursing ? st.care : EMPTY.care, rx: st.rx, ...(override ? { allergy_override: override } : {}) };
      const { data: r } = await api.post(`/clinic/visits/${v.id}/orders`, body);
      setAllergy(null); setDone(r); setSt(EMPTY); setKey(newKey());
      const header = { name: data.clinic_name, address: data.clinic_address };
      if (r.printed?.labo) printSheet("Demande d'analyses", header, v.patient_name, r.printed.labo.map((l) => ({ name: l.name })));
      if (r.printed?.pharmacie && r.prescription) viewRx(r.prescription.id);
      onSent();
    } catch (e) {
      const d = e.response?.data?.detail;
      if (d?.code === "ALLERGY") setAllergy(d); else setErr(errText(e));
    } finally { setBusy(false); }
  };
  const draft = () => api.post(`/clinic/visits/${v.id}/orders`, { idempotency_key: newKey(), draft: true, ...st }).then(() => toast.success("Brouillon enregistré")).catch((e) => setErr(errText(e)));
  const cols = {
    lab: <LabColumn lab={st.lab} setLab={(lab) => setSt({ ...st, lab })} panels={panels} frequent={frequent} recent={data.recent_labs} enabled={m.lab} />,
    care: m.nursing && <CareColumn care={st.care} setCare={(care) => setSt({ ...st, care })} />,
    rx: <RxColumn rx={st.rx} setRx={(rx) => setSt({ ...st, rx })} enabled={!!m.pharmacy} allergies={data.allergies} />,
  };
  const tabs = [["lab", "Analyses", n.lab], ...(m.nursing ? [["care", "Protocole", n.care]] : []), ["rx", "Ordonnance", n.rx]];
  return (
    <div className="space-y-4" data-testid="prescribe">
      <div className="bg-white border border-[#E3E9F0] rounded-2xl shadow-[0_1px_2px_rgba(11,58,92,.04),0_6px_18px_rgba(11,58,92,.04)] p-4 md:p-5 space-y-4">
      <div><p className="text-lg font-semibold text-[#0B3A5C]">Prescriptions</p><p className="text-[13.5px] text-[#5B6E85]">Envoyez seulement ce qui est utile : chaque service reçoit sa demande.</p></div>
      {done && <div className="rounded-2xl border border-[#7FA6F0] bg-[#EEF3FC] px-4 py-3 text-sm text-[#0B3A5C]" data-testid="send-confirm">
        <p className="font-semibold">Envoi effectué</p>
        {done.sent.map((s) => <p key={s.request_id}>{s.count} ligne(s) envoyée(s) vers {SVC[s.service]}</p>)}
        {done.prescription && <p data-testid="send-rx">Ordonnance {done.prescription.code} signée <button type="button" className="ml-1 font-semibold text-[#1F5FD1]" onClick={() => viewRx(done.prescription.id)} data-testid="send-rx-view">Voir</button></p>}
        {Object.keys(done.printed || {}).map((s) => <p key={s}>{s === "labo" ? "Analyses imprimées pour un labo extérieur" : "Ordonnance à remettre au patient"}</p>)}
      </div>}
      <div className="flex lg:hidden gap-2" role="tablist" data-testid="rx-tabs">{tabs.map(([k, l, c]) => <button key={k} type="button" role="tab" aria-selected={tab === k} onClick={() => setTab(k)}
        className={`flex-1 min-h-[44px] rounded-xl text-[13px] font-semibold border-[1.5px] ${tab === k ? "bg-[#0B3A5C] border-[#0B3A5C] text-white" : "bg-white border-[#C4D2E4] text-[#34506B]"}`} data-testid={`rx-tab-${k}`}>{l} ({c})</button>)}</div>
      <div className={`grid gap-4 items-stretch ${m.nursing ? "lg:grid-cols-3" : "lg:grid-cols-2"}`}>{tabs.map(([k]) => <div key={k} className={`${tab === k ? "" : "hidden"} lg:block min-w-0`}>{cols[k]}</div>)}</div>
      </div>
      <ErrorText testId="send-error">{err}</ErrorText>
      <Tracking reqs={reqs} onReturns={onReturns} />
      <div className={`fixed bottom-[calc(56px+env(safe-area-inset-bottom))] md:bottom-0 left-0 ${left} right-0 z-30 bg-white border-t border-[#E3E9F0] px-3 sm:px-5 py-2.5 space-y-2`} data-testid="send-bar">
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex-1 min-w-[220px] hidden sm:flex flex-wrap gap-1.5" data-testid="send-summary">
            <Pill n={n.lab} empty="Aucune analyse" label={pl(n.lab, "analyse", "analyses")} to={m.lab ? "Laboratoire" : "Labo extérieur"} testId="pill-lab" />
            {m.nursing && <Pill n={n.care} empty="Aucune prise" label={pl(n.care, "soin", "soins")} to="Infirmiers" testId="pill-care" />}
            <Pill n={n.rx} empty="Aucun médicament" label={pl(n.rx, "médicament", "médicaments")} to={m.pharmacy && st.rx.dispense_internal ? "Pharmacie" : "Ordonnance imprimée"} testId="pill-rx" />
          </div>
          {onPrev && <Btn kind="ghost" className="hidden sm:inline-block" onClick={onPrev} data-testid="send-prev">← Diagnostic</Btn>}
          <Btn kind="ghost" onClick={draft} data-testid="send-draft">Enregistrer sans envoyer</Btn>
          <Btn disabled={busy || !(n.lab + n.care + n.rx) || urgentMissing} onClick={() => send()} data-testid="send-all">Valider et envoyer aux services</Btn>
        </div>
        {urgentMissing && <p className="text-[12.5px] text-[#B42318]">Indiquez la raison de l&apos;urgence pour le laboratoire.</p>}
      </div>
      {allergy && <AllergyDialog info={allergy} onClose={() => setAllergy(null)} onConfirm={send}
        onRemove={(d) => { setSt({ ...st, rx: { ...st.rx, items: st.rx.items.filter((x) => x.name !== d) } }); setAllergy(null); }} />}
    </div>
  );
};
