import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import api from "@/lib/api";
import { TwoFactorCard } from "@/components/TwoFactorCard";
import { AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle } from "@/components/ui/alert-dialog";
import { fieldCls, lblCls, initials, frError, FieldErr, ErrBox, errBorder } from "@/components/staff/SidePanel";

const card = "bg-white rounded-2xl border border-[#E3E9F0] p-5";
const when = (iso) => { const d = new Date(iso); const today = d.toISOString().slice(0, 10) === new Date().toISOString().slice(0, 10);
  return today ? `aujourd'hui à ${d.getUTCHours()} h ${String(d.getUTCMinutes()).padStart(2, "0")}` : `le ${d.toLocaleDateString("fr-FR", { day: "numeric", month: "short", timeZone: "UTC" })}`; };

const PasswordCard = () => {
  const [cur, setCur] = useState("");
  const [nw, setNw] = useState("");
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState({});
  const ok = cur && nw;
  const save = async () => {
    const e = {};
    if (!cur) e.cur = "Saisissez votre mot de passe actuel";
    if (nw.length < 8 || !/\d/.test(nw)) e.nw = "8 caractères minimum, avec un chiffre";
    setErr(e);
    if (Object.keys(e).length) return;
    setBusy(true);
    try { await api.post("/auth/change-password", { current_password: cur, new_password: nw }); toast.success("Mot de passe changé"); setCur(""); setNw(""); }
    catch (x) { const s = x.response?.status; setErr(s === 401 ? { cur: "Mot de passe actuel incorrect" } : { all: frError(x) }); } finally { setBusy(false); }
  };
  return (
    <section className={`${card} space-y-3`} data-testid="pw-card">
      <h2 className="font-semibold text-base">Mot de passe</h2>
      <label className={lblCls}>Mot de passe actuel<input type="password" value={cur} onChange={(e) => setCur(e.target.value)} autoComplete="current-password" className={`${fieldCls} mt-1.5 font-normal ${errBorder(err.cur)}`} data-testid="pw-current" /><FieldErr msg={err.cur} testId="pw-err-current" /></label>
      <label className={lblCls}>Nouveau mot de passe
        <div className={`mt-1.5 flex items-center rounded-xl border-[1.5px] border-[#C4D2E4] bg-white focus-within:border-[#1F5FD1] ${errBorder(err.nw)}`}>
          <input type={show ? "text" : "password"} value={nw} onChange={(e) => setNw(e.target.value)} autoComplete="new-password" placeholder="Nouveau mot de passe" className="w-full min-h-[41px] rounded-xl px-3 text-[16px] md:text-sm font-normal focus:outline-none" data-testid="pw-new" />
          <button type="button" onClick={() => setShow(!show)} className="px-3 text-[13px] font-semibold text-[#1F5FD1]" data-testid="pw-show">{show ? "Masquer" : "Afficher"}</button></div>
        {err.nw ? <FieldErr msg={err.nw} testId="pw-err-new" /> : <span className="block mt-1 text-[12px] font-normal text-[#5B6E85]">8 caractères minimum, avec un chiffre</span>}</label>
      <ErrBox testId="pw-fail">{err.all}</ErrBox>
      <button type="button" onClick={save} disabled={!ok || busy} className="min-h-[42px] px-4 rounded-xl bg-[#1F5FD1] text-white text-[13.5px] font-semibold disabled:opacity-50" data-testid="pw-save">Changer le mot de passe</button>
    </section>
  );
};

// Sécurité du secrétariat : double authentification, mot de passe, appareils de confiance.
export const SecSecurity = () => {
  const [items, setItems] = useState(null);
  const [confirm, setConfirm] = useState(false);
  const load = useCallback(() => api.get("/auth/devices").then(({ data }) => setItems(data.items)).catch(() => setItems([])), []);
  useEffect(() => { load(); }, [load]);
  const remove = async (id) => {
    try { await api.delete(`/auth/devices/${id}`); toast.success("Appareil retiré"); load(); } catch (e) { toast.error(frError(e)); }
  };
  const revokeAll = async () => { await api.post("/auth/devices/revoke-all"); window.location.assign("/login"); };
  return (
    <div className="space-y-4 text-[#0B3A5C]" data-testid="sec-security">
      <div><h1 className="text-2xl md:text-[28px] font-bold tracking-[-0.3px]">Sécurité</h1><p className="text-[13.5px] text-[#34506B]">Protégez l&apos;accès au cabinet.</p></div>
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 items-start"><TwoFactorCard /><PasswordCard /></div>
      <section className={card} data-testid="devices-card">
        <h2 className="font-semibold text-base">Appareils de confiance</h2>
        <p className="text-[13px] text-[#5B6E85] mb-3">Sur ces appareils, le code n&apos;est pas redemandé pendant 30 jours.</p>
        {items?.length === 0 && <p className="text-sm text-[#5B6E85] mb-3" data-testid="devices-empty">Aucun appareil de confiance.</p>}
        <div className="divide-y divide-[#EEF2F6] mb-3">{(items || []).map((d) => (
          <div key={d.id} className="flex items-center gap-3 py-2.5" data-testid={`device-${d.id}`}>
            <span className="w-8 h-8 rounded-full bg-[#E8EEF9] text-[#1F5FD1] text-[11px] font-bold flex items-center justify-center shrink-0">{initials(d.device)}</span>
            <span className="flex-1 min-w-0"><b className="block text-sm truncate">{d.device}, {d.browser}</b><span className="text-[12px] text-[#5B6E85]">Utilisé {when(d.last_used_at)}</span></span>
            {d.current ? <span className="rounded-full bg-[#E8EEF9] text-[#1F5FD1] text-[12px] font-semibold px-2.5 py-1" data-testid="device-current">Cet appareil</span>
              : <button type="button" onClick={() => remove(d.id)} className="text-[13px] font-semibold text-[#1F5FD1] min-h-[36px]" data-testid={`device-remove-${d.id}`}>Retirer</button>}
          </div>))}</div>
        <button type="button" onClick={() => setConfirm(true)} className="min-h-[42px] px-4 rounded-xl border border-[#DCE4EE] bg-white text-[13.5px] font-semibold hover:border-[#1F5FD1]" data-testid="devices-revoke-all">Déconnecter tous les appareils</button>
      </section>
      <AlertDialog open={confirm} onOpenChange={setConfirm}>
        <AlertDialogContent data-testid="revoke-confirm">
          <AlertDialogHeader><AlertDialogTitle>Déconnecter tous les appareils ?</AlertDialogTitle>
            <AlertDialogDescription>Tous les appareils de confiance sont retirés et vous êtes déconnecté partout, y compris ici.</AlertDialogDescription></AlertDialogHeader>
          <AlertDialogFooter><AlertDialogCancel data-testid="revoke-no">Annuler</AlertDialogCancel>
            <AlertDialogAction className="bg-[#1F5FD1] hover:bg-[#1A52B8]" onClick={revokeAll} data-testid="revoke-yes">Déconnecter</AlertDialogAction></AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
};
