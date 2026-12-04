import { useEffect, useRef, useState } from "react";
import { Loader2 } from "lucide-react";
import { toast } from "sonner";
import api from "@/lib/api";
import { titleName } from "@/lib/format";
import { maskDate } from "@/components/staff/NewApptPanel";
import { SidePanel, fieldCls, lblCls, btnPrimary, btnLine, frError, errBorder, FieldErr, ErrBox } from "@/components/staff/SidePanel";
import { CoverageFields, EMPTY_COVERAGE } from "@/components/clinic/CoverageFields";

const toIso = (v) => { const m = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(v || ""); return m ? `${m[3]}-${m[2]}-${m[1]}` : ""; };
const ageOf = (iso) => { if (!iso) return null; const b = new Date(`${iso}T12:00:00Z`); const n = new Date(); const a = n.getUTCFullYear() - b.getUTCFullYear() - (n.getUTCMonth() * 100 + n.getUTCDate() < b.getUTCMonth() * 100 + b.getUTCDate() ? 1 : 0); return a >= 0 && a < 130 ? a : null; };
const shortD = (iso) => new Date(`${iso}T12:00:00Z`).toLocaleDateString("fr-FR", { day: "numeric", month: "short", timeZone: "UTC" });
const EMPTY = { last_name: "", first_name: "", birth: "", approx: false, age: "", country: "+224", phone: "", sex: "", email: "", address: "" };

// Validation : un message par champ, dans l'ordre d'affichage.
const check = (f) => {
  const e = {};
  if (!f.last_name.trim()) e.last_name = "Saisissez le nom";
  if (!f.first_name.trim()) e.first_name = "Saisissez le prénom";
  if (f.approx) { if (!(Number(f.age) > 0 && Number(f.age) < 130)) e.birth = "Saisissez l'âge approximatif"; }
  else if (!toIso(f.birth) || ageOf(toIso(f.birth)) === null) e.birth = f.birth ? "Saisissez une date valide (JJ/MM/AAAA)" : "Saisissez la date de naissance";
  const d = f.phone.replace(/\s/g, "");
  if (!d) e.phone = "Saisissez le numéro de téléphone";
  else if (!/^\d{9}$/.test(d)) e.phone = "Le numéro doit contenir 9 chiffres";
  if (f.email && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(f.email)) e.email = "Saisissez une adresse e-mail valide";
  return e;
};

// Panneau « Patient sans rendez-vous » : création (ou patient existant) et arrivée en salle d'attente.
export const WalkInPanel = ({ doctorId, onClose, onDone }) => {
  const [f, setF] = useState(EMPTY);
  const [cov, setCov] = useState(EMPTY_COVERAGE);
  const [more, setMore] = useState(false);
  const [errs, setErrs] = useState({});
  const [dup, setDup] = useState(null);
  const [chosen, setChosen] = useState(null);
  const [fail, setFail] = useState("");
  const [busy, setBusy] = useState(false);
  const refs = useRef({});
  const set = (k, v) => { setF((x) => ({ ...x, [k]: v })); setErrs((x) => ({ ...x, [k]: undefined })); setFail(""); };
  const digits = f.phone.replace(/\s/g, "");
  useEffect(() => {
    setDup(null);
    if (!/^\d{9}$/.test(digits)) return;
    api.get("/patients/lookup", { params: { phone: `${f.country}${digits}` } }).then(({ data }) => setDup(data.patient)).catch(() => {});
  }, [digits, f.country]);
  const age = f.approx ? null : ageOf(toIso(f.birth));
  const done = (data, who) => { toast.success(`${titleName(data.patient?.name || who)} est en salle d'attente`); onDone(data); onClose(); };
  const submit = async () => {
    setFail("");
    if (chosen) {
      setBusy(true);
      try { const { data } = await api.post("/walkin/oral", { patient_id: chosen.id, doctor_id: doctorId, oral_consent: true }); done(data, chosen.name); }
      catch (e) { setFail(frError(e)); } finally { setBusy(false); }
      return;
    }
    const e = check(f);
    setErrs(e);
    const first = ["last_name", "first_name", "birth", "phone", "sex", "email"].find((k) => e[k]);
    if (first) { refs.current[first]?.focus(); return; }
    setBusy(true);
    const birth = f.approx ? `${new Date().getUTCFullYear() - Number(f.age)}-01-01` : toIso(f.birth);
    try {
      const { data } = await api.post("/walkin/new", { first_name: f.first_name.trim(), last_name: f.last_name.trim(), birth_date: birth, birth_date_approx: f.approx, phone: `${f.country}${digits}`, email: f.email.trim() || null, sex: f.sex || null, address: f.address.trim() || null, coverage: cov, doctor_id: doctorId });
      done(data, `${f.first_name} ${f.last_name}`);
    } catch (e2) {
      const d = e2.response?.data?.detail;
      if (d?.code === "PHONE_EXISTS") setDup(d.patient); else setFail(frError(e2));
    } finally { setBusy(false); }
  };
  const n = Object.values(errs).filter(Boolean).length;
  const inp = (k, extra = "") => `${fieldCls} mt-1.5 font-normal ${errBorder(errs[k])} ${extra}`;
  return (
    <SidePanel title="Patient sans rendez-vous" sub="Le patient est enregistré et placé en salle d'attente" onClose={onClose} testId="walkin-panel"
      footer={<><button type="button" onClick={onClose} className={btnLine} data-testid="walkin-cancel">Annuler</button>
        <button type="button" onClick={submit} disabled={busy} className={btnPrimary} data-testid="walkin-submit">{busy ? <Loader2 className="w-5 h-5 animate-spin mx-auto" /> : chosen ? "Enregistrer l'arrivée" : "Créer le patient et enregistrer l'arrivée"}</button></>}>
      <ErrBox testId="walkin-summary">{n > 0 && `${n} champ${n > 1 ? "s" : ""} à compléter avant d'enregistrer.`}</ErrBox>
      {chosen ? <div className="rounded-xl bg-[#EAF1FD] border-l-[3px] border-[#1F5FD1] px-3.5 py-3" data-testid="walkin-chosen"><b className="block">{titleName(chosen.name)}</b>
        <span className="text-[13px] text-[#34506B]">{[chosen.ds_code, chosen.last_visit && `dernière visite le ${shortD(chosen.last_visit)}`].filter(Boolean).join(" · ") || "Patient déjà enregistré"}</span>
        <button type="button" onClick={() => setChosen(null)} className="block mt-1.5 text-[13px] font-semibold text-[#1F5FD1]" data-testid="walkin-unchoose">Changer</button></div> : <>
        <div className="grid grid-cols-2 gap-2.5">
          <label className={lblCls}>Nom<input ref={(r) => { refs.current.last_name = r; }} value={f.last_name} onChange={(e) => set("last_name", e.target.value)} className={inp("last_name")} data-testid="walkin-last" /><FieldErr msg={errs.last_name} testId="walkin-err-last" /></label>
          <label className={lblCls}>Prénom<input ref={(r) => { refs.current.first_name = r; }} value={f.first_name} onChange={(e) => set("first_name", e.target.value)} className={inp("first_name")} data-testid="walkin-first" /><FieldErr msg={errs.first_name} testId="walkin-err-first" /></label>
        </div>
        <div><label className={lblCls}>{f.approx ? "Âge approximatif (ans)" : "Date de naissance"}
          <div className="relative">{f.approx ? <input ref={(r) => { refs.current.birth = r; }} value={f.age} onChange={(e) => set("age", e.target.value.replace(/\D/g, "").slice(0, 3))} inputMode="numeric" className={inp("birth")} data-testid="walkin-age" />
            : <input ref={(r) => { refs.current.birth = r; }} value={f.birth} onChange={(e) => set("birth", maskDate(e.target.value))} inputMode="numeric" placeholder="JJ/MM/AAAA" className={inp("birth")} data-testid="walkin-birth" />}
            {age !== null && <span className="absolute right-3 top-1/2 -translate-y-[calc(50%-3px)] rounded-full bg-[#E8EEF9] text-[#1F5FD1] text-[12px] font-bold px-2 py-0.5" data-testid="walkin-age-chip">{age} ans</span>}</div></label>
          <FieldErr msg={errs.birth} testId="walkin-err-birth" />
          <label className="mt-2 flex items-center gap-2 text-[13.5px]"><input type="checkbox" checked={f.approx} onChange={(e) => set("approx", e.target.checked)} className="w-4 h-4 accent-[#1F5FD1]" data-testid="walkin-approx" />Je ne connais pas la date exacte</label></div>
        <div><p className={lblCls}>Téléphone</p>
          <div className={`flex items-center rounded-xl border-[1.5px] border-[#C4D2E4] bg-white focus-within:border-[#1F5FD1] ${errBorder(errs.phone)}`}>
            <select value={f.country} onChange={(e) => set("country", e.target.value)} className="min-h-[41px] pl-3 pr-1 bg-transparent text-sm font-semibold border-r border-[#E3E9F0] focus:outline-none" data-testid="walkin-country"><option value="+224">GN +224</option><option value="+221">SN +221</option></select>
            <input ref={(r) => { refs.current.phone = r; }} value={f.phone} onChange={(e) => set("phone", e.target.value.replace(/[^\d\s]/g, "").slice(0, 13))} inputMode="numeric" placeholder="622 12 34 56" className="w-full min-h-[41px] rounded-xl px-3 text-[16px] md:text-sm focus:outline-none" data-testid="walkin-phone" /></div>
          <FieldErr msg={errs.phone} testId="walkin-err-phone" />
          {dup && <div className="mt-2.5 rounded-xl bg-[#EAF1FD] border-l-[3px] border-[#1F5FD1] px-3.5 py-3" data-testid="walkin-dup">
            <b className="block text-[14px]">Ce numéro appartient déjà à {titleName(dup.name).replace(/\.$/, "")}{dup.masked ? "." : ""}</b>
            {!dup.masked && <span className="block text-[13px] text-[#34506B]">{[dup.ds_code, dup.last_visit && `dernière visite le ${shortD(dup.last_visit)}`].filter(Boolean).join(" · ")}</span>}
            <button type="button" onClick={() => { setChosen(dup); setErrs({}); }} className="mt-2 min-h-[36px] px-3.5 rounded-xl border-[1.5px] border-[#1F5FD1] bg-white text-[13px] font-semibold text-[#1F5FD1]" data-testid="walkin-dup-pick">Choisir ce patient</button></div>}</div>
        <div><p className={lblCls}>Sexe <span className="font-normal text-[#8A9AAE]">(facultatif)</span></p>
          <div ref={(r) => { refs.current.sex = r; }} tabIndex={-1} className={`grid grid-cols-2 rounded-xl border-[1.5px] border-[#C4D2E4] overflow-hidden focus:outline-none ${errBorder(errs.sex)}`} data-testid="walkin-sex">
            {[["F", "Femme"], ["M", "Homme"]].map(([k, l]) => <button key={k} type="button" onClick={() => set("sex", k)} className={`min-h-[42px] text-sm font-semibold ${f.sex === k ? "bg-[#0B3A5C] text-white" : "bg-white"}`} data-testid={`walkin-sex-${k}`}>{l}</button>)}</div>
          <FieldErr msg={errs.sex} testId="walkin-err-sex" /></div>
        <label className={lblCls}>E-mail <span className="font-normal text-[#8A9AAE]">(facultatif)</span><input ref={(r) => { refs.current.email = r; }} value={f.email} onChange={(e) => set("email", e.target.value)} className={inp("email")} data-testid="walkin-email" /><FieldErr msg={errs.email} /></label>
        <label className={lblCls}>Adresse <span className="font-normal text-[#8A9AAE]">(facultatif)</span><input value={f.address} maxLength={200} onChange={(e) => set("address", e.target.value)} className={inp("address")} data-testid="walkin-address" /></label>
        <button type="button" onClick={() => setMore(!more)} className="text-[13px] font-semibold text-[#1F5FD1] min-h-[36px]" data-testid="walkin-more">{more ? "Moins d'informations" : "Plus d'informations"}</button>
        {more && <CoverageFields c={cov} setC={setCov} />}
      </>}
      <ErrBox testId="walkin-fail">{fail}</ErrBox>
    </SidePanel>
  );
};
