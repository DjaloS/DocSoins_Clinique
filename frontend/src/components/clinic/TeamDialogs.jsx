import { useState } from "react";
import { toast } from "sonner";
import api from "@/lib/api";
import { errText } from "@/lib/clinic";
import { Btn, ErrorText, Field, INPUT } from "@/components/clinic/ClinicUi";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";

const Shell = ({ title, sub, onClose, testId, children }) => (
  <Dialog open onOpenChange={(o) => !o && onClose()}>
    <DialogContent className="max-w-lg" data-testid={testId}>
      <DialogHeader><DialogTitle className="font-heading text-[#0B3A5C]">{title}</DialogTitle>
        <DialogDescription className="text-[#34506B]">{sub}</DialogDescription></DialogHeader>
      {children}
    </DialogContent>
  </Dialog>
);

// Créer un compte : invitation par e-mail (valable 7 jours), la place est prise dès l'envoi.
export const InviteDialog = ({ services, service, isDirector, onClose, onDone }) => {
  const [f, setF] = useState({ name: "", email: "", phone: "", service, function: services.find((s) => s.key === service)?.functions[0] || "Administratrice", level: "agent" });
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const svc = services.find((s) => s.key === f.service);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const pick = (e) => { const s = services.find((x) => x.key === e.target.value); setF({ ...f, service: e.target.value, function: s ? s.functions[0] : "Administratrice" }); };
  const send = async () => {
    setErr(""); setBusy(true);
    try {
      const { data } = await api.post("/clinic/team/invite", f);
      toast.success(data.email_status === "sent" ? "Invitation envoyée par e-mail" : `Invitation enregistrée (e-mail : ${data.email_status})`);
      onDone();
    } catch (e) { setErr(errText(e)); } finally { setBusy(false); }
  };
  return (
    <Shell title="Créer un compte" sub="La personne reçoit un e-mail, choisit son mot de passe et son compte devient actif." onClose={onClose} testId="invite-dialog">
      <div className="grid sm:grid-cols-2 gap-3">
        <Field label="Nom complet"><input className={INPUT} value={f.name} onChange={set("name")} data-testid="invite-name" /></Field>
        <Field label="E-mail"><input className={INPUT} type="email" value={f.email} onChange={set("email")} data-testid="invite-email" /></Field>
        <Field label="Téléphone"><input className={INPUT} value={f.phone} onChange={set("phone")} data-testid="invite-phone" /></Field>
        <Field label="Service"><select className={INPUT} value={f.service} onChange={pick} data-testid="invite-service">
          {services.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}{isDirector && <option value="administratrice">Administratrice (direction)</option>}</select></Field>
        {svc && <Field label="Fonction"><select className={INPUT} value={f.function} onChange={set("function")} data-testid="invite-function">{svc.functions.map((x) => <option key={x}>{x}</option>)}</select></Field>}
        {svc && <Field label="Niveau"><select className={INPUT} value={f.level} onChange={set("level")} data-testid="invite-level"><option value="agent">Agent</option><option value="responsable">Responsable</option></select></Field>}
      </div>
      <ErrorText testId="invite-error">{err}</ErrorText>
      <Btn onClick={send} disabled={busy || f.name.length < 2 || !f.email.includes("@")} className="w-full" data-testid="invite-submit">{busy ? "Envoi…" : "Envoyer l'invitation"}</Btn>
    </Shell>
  );
};

export const SeatAskDialog = ({ s, onClose, onDone }) => {
  const [f, setF] = useState({ wanted: s.limit + 1, message: "" });
  const [err, setErr] = useState("");
  const send = () => api.post("/clinic/team/seat-requests", { service: s.key, wanted: Number(f.wanted), message: f.message })
    .then(() => { toast.success("Demande envoyée à DocSoins"); onDone(); }).catch((e) => setErr(errText(e)));
  return (
    <Shell title={`Demander une augmentation : ${s.label}`} sub={`Aujourd'hui : ${s.limit} place(s). DocSoins accepte, modifie ou refuse, et vous prévient.`} onClose={onClose} testId="seat-ask-dialog">
      <Field label="Nombre souhaité"><input className={INPUT} type="number" min={s.limit + 1} value={f.wanted} onChange={(e) => setF({ ...f, wanted: e.target.value })} data-testid="seat-ask-wanted" /></Field>
      <Field label="Message (facultatif)"><textarea className={`${INPUT} min-h-[80px] py-2`} maxLength={500} value={f.message} onChange={(e) => setF({ ...f, message: e.target.value })} data-testid="seat-ask-message" /></Field>
      <ErrorText testId="seat-ask-error">{err}</ErrorText>
      <Btn onClick={send} disabled={Number(f.wanted) <= s.limit} className="w-full" data-testid="seat-ask-submit">Envoyer la demande</Btn>
    </Shell>
  );
};
