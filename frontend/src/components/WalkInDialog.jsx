import { useEffect, useState } from "react";
import { Loader2, UserPlus, KeyRound, Search } from "lucide-react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { BirthDateField } from "@/components/BirthDateField";
import { PhoneField } from "@/components/PhoneAuth";
import { getCountryCallingCode } from "libphonenumber-js";

const e164 = (country, v) => (v ? `+${getCountryCallingCode(country)}${v.replace(/\D/g, "").replace(/^0+/, "")}` : "");
import { EmergencyAccess } from "@/components/EmergencyAccess";
import { ConsentCheck, useConsentState } from "@/components/ConsentCheck";

const OralWalkin = ({ patient, doctorId, onDone }) => {
  const state = useConsentState(doctorId || "me", patient.id);
  const [ok, setOk] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  if (!state) return null;
  const go = async () => {
    setBusy(true); setErr("");
    try { const { data } = await api.post("/walkin/oral", { patient_id: patient.id, doctor_id: doctorId, oral_consent: true }); onDone(data); }
    catch (e) { setErr(formatApiErrorDetail(e.response?.data?.detail)); } finally { setBusy(false); }
  };
  return (
    <div className="space-y-2 border-t border-[#E2E8F0] pt-3" data-testid="walkin-oral">
      <label className="flex items-center gap-2.5 min-h-[44px] text-sm font-semibold text-[#0B3A5C] cursor-pointer"><input type="checkbox" checked={ok} onChange={(e) => setOk(e.target.checked)} className="w-5 h-5 accent-[#1F5FD1]" data-testid="walkin-oral-check" />Le patient est présent et donne son accord</label>
      <Button type="button" onClick={go} disabled={!ok || busy} className="w-full min-h-[48px] bg-[#1F5FD1]" data-testid="walkin-oral-submit">
        {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : "Enregistrer l'arrivée"}</Button>
      {err && <p className="text-sm text-[#C92A2A]" data-testid="walkin-oral-error">{err}</p>}
    </div>
  );
};

const EMPTY = { first_name: "", last_name: "", birth_date: "", birth_date_approx: false, phone: "", country: "GN", email: "", sex: null };

const NewForm = ({ form, setForm, busy, onSubmit }) => {
  const upd = (k) => (e) => setForm({ ...form, [k]: e.target.value });
  return (
    <form onSubmit={onSubmit} className="space-y-3">
      <div className="grid grid-cols-2 gap-2">
        <div><Label>Prénom</Label><Input value={form.first_name} onChange={upd("first_name")} required className="h-11" data-testid="walkin-first-name" /></div>
        <div><Label>Nom</Label><Input value={form.last_name} onChange={upd("last_name")} required className="h-11" data-testid="walkin-last-name" /></div>
      </div>
      <div><Label>Date de naissance</Label><BirthDateField value={form.birth_date} onChange={(v) => setForm((f) => ({ ...f, birth_date: v }))} approx={form.birth_date_approx} onApprox={(a) => setForm((f) => ({ ...f, birth_date_approx: a }))} testId="walkin-birth" /></div>
      <div><Label>Téléphone</Label><PhoneField value={form.phone} country={form.country} onChange={(v) => setForm((f) => ({ ...f, phone: v }))} onCountry={(c) => setForm((f) => ({ ...f, country: c, phone: "" }))} testId="walkin-phone" /></div>
      <div><Label>Sexe</Label><div className="flex bg-[#E8EEF9] rounded-xl p-1 mt-1">{[["F", "Femme"], ["M", "Homme"]].map(([k, l]) => <button key={k} type="button" onClick={() => setForm((f) => ({ ...f, sex: k }))} className={`flex-1 min-h-[36px] rounded-full text-[13.5px] font-semibold ${form.sex === k ? "bg-[#0B3A5C] text-white" : "bg-white text-[#0B3A5C]"}`} data-testid={`walkin-sex-${k}`}>{l}</button>)}</div></div>
      <div><Label>E-mail (facultatif)</Label><Input type="email" value={form.email} onChange={upd("email")} className="h-11" data-testid="walkin-email" /></div>
      <Button type="submit" disabled={busy || !form.birth_date} className="w-full min-h-[48px] bg-[#1F5FD1] hover:bg-[#1A52B8]" data-testid="walkin-submit">
        {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <><UserPlus className="w-4 h-4 mr-1" />Créer le patient et enregistrer l&apos;arrivée</>}
      </Button>
    </form>
  );
};

const PhoneStep = ({ phone, setPhone, busy, onSubmit, notFound, onCreate }) => (
  <form onSubmit={onSubmit} className="space-y-3" data-testid="walkin-phone-step">
    <div><Label>Téléphone du patient</Label><PhoneField value={phone.v} country={phone.c} onChange={(v) => setPhone({ ...phone, v })} onCountry={(c) => setPhone({ c, v: "" })} testId="walkin-lookup-phone" /></div>
    <Button type="submit" disabled={busy || phone.v.replace(/\D/g, "").length < 6} className="w-full min-h-[48px] bg-[#1F5FD1] hover:bg-[#184FB0]" data-testid="walkin-lookup-submit">
      {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <><Search className="w-4 h-4 mr-1" />Rechercher</>}
    </Button>
    {notFound && <div className="rounded-xl bg-[#F4F6F8] p-3 space-y-2" data-testid="walkin-not-found"><p className="text-sm text-[#0B3A5C]">Aucun patient avec ce numéro exact.</p>
      <Button type="button" variant="outline" onClick={onCreate} className="w-full min-h-[44px] border-[#1F5FD1] text-[#1F5FD1]" data-testid="walkin-create"><UserPlus className="w-4 h-4 mr-1" />Créer un nouveau patient</Button></div>}
    <button type="button" onClick={onCreate} className="text-sm text-[#1F5FD1] underline min-h-[44px]" data-testid="walkin-skip-lookup">Le patient n&apos;a pas de téléphone : créer directement</button>
  </form>
);

const CodeStep = ({ patient, sent, code, setCode, busy, onSend, onVerify, error }) => (
  <div className="space-y-3" data-testid="walkin-existing">
    <p className="text-sm text-[#1A2E26]">Patient déjà inscrit : <b data-testid="walkin-existing-name">{patient.name}</b>{patient.name?.endsWith(".") ? "" : "."} Pour prouver sa présence, un code lui est envoyé par e-mail (il le voit aussi dans son application DocSoins).</p>
    <Button type="button" variant="outline" onClick={onSend} disabled={busy} className="w-full min-h-[48px] border-[#0A6E4F] text-[#0A6E4F]" data-testid="walkin-send-code">
      <KeyRound className="w-4 h-4 mr-1" />{sent ? "Renvoyer un code" : "Envoyer le code au patient"}
    </Button>
    {sent && (
      <div className="space-y-2">
        <p className="text-xs text-[#5A6E65]" data-testid="walkin-code-sent">{sent.delivery === "simulated" ? "Code envoyé (SMS SIMULÉ, clés SMS non configurées). Visible dans l'application du patient." : "Code envoyé. Valable 10 minutes."}</p>
        <Input value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))} inputMode="numeric" placeholder="Code à 6 chiffres" className="h-12 text-center font-mono-num text-lg tracking-[0.4em]" data-testid="walkin-code-input" />
        <Button type="button" onClick={onVerify} disabled={busy || code.length !== 6} className="w-full min-h-[48px] bg-[#0A6E4F] hover:bg-[#00432A]" data-testid="walkin-verify">
          {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : "Valider le code"}
        </Button>
      </div>
    )}
    {error && <p className="text-sm text-[#C92A2A]" data-testid="walkin-error">{error}</p>}
  </div>
);

// Accueil sans rendez-vous : nouveau patient → RDV « Arrivé » ; patient connu → code de présence.
export const WalkInDialog = ({ open, onOpenChange, doctorId, doctorName, patient: initial, canEmergency, onDone }) => {
  const [form, setForm] = useState(EMPTY);
  const [existing, setExisting] = useState(null);
  const [sent, setSent] = useState(null);
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [urgent, setUrgent] = useState(false);
  const [step, setStep] = useState("phone");
  const [phone, setPhone] = useState({ c: "GN", v: "" });
  const [notFound, setNotFound] = useState(false);
  useEffect(() => {
    if (!open) return;
    setForm(EMPTY); setExisting(initial || null); setSent(null); setCode(""); setError(""); setUrgent(false); setStep("phone"); setPhone({ c: "GN", v: "" }); setNotFound(false);
  }, [open, initial]);
  const lookup = (e) => { e.preventDefault(); run(async () => {
    try { const { data } = await api.get("/patients/lookup", { params: { phone: e164(phone.c, phone.v) } }); if (data.patient) setExisting(data.patient); else setNotFound(true); }
    catch (err) { setError(formatApiErrorDetail(err.response?.data?.detail)); }
  }); };
  const toCreate = () => { setForm({ ...EMPTY, phone: phone.v, country: phone.c }); setStep("new"); setError(""); };

  const finish = (data, msg) => { toast.success(msg); onOpenChange(false); onDone(data); };
  const run = async (fn) => { setBusy(true); setError(""); try { await fn(); } finally { setBusy(false); } };
  const submit = (e) => { e.preventDefault(); run(async () => {
    try { const { data } = await api.post("/walkin/new", { first_name: form.first_name, last_name: form.last_name, birth_date: form.birth_date, birth_date_approx: form.birth_date_approx, phone: e164(form.country, form.phone), email: form.email || null, sex: form.sex || null, doctor_id: doctorId }); finish(data, "Patient arrivé : rendez-vous « Sans rendez-vous » créé"); }
    catch (err) { const d = err.response?.data?.detail; if (d?.code === "PHONE_EXISTS") setExisting(d.patient); else setError(formatApiErrorDetail(d)); }
  }); };
  const send = () => run(async () => {
    try { const { data } = await api.post("/walkin/code", { patient_id: existing.id, doctor_id: doctorId }); setSent(data); setCode(""); }
    catch (err) { setError(formatApiErrorDetail(err.response?.data?.detail)); }
  });
  const verify = () => run(async () => {
    try { const { data } = await api.post("/walkin/verify", { patient_id: existing.id, doctor_id: doctorId, code }); finish(data, "Présence confirmée : rendez-vous « Sans rendez-vous » créé"); }
    catch (err) { setError(formatApiErrorDetail(err.response?.data?.detail)); }
  });

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[92vh] overflow-y-auto overflow-x-hidden grid-cols-[minmax(0,1fr)] [&>*]:min-w-0" data-testid="walkin-dialog">
        <DialogHeader><DialogTitle>Accueil sans rendez-vous{doctorName ? ` : ${doctorName}` : ""}</DialogTitle>
          {!existing && step === "phone" && <p className="text-[13.5px] text-[#5B6E85]">Cherchez d&apos;abord le patient par son téléphone, pour ne pas créer de doublon.</p>}</DialogHeader>
        {!existing && step === "phone" && <PhoneStep phone={phone} setPhone={(v) => { setPhone(v); setNotFound(false); }} busy={busy} onSubmit={lookup} notFound={notFound} onCreate={toCreate} />}
        {!existing && step === "new" && <NewForm form={form} setForm={setForm} busy={busy} onSubmit={submit} />}
        {!existing && step === "new" && <button type="button" onClick={() => setStep("phone")} className="text-sm text-[#1F5FD1] underline min-h-[44px]" data-testid="walkin-back-phone">Retour à la recherche par téléphone</button>}
        {!existing && error && <p className="text-sm text-[#C92A2A]" data-testid="walkin-error">{error}</p>}
        {existing && <CodeStep patient={existing} sent={sent} code={code} setCode={setCode} busy={busy} onSend={send} onVerify={verify} error={error} />}
        {existing && <OralWalkin patient={existing} doctorId={doctorId} onDone={(data) => finish(data, "Accord oral enregistré : arrivée enregistrée")} />}
        {existing && canEmergency && !urgent && (
          <button type="button" onClick={() => setUrgent(true)} className="text-sm text-[#8A5A00] underline min-h-[44px]" data-testid="walkin-no-phone">Le patient n&apos;a pas son téléphone ? Accès d&apos;urgence</button>
        )}
        {existing && urgent && <EmergencyAccess patientId={existing.id} message="Patient sans téléphone : indiquez le motif. L'accès (24 h) est journalisé et signalé au patient, puis son arrivée est enregistrée."
          onGranted={() => run(async () => {
            try { const { data } = await api.post("/walkin/emergency", { patient_id: existing.id }); finish(data, "Accès d'urgence ouvert : arrivée enregistrée"); }
            catch (err) { setError(formatApiErrorDetail(err.response?.data?.detail)); }
          })} />}
      </DialogContent>
    </Dialog>
  );
};
