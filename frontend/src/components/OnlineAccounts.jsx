import { useState } from "react";
import { toast } from "sonner";
import { Loader2 } from "lucide-react";
import api, { formatApiErrorDetail } from "@/lib/api";
import { PhoneField } from "@/components/PhoneAuth";
import { FindPatient } from "@/components/FindPatient";
import { titleName, dateDMY } from "@/lib/format";

const btn = "min-h-[44px] px-4 rounded-xl text-sm font-semibold disabled:opacity-50";

// Secrétariat : compte en ligne créé avec un numéro (non vérifié). Rattachement et mot de passe provisoire après vérification d'identité.
export const OnlineAccounts = () => {
  const [phone, setPhone] = useState(""), [country, setCountry] = useState("GN");
  const [acc, setAcc] = useState(null), [patient, setPatient] = useState(null), [temp, setTemp] = useState(""), [busy, setBusy] = useState(false);
  const run = async (fn) => { setBusy(true); try { await fn(); } catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); } finally { setBusy(false); } };
  const find = (e) => { e.preventDefault(); setAcc(null); setTemp(""); run(async () => setAcc((await api.get("/staff/online-account", { params: { phone, country } })).data)); };
  return (
    <div className="max-w-xl space-y-4" data-testid="online-accounts">
      <p className="text-sm text-[#0B3A5C] bg-[#FFF4DC] rounded-xl p-3">Le numéro d&apos;un compte créé en ligne n&apos;est pas vérifié. Vérifiez toujours l&apos;identité du patient (pièce d&apos;identité) avant d&apos;agir.</p>
      <form onSubmit={find} className="space-y-2">
        <PhoneField value={phone} country={country} onChange={setPhone} onCountry={setCountry} testId="online-phone" />
        <button type="submit" disabled={busy || !phone} className={`${btn} bg-[#1F5FD1] text-white w-full`} data-testid="online-find">{busy ? <Loader2 className="w-4 h-4 animate-spin mx-auto" /> : "Chercher le compte en ligne"}</button>
      </form>
      {acc && <div className="bg-white rounded-2xl border border-[#E2E8F0] p-4 space-y-3" data-testid="online-result">
        <p className="text-sm text-[#0B3A5C]"><b data-testid="online-result-name">{titleName(acc.name)}</b> · {acc.phone} · compte créé le {dateDMY(acc.created_at)}</p>
        <div><p className="text-sm font-semibold text-[#0B3A5C] mb-1">Rattacher au dossier du cabinet</p>
          {acc.linked ? <p className="text-sm text-[#0A6E4F]" data-testid="online-linked">Déjà rattaché à un dossier du cabinet.</p> : <FindPatient onSelect={setPatient} />}
          {patient && !acc.linked && <button type="button" disabled={busy} onClick={() => run(async () => { await api.post("/staff/online-account/link", { account_id: acc.id, patient_id: patient.id }); toast.success("Compte en ligne rattaché au dossier"); setAcc(null); setPatient(null); })}
            className={`${btn} bg-[#0B3A5C] text-white w-full`} data-testid="online-link">Rattacher au compte en ligne ({titleName(patient.name)})</button>}</div>
        <div className="border-t border-[#EEF1F5] pt-3">
          {temp ? <p className="text-sm text-[#0B3A5C]" data-testid="online-temp">Mot de passe provisoire : <b className="font-mono-num select-all">{temp}</b><br /><span className="text-xs text-[#5F7085]">Donnez-le au patient. Il devra le changer à sa prochaine connexion.</span></p>
            : <button type="button" disabled={busy || !acc.followed} onClick={() => run(async () => setTemp((await api.post("/staff/online-account/temp-password", { account_id: acc.id })).data.temp_password))}
              className={`${btn} border border-[#E2E8F0] text-[#0B3A5C] w-full`} data-testid="online-temp-btn">Générer un mot de passe provisoire</button>}
          {!acc.followed && <p className="text-xs text-[#5F7085] mt-1">Possible seulement pour un patient déjà suivi par votre cabinet.</p>}
        </div>
      </div>}
    </div>
  );
};
