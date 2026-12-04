import { useEffect, useState } from "react";
import { toast } from "sonner";
import api from "@/lib/api";
import { errText, fmtTime } from "@/lib/clinic";
import { Btn, Card, ErrorText, Field, INPUT, useBusy } from "@/components/clinic/ClinicUi";

const num = (x) => { const n = parseFloat(String(x || "").replace(",", ".")); return Number.isFinite(n) ? n : null; };
export const bmi = (w, h) => { const a = num(w), b = num(h); if (!a || !b) return ""; const m = b > 3 ? b / 100 : b; return (a / (m * m)).toFixed(1); };

export const level = (th, k, raw) => {
  let x = num(raw); const t = th?.[k];
  if (x === null || !t) return null;
  if ((k === "sys" || k === "dia") && x < 40) x *= 10;
  if (t.low !== null && x < t.low) return "bas";
  if (t.high !== null && x > t.high) return "eleve";
  return null;
};

const FIELDS = [["sys", "Tension systolique", "120"], ["dia", "Tension diastolique", "80"], ["pouls", "Pouls /min", "75"], ["temp", "Température °C", "37,0"],
  ["spo2", "SpO2 %", "98"], ["glyc", "Glycémie capillaire g/L", "0,95"], ["poids", "Poids kg", "70"], ["taille", "Taille cm", "175"]];

const Box = ({ k, l, ph, v, setV, lv, testId }) => (
  <label className={`block rounded-xl border px-3 py-2 ${lv ? "border-[#1F5FD1] bg-[#EEF3FC]" : "border-[#E3E9F0] bg-[#F7F9FC]"}`}>
    <span className="text-[12.5px] text-[#34506B]">{l}{lv && <b className="ml-1 text-[#1F5FD1]">{lv === "bas" ? "Bas ↓" : "Élevé ↑"}</b>}</span>
    <input inputMode="decimal" className="w-full bg-transparent font-semibold text-[#0B3A5C] outline-none min-h-[32px]" placeholder={ph} value={v} onChange={(e) => setV(k, e.target.value)} data-testid={testId} />
  </label>
);

// Constantes complètes : alertes selon les seuils de la clinique (indicatifs, à valider par son médecin).
export const VitalsCard = ({ v, th, onDone }) => {
  const [f, setF] = useState({ motif: v.motif || "" });
  const [err, setErr] = useState("");
  const [busy, run] = useBusy();
  const setV = (k, x) => setF({ ...f, [k]: x });
  const imc = bmi(f.poids, f.taille);
  const vals = { ...f, imc };
  const alerts = [...FIELDS.map(([k]) => k), "imc"].map((k) => [k, level(th, k, vals[k])]).filter(([, lv]) => lv);
  const wait = Math.max(0, Math.round((Date.now() - new Date(v.sent_at).getTime()) / 60000));
  const save = () => {
    const values = { pouls: f.pouls, temp: f.temp, spo2: f.spo2, glyc: f.glyc, poids: f.poids, taille: f.taille, motif: f.motif, ...(f.sys && f.dia ? { ta: `${f.sys}/${f.dia}` } : {}) };
    run(() => api.post(`/clinic/nursing/visits/${v.id}/vitals`, { values }).then(() => { toast.success("Constantes validées, médecin prévenu"); setErr(""); onDone(); }).catch((e) => setErr(errText(e))));
  };
  return (
    <Card testId={`vitals-card-${v.id}`} className="space-y-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <p className="font-heading text-lg font-bold text-[#0B3A5C]">{v.patient_name} · <span className="text-[#1F5FD1]">{v.tracking_number}</span></p>
        <p className="text-[13px] text-[#5F7085]" data-testid={`vitals-wait-${v.id}`}>Envoyé à {fmtTime(v.sent_at)} · attente {wait} min</p>
      </div>
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-2">
        {FIELDS.map(([k, l, ph]) => <Box key={k} k={k} l={l} ph={ph} v={f[k] || ""} setV={setV} lv={level(th, k, f[k])} testId={`vitals-${k}-${v.id}`} />)}
        <div className={`rounded-xl px-3 py-2 ${level(th, "imc", imc) ? "border border-[#1F5FD1] bg-[#EEF3FC]" : "bg-[#EEF3FC]"}`}><p className="text-[12.5px] text-[#34506B]">IMC, calculé tout seul</p><p className="font-semibold text-[#0B3A5C] min-h-[32px] pt-1" data-testid={`vitals-imc-${v.id}`}>{imc || "-"}</p></div>
      </div>
      <Field label="Motif d'arrivée"><textarea className={`${INPUT} min-h-[60px] py-2`} maxLength={300} value={f.motif} onChange={(e) => setV("motif", e.target.value)} data-testid={`vitals-motif-${v.id}`} /></Field>
      {alerts.length > 0 && <p className="rounded-lg border-l-4 border-[#1F5FD1] bg-[#EEF3FC] px-3 py-2 text-[13px] text-[#0B3A5C]" data-testid={`vitals-alert-${v.id}`}>
        <b>Alerte :</b> {alerts.map(([k, lv]) => `${th[k].label.toLowerCase()} ${lv === "bas" ? "en dessous" : "au-dessus"} du seuil`).join(", ")}. Le médecin sera signalé à la validation. Seuils réglables par la clinique, à valider par son médecin.</p>}
      <ErrorText>{err}</ErrorText>
      <Btn disabled={busy || !FIELDS.some(([k]) => (f[k] || "").trim())} onClick={save} data-testid={`vitals-save-${v.id}`}>{busy ? "Envoi…" : "Valider les constantes"}</Btn>
    </Card>
  );
};

// Directeur ou administratrice : seuils des constantes (valeurs indicatives, pas un avis médical).
export const ThresholdsEditor = () => {
  const [d, setD] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => { api.get("/clinic/nursing/thresholds").then(({ data }) => setD(data)).catch((e) => setErr(errText(e))); }, []);
  if (!d) return <ErrorText>{err}</ErrorText>;
  const set = (k, side, x) => setD({ ...d, thresholds: { ...d.thresholds, [k]: { ...d.thresholds[k], [side]: x === "" ? null : x } } });
  const save = () => api.put("/clinic/nursing/thresholds", { thresholds: d.thresholds }).then(({ data }) => { setD({ ...d, thresholds: data.thresholds }); toast.success("Seuils enregistrés"); }).catch((e) => setErr(errText(e)));
  return (
    <Card testId="vital-thresholds" className="space-y-2">
      <h2 className="font-heading text-lg font-bold text-[#0B3A5C]">Seuils des constantes</h2>
      <p className="text-[13px] text-[#5F7085]">{d.note} Ils servent seulement à signaler une valeur à l&apos;infirmier et au médecin, ce n&apos;est pas un avis médical.</p>
      <div className="grid sm:grid-cols-2 gap-2">{Object.entries(d.thresholds).map(([k, t]) => <div key={k} className="flex items-center gap-2 text-sm text-[#34506B]">
        <span className="flex-1">{t.label}{t.unit && ` (${t.unit})`}</span>
        <input className={`${INPUT} w-20`} aria-label={`${t.label} bas`} value={t.low ?? ""} onChange={(e) => set(k, "low", e.target.value)} data-testid={`threshold-${k}-low`} />
        <input className={`${INPUT} w-20`} aria-label={`${t.label} haut`} value={t.high ?? ""} onChange={(e) => set(k, "high", e.target.value)} data-testid={`threshold-${k}-high`} /></div>)}</div>
      <ErrorText>{err}</ErrorText>
      <Btn onClick={save} data-testid="thresholds-save">Enregistrer les seuils</Btn>
    </Card>
  );
};
