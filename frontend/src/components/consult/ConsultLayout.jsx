import { useEffect, useRef } from "react";
import { Check, Loader2 } from "lucide-react";
import { ageYears, weightKg } from "@/lib/posology";
import { titleName } from "@/lib/format";
import { STEPS } from "@/components/consult/PatientBanner";

export const card = "bg-white border border-[#E3E9F0] rounded-2xl shadow-[0_1px_2px_rgba(11,58,92,.04),0_6px_18px_rgba(11,58,92,.04)]";
export const pill = (on) => `min-h-[40px] px-[15px] rounded-full border text-[13.5px] font-semibold transition-colors ${on ? "bg-[#0B3A5C] border-[#0B3A5C] text-white" : "bg-white border-[#DCE4EE] text-[#0B3A5C] hover:border-[#7FA6F0]"}`;
export const btnPri = "inline-flex items-center justify-center gap-2 min-h-[44px] px-4 rounded-xl bg-[#1F5FD1] hover:bg-[#184FB0] text-white text-sm font-semibold whitespace-nowrap disabled:opacity-50 transition-colors";
export const btnGhost = "inline-flex items-center justify-center gap-2 min-h-[44px] px-4 rounded-xl border-[1.5px] border-[#C4D2E4] bg-white text-[#0B3A5C] text-sm font-semibold whitespace-nowrap transition-colors";
export const inp = "w-full min-h-[44px] rounded-xl border-[1.5px] border-[#C4D2E4] bg-white px-3.5 text-sm text-[#0B3A5C] focus:outline-none focus:border-[#1F5FD1] focus:shadow-[0_0_0_3px_rgba(31,95,209,.15)]";
export const Lbl = ({ children, className = "" }) => <p className={`text-[13px] font-semibold mb-2 ${className}`}>{children}</p>;

const initials = (n) => (n || "P").split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join("");
const SEX = { M: "homme", F: "femme" };
export const hhmm = (d) => `${d.getHours()} h ${String(d.getMinutes()).padStart(2, "0")}`;

export const allergyLine = (r) => (r.allergies?.length ? `allergie : ${r.allergies.join(", ").toLowerCase()}` : r.no_known_allergy ? "aucune allergie connue" : "allergies non renseignées");

// En-tête de la consultation : retour, patient, état de l'enregistrement.
export const TopBanner = ({ record, savedAt, saveFailed, onBack, noStatus = false }) => {
  const age = ageYears(record.patient_birth_date);
  const w = weightKg(record);
  const meta = [age !== null && `${age} an${age > 1 ? "s" : ""}`, SEX[record.sex], w && `${String(w).replace(".", ",")} kg`, allergyLine(record)].filter(Boolean).join(", ");
  return (
    <div className="flex flex-col gap-3" data-testid="consult-banner">
      {onBack && <button type="button" onClick={onBack} className="self-start text-sm font-semibold text-[#1F5FD1] min-h-[36px]" data-testid="consult-back-btn">← Retour</button>}
      <div className="flex flex-wrap items-center gap-3">
        <span className="w-[46px] h-[46px] shrink-0 rounded-full bg-[#E8EEF9] text-[#1F5FD1] text-[15px] font-semibold flex items-center justify-center" data-testid="consult-initials">{initials(titleName(record.patient_name))}</span>
        <div className="flex-[1_1_220px] min-w-0">
          <p className="text-lg font-semibold" data-testid="dmp-patient-name">{titleName(record.patient_name) || "Patient"}</p>
          <p className="text-[13.5px] text-[#5B6E85]" data-testid="consult-age-weight">{meta}</p>
        </div>
        {!noStatus && <span className={`inline-flex items-center rounded-full text-[12.5px] font-semibold px-2.5 py-1 whitespace-nowrap ${saveFailed ? "bg-[#FFF4DC] text-[#6E5110]" : "bg-[#E8EEF9] text-[#1A52B8]"}`} data-testid="consult-draft-status">
          {saveFailed ? "Non enregistré, nouvel essai…" : savedAt ? <span className="inline-flex items-center gap-1"><Check className="w-3.5 h-3.5" strokeWidth={3} />Enregistré à {hhmm(savedAt)}</span> : "Enregistrement automatique"}</span>}
      </div>
    </div>
  );
};

// Barre des 8 étapes : une seule ligne sur ordinateur, défilement latéral jusqu'à l'étape en cours sur téléphone.
export const StepTabs = ({ active, done, onGo, skipped = {}, steps = STEPS, badges = {} }) => {
  const ref = useRef(null);
  useEffect(() => {
    const el = ref.current?.querySelector(`[data-testid=consult-step-link-${active}]`);
    if (el && ref.current) ref.current.scrollTo({ left: Math.max(0, el.offsetLeft - 110), behavior: "smooth" });
  }, [active]);
  return (
    <nav ref={ref} className={`${card} relative px-3 py-2.5 overflow-x-auto no-scrollbar no-print`} data-testid="consult-steps">
      <div className="flex items-center flex-nowrap">
        {steps.map(([n, l], i) => {
          const cur = active === n;
          const sk = skipped[n] && !cur;
          return (
            <div key={n} className="contents">
              {i > 0 && <span className={`flex-[1_1_12px] min-w-[6px] max-w-[40px] h-0.5 mx-0.5 ${done[steps[i - 1][0]] ? "bg-[#1F5FD1]" : "bg-[#E3E9F0]"}`} />}
              <button type="button" onClick={() => onGo(n)} data-testid={`consult-step-link-${n}`} aria-current={cur ? "step" : undefined}
                className={`flex items-center gap-1.5 px-0.5 py-1.5 min-h-[40px] text-[13px] whitespace-nowrap shrink-0 ${cur ? "text-[#0B3A5C] font-semibold" : sk ? "text-[#9AA9BA]" : done[n] ? "text-[#0B3A5C]" : "text-[#8A9AAE]"}`}>
                <span className={`w-[26px] h-[26px] rounded-full flex items-center justify-center text-xs font-bold shrink-0 ${sk ? "bg-[#EEF2F6] border-[1.5px] border-[#C4D2E4] text-[#9AA9BA]" : done[n] && !cur ? "bg-[#1F5FD1] border-[1.5px] border-[#1F5FD1] text-white" : cur ? "border-[2.5px] border-[#1F5FD1] text-[#1F5FD1] bg-white" : "border-[1.5px] border-[#DCE4EE] bg-white text-[#9AA9BA]"}`}
                  data-testid={sk ? `consult-step-skipped-${n}` : done[n] ? `consult-step-done-${n}` : undefined}>{sk ? "–" : done[n] && !cur ? <Check className="w-3.5 h-3.5" strokeWidth={3} /> : i + 1}</span>
                {l}{badges[n] ? <span className="ml-1 rounded-full bg-[#FFF4DC] text-[#6E5110] text-[12px] font-semibold px-2 py-0.5" data-testid={`consult-step-badge-${n}`}>{badges[n]}</span> : null}
              </button>
            </div>
          );
        })}
      </div>
    </nav>
  );
};

// Barre d'actions fixe en bas : étape précédente, passer, brouillon, étape suivante (téléphone : bouton bleu seul).
export const StepFooter = ({ active, onGo, nextLabel, onNext, busy, note, onSkip, onSave, steps = STEPS, left = "md:left-60", children }) => {
  const i = steps.findIndex(([n]) => n === active);
  const prev = steps[i - 1];
  const next = steps[i + 1];
  return (
    <>
      {note && <p className="text-[12.5px] text-[#5B6E85] rounded-xl bg-[#F4F8FF] px-4 py-2.5" data-testid="consult-action-note">{note}</p>}
      <div className={`fixed z-30 inset-x-0 ${left} bottom-[calc(56px+env(safe-area-inset-bottom))] md:bottom-0 px-3 py-2 md:px-6 md:py-3 md:bg-white md:border-t md:border-[#E3E9F0] md:shadow-[0_-4px_14px_rgba(11,58,92,.05)] no-print`} data-testid="consult-action-bar">
        <div className="flex items-center gap-2.5">
          {prev && <button type="button" onClick={() => onGo(prev[0])} className={`${btnGhost} hidden md:inline-flex`} data-testid="consult-prev-btn">← {prev[1]}</button>}
          <span className="flex-1 hidden md:block" />
          {children}
          {onSkip && <button type="button" onClick={onSkip} className="hidden md:inline text-sm font-semibold text-[#5B6E85] underline min-h-[44px] px-2" data-testid="consult-skip-btn">Passer cette étape</button>}
          {onSave && <button type="button" onClick={onSave} className={`${btnGhost} hidden md:inline-flex !border-[#1F5FD1] !text-[#1F5FD1]`} data-testid="consult-save-draft-btn">Enregistrer le brouillon</button>}
          {(next || onNext) && <button type="button" onClick={onNext || (() => onGo(next[0], true))} disabled={busy} className={`${btnPri} w-full md:w-auto shadow-[0_6px_16px_rgba(31,95,209,.25)] md:shadow-none`} data-testid={onNext ? "consult-action-btn" : "consult-next-btn"}>
            {busy && <Loader2 className="w-4 h-4 animate-spin" />}{nextLabel || `Continuer : ${next[1]} →`}</button>}
        </div>
      </div>
    </>
  );
};

const Row = ({ k, children, first }) => (
  <div className={`flex items-start justify-between gap-3 py-[11px] text-sm ${first ? "" : "border-t border-[#EEF2F6]"}`}><span className="text-[#5B6E85]">{k}</span><b className="text-right font-semibold">{children}</b></div>
);
export const AllergyAlert = ({ text, small }) => (
  <div className={`flex items-center gap-2.5 rounded-xl bg-[#FFF4DC] border border-[#F2C86A] shadow-[inset_4px_0_0_#F2A516] text-[#5C4510] font-semibold ${small ? "px-3 py-[9px] text-[13.5px]" : "px-4 py-[11px] text-sm"}`} data-testid="consult-allergy-alert">Allergie : {text}</div>
);

export const shortDate = (iso) => (iso ? new Date(iso).toLocaleDateString("fr-FR", { day: "numeric", month: "short", year: "numeric" }) : "Aucune");

// Colonne de droite aux étapes sans aperçu : l'essentiel du dossier.
export const KeepInMind = ({ record, lastVisit }) => (
  <div className={`${card} px-5 py-[18px]`} data-testid="consult-keep-in-mind">
    <p className="text-base font-semibold mb-1.5">À garder en tête</p>
    {record.allergies?.length > 0 ? <div className="mb-1.5"><AllergyAlert small text={record.allergies.join(", ").toLowerCase()} /></div>
      : <div className="mb-1.5 rounded-xl bg-[#F4F6F9] px-3 py-[9px] text-[13.5px] text-[#5B6E85]" data-testid="keep-no-allergy">{record.no_known_allergy ? "Aucune allergie connue" : "Allergies non renseignées"}</div>}
    <Row k="Antécédents" first>{record.antecedents || "Non renseigné"}</Row>
    <Row k="Traitement">{record.treatments || "Non renseigné"}</Row>
    <Row k="Dernière visite">{shortDate(lastVisit?.finished_at)}</Row>
  </div>
);

const Chip = ({ sun, children, testId }) => <span className={`inline-flex items-center rounded-full text-[12.5px] font-semibold px-2.5 py-1 whitespace-nowrap ${sun ? "bg-[#FFF4DC] text-[#6E5110]" : "bg-[#E8EEF9] text-[#1A52B8]"}`} data-testid={testId}>{children}</span>;

const Grey = ({ children, testId }) => <span className="inline-flex items-center rounded-full text-[12px] font-semibold px-2.5 py-1 whitespace-nowrap bg-[#EEF2F6] text-[#4E6178]" data-testid={testId}>{children}</span>;
const fr = (x) => String(x).replace(".", ",");
const num = (x) => { const n = parseFloat(String(x ?? "").replace(",", ".")); return Number.isFinite(n) ? n : null; };
const dayShort = (iso) => (iso ? new Date(iso).toLocaleDateString("fr-FR", { day: "numeric", month: "short" }) : "");
const Mark = ({ k, sub, onSub, right, id }) => (
  <div className="flex items-center gap-3 py-[11px] border-t border-[#EEF2F6] first:border-t-0 text-sm" data-testid={`mark-${id}`}>
    <span className="flex-1 min-w-0"><span className="block text-[#34506B]">{k}</span>{sub && <button type="button" onClick={onSub} className="block text-left text-[13px] font-semibold text-[#1F5FD1] truncate max-w-full" data-testid={`mark-${id}-link`}>{sub}</button>}</span>{right}
  </div>
);

// Colonne de droite aux étapes Constantes, Motif et Diagnostic. L'historique seulement avec l'accord du patient.
export const ConsultMarks = ({ step, record, vitals = {}, form = {}, lastVisit, onGo }) => {
  const hist = record.limited ? [] : record.vitals_history || [];
  const last = hist[hist.length - 1];
  const lastOf = (k) => [...hist].reverse().find((h) => h[k]);
  const allergy = record.allergies?.length ? <Chip sun testId="mark-allergy-chip">{record.allergies.join(", ")}</Chip> : <Grey testId="mark-allergy-chip">{record.no_known_allergy ? "Aucune connue" : "Non renseignées"}</Grey>;
  const seen = [vitals.temperature && `${fr(vitals.temperature)} °C`, vitals.tension && `TA ${vitals.tension}`, vitals.poids && `${fr(vitals.poids)} kg`].filter(Boolean);
  const t = num(vitals.temperature), lt = lastOf("temperature"), lw = lastOf("poids");
  return (
    <div className={`${card} px-5 py-[18px]`} data-testid="consult-marks">
      <p className="text-base font-semibold mb-1.5">Repères de la consultation</p>
      {step === "2" ? <>
        <Mark id="last" k="Dernières mesures" right={<Grey>{last ? dayShort(last.date) : "Aucune"}</Grey>} />
        {lt && <Mark id="temp" k="Température" right={<Grey>{fr(lt.temperature)} °C</Grey>} />}
        {lw && <Mark id="weight" k="Poids" right={<Grey>{fr(lw.poids)} kg</Grey>} />}
        <Mark id="allergy" k="Allergies" right={allergy} />
        {t !== null && t > 38 && <p className="mt-2 rounded-xl bg-[#F4F6F9] px-3 py-2.5 text-[13px] text-[#34506B]" data-testid="mark-fever">Fièvre aujourd&apos;hui : {fr(t)} °C{lt ? ` (${fr(lt.temperature)} °C le ${dayShort(lt.date)})` : ""}.</p>}
      </> : <>
        <Mark id="vitals" k="Constantes" sub={seen.length ? `Voir : ${seen.join(", ")}` : "Voir"} onSub={() => onGo("2")} right={seen.length ? <Chip testId="mark-vitals-chip">Saisies</Chip> : <Chip sun testId="mark-vitals-chip">À renseigner</Chip>} />
        {step === "4" && <Mark id="motif" k="Motif" sub={form.motif ? `Voir : ${form.motif}` : "Voir"} onSub={() => onGo("3")} right={form.motif ? <Chip testId="mark-motif-chip">Saisi</Chip> : <Chip sun testId="mark-motif-chip">À renseigner</Chip>} />}
        <Mark id="allergy" k="Allergies" right={allergy} />
        {!record.limited && <Mark id="visit" k="Dernière visite" sub={lastVisit?.motif} onSub={() => onGo("3")} right={<Grey>{lastVisit ? dayShort(lastVisit.finished_at) : "Aucune"}</Grey>} />}
      </>}
    </div>
  );
};

// Colonne de droite à l'encaissement : documents déposés dans l'espace du patient.
export const SentToPatient = ({ rxCount, reportMade, receipt }) => (
  <div className={`${card} px-5 py-[18px]`} data-testid="consult-sent-to-patient">
    <p className="text-base font-semibold mb-1.5">Envoyé au patient à la fin</p>
    <div className="flex items-center gap-3 py-[11px] text-sm"><span className="flex-1">Ordonnance signée</span><Chip testId="sent-rx">{rxCount ? `${rxCount} ordonnance${rxCount > 1 ? "s" : ""}` : "Aucune"}</Chip></div>
    <div className="flex items-center gap-3 py-[11px] text-sm border-t border-[#EEF2F6]"><span className="flex-1">Compte rendu</span><Chip testId="sent-report" sun={!reportMade}>{reportMade ? "Prêt" : "À faire"}</Chip></div>
    <div className="flex items-center gap-3 py-[11px] text-sm border-t border-[#EEF2F6]"><span className="flex-1">Reçu de paiement</span><Chip sun testId="sent-receipt">{receipt}</Chip></div>
    <p className="text-[13px] text-[#5B6E85] mt-2">Le patient les retrouve dans son espace DocSoins. Aucune information médicale n&apos;est envoyée par SMS, WhatsApp ou e-mail.</p>
  </div>
);
