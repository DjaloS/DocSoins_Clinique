import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowLeft, Loader2, UserPlus, Users, Clock } from "lucide-react";
import { toast } from "sonner";
import api, { formatApiErrorDetail } from "@/lib/api";
import { formatGNF, dateDMY, titleName } from "@/lib/format";

const card = "bg-white rounded-[14px] border border-[#E2E8F0] p-5";
const btn = "min-h-[44px] px-4 rounded-xl text-sm font-semibold inline-flex items-center justify-center gap-2";
const STATUS = { ACTIVE: ["Actif", "bg-[#E8EEF9] text-[#1F5FD1]"], SUSPENDED: ["Suspendu", "bg-[#FDF3DD] text-[#8A5A00]"], SUSPENDED_PLAN: ["Suspendu (forfait)", "bg-[#FDF3DD] text-[#8A5A00]"] };
const fmtAt = (iso) => new Date(iso).toLocaleString("fr-FR", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit", hour12: false });
const err = (e) => toast.error(formatApiErrorDetail(e.response?.data?.detail) || "Erreur");

export const useTeam = () => {
  const [d, setD] = useState(null);
  const load = () => api.get("/v1/secretariat/me").then(({ data }) => setD(data)).catch(() => setD({}));
  useEffect(() => { load(); }, []);
  return [d, load];
};

const availability = (d) => (d.plan_mode === "included" ? "Incluse dans votre formule : il suffit que l'administrateur l'active."
  : d.plan_mode === "addon" ? `Option mensuelle : ${formatGNF(d.addon_price_gnf)} / mois en plus de votre formule.`
    : "Disponible avec les formules Cabinet & Spécialiste et Clinique & Centre Médical.");

// Carte affichée tant que l'option n'est pas active.
export const InactiveCard = ({ d, reload }) => {
  const [busy, setBusy] = useState(false);
  const ask = async () => { setBusy(true); try { await api.post("/v1/secretariat/request"); toast.success("Demande envoyée à l'administrateur"); reload(); } catch (e) { err(e); } finally { setBusy(false); } };
  if (d.reason === "SUBSCRIPTION_EXPIRED") return (
    <div className={card} data-testid="team-expired">
      <p className="font-heading font-bold text-[#0B3A5C]">Accès du secrétariat suspendu</p>
      <p className="text-sm text-[#5B6B7A] mt-1">Votre forfait a expiré le {dateDMY(d.expires_at)}. Vos secrétaires ne peuvent plus se connecter ; leurs données sont conservées et l&apos;accès revient dès le renouvellement.</p>
      <Link to="/medecin?v=forfait" className={`${btn} mt-4 bg-[#1F5FD1] text-white`} data-testid="team-renew">Renouveler mon forfait</Link>
    </div>);
  return (
    <div className={card} data-testid="team-unavailable">
      <p className="font-heading font-bold text-[#0B3A5C]">Option Secrétariat</p>
      <p className="text-sm text-[#5B6B7A] mt-1">Donnez à vos secrétaires l&apos;accès à l&apos;agenda, à la salle d&apos;attente, à l&apos;identité des patients et à la caisse, jamais aux ordonnances ni au contenu médical.</p>
      <p className="text-sm text-[#0B3A5C] mt-2" data-testid="team-availability">{availability(d)}</p>
      {d.reason === "OUT_OF_DATES" && <p className="text-sm text-[#8A5A00] mt-2">Option prévue du {dateDMY(d.start_date) || "date non fixée"} au {dateDMY(d.end_date) || "date non fixée"}.</p>}
      {d.request ? <p className="mt-4 inline-flex items-center gap-2 text-sm text-[#0B3A5C]" data-testid="team-request-pending"><Clock className="w-4 h-4 text-[#F2A516]" />Demande envoyée le {dateDMY(d.request.created_at)}. En attente de l&apos;administrateur.</p>
        : d.plan_mode !== "none" && <button type="button" onClick={ask} disabled={busy} className={`${btn} mt-4 bg-[#1F5FD1] text-white`} data-testid="team-request-btn">{busy && <Loader2 className="w-4 h-4 animate-spin" />}Demander l&apos;activation</button>}
    </div>);
};

const InviteForm = ({ d, reload }) => {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const full = d.used >= d.seats;
  const send = async (e) => {
    e.preventDefault(); setBusy(true);
    try { const { data } = await api.post("/v1/secretariat/invites", { name, email }); toast.success(data.email_status === "sent" ? "Invitation envoyée (valable 72 h)" : "Invitation créée, e-mail non envoyé"); setName(""); setEmail(""); reload(); }
    catch (x) { err(x); } finally { setBusy(false); }
  };
  return (
    <form onSubmit={send} className={card} data-testid="team-invite-form">
      <h2 className="font-heading font-bold text-[#0B3A5C] mb-3">Inviter une secrétaire</h2>
      <div className="grid sm:grid-cols-[1fr_1fr_auto] gap-2">
        <input value={name} onChange={(e) => setName(e.target.value)} required minLength={2} placeholder="Nom et prénom" className="min-h-[44px] rounded-xl border border-[#E2E8F0] px-3 text-sm" data-testid="team-invite-name" />
        <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required placeholder="E-mail" className="min-h-[44px] rounded-xl border border-[#E2E8F0] px-3 text-sm" data-testid="team-invite-email" />
        <button type="submit" disabled={busy || full} className={`${btn} bg-[#1F5FD1] text-white disabled:opacity-50`} data-testid="team-invite-submit">{busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <UserPlus className="w-4 h-4" />}Inviter</button>
      </div>
      {full && <p className="text-sm text-[#8A5A00] mt-2" data-testid="team-full">Toutes les places sont utilisées ({d.seats}). Retirez un accès ou demandez des places supplémentaires.</p>}
      <p className="text-xs text-[#5B6B7A] mt-2">Elle reçoit un e-mail valable 72 heures pour créer son mot de passe.</p>
    </form>);
};

const Members = ({ d, reload }) => {
  const act = async (id, a) => {
    if (a === "remove" && !window.confirm("Retirer définitivement l'accès de cette secrétaire ? Son historique est conservé.")) return;
    try { await api.post(`/v1/secretariat/members/${id}/${a}`); reload(); } catch (e) { err(e); }
  };
  const cancel = async (id) => { try { await api.delete(`/v1/secretariat/invites/${id}`); reload(); } catch (e) { err(e); } };
  return (
    <div className={card} data-testid="team-members">
      <h2 className="font-heading font-bold text-[#0B3A5C] mb-2">Secrétaires</h2>
      {!d.members.length && !d.invites.length && <p className="text-sm text-[#5B6B7A]">Aucune secrétaire pour le moment.</p>}
      {d.members.map((m) => { const [l, c] = STATUS[m.status]; return (
        <div key={m.id} className="flex flex-wrap items-center gap-2 py-3 border-t border-[#F1F4F8] first:border-0" data-testid={`team-member-${m.id}`}>
          <div className="flex-1 min-w-[180px]"><p className="text-sm font-semibold text-[#0B3A5C]">{titleName(m.name)}</p><p className="text-xs text-[#5B6B7A]">{m.email}</p></div>
          <span className={`text-xs font-semibold rounded-full px-2.5 py-1 ${c}`} data-testid={`team-member-status-${m.id}`}>{l}</span>
          {m.status !== "SUSPENDED_PLAN" && <button type="button" onClick={() => act(m.id, m.status === "SUSPENDED" ? "resume" : "suspend")} className={`${btn} border border-[#E2E8F0] text-[#0B3A5C]`} data-testid={`team-member-toggle-${m.id}`}>{m.status === "SUSPENDED" ? "Rétablir" : "Suspendre"}</button>}
          <button type="button" onClick={() => act(m.id, "remove")} className={`${btn} text-[#C92A2A]`} data-testid={`team-member-remove-${m.id}`}>Retirer</button>
        </div>); })}
      {d.invites.map((i) => (
        <div key={i.id} className="flex flex-wrap items-center gap-2 py-3 border-t border-[#F1F4F8]" data-testid={`team-invite-${i.id}`}>
          <div className="flex-1 min-w-[180px]"><p className="text-sm font-semibold text-[#0B3A5C]">{titleName(i.name)}</p><p className="text-xs text-[#5B6B7A]">{i.email} · invitation valable jusqu&apos;au {fmtAt(i.expires_at)}</p></div>
          <span className="text-xs font-semibold rounded-full px-2.5 py-1 bg-[#FDF3DD] text-[#8A5A00]">En attente</span>
          <button type="button" onClick={() => cancel(i.id)} className={`${btn} text-[#C92A2A]`} data-testid={`team-invite-cancel-${i.id}`}>Annuler</button>
        </div>))}
    </div>);
};

const Log = ({ items }) => (
  <div className={card} data-testid="team-log">
    <h2 className="font-heading font-bold text-[#0B3A5C] mb-2">Journal des actions</h2>
    {!items.length ? <p className="text-sm text-[#5B6B7A]">Aucune action.</p> : <ul className="space-y-2">{items.map((l) => (
      <li key={l.id} className="text-sm text-[#0B3A5C] flex flex-wrap gap-x-3"><span className="text-[#5B6B7A] tabular-nums">{fmtAt(l.at)}</span><span>{l.action}</span><span className="text-[#5B6B7A]">par {titleName(l.actor)}</span></li>))}</ul>}
  </div>);

// « Mon équipe » dans l'espace médecin.
export const TeamPage = ({ onBack }) => {
  const [d, reload] = useTeam();
  return (
    <div className="space-y-5 max-w-4xl" data-testid="team-page">
      <button type="button" onClick={onBack} className="hidden md:inline-flex items-center gap-1.5 min-h-[44px] text-sm font-semibold text-[#1F5FD1]" data-testid="team-back"><ArrowLeft className="w-4 h-4" />Retour à Mon cabinet</button>
      <h1 className="font-heading text-2xl font-bold text-[#0B3A5C]">Mon équipe</h1>
      {!d ? <Loader2 className="w-6 h-6 animate-spin text-[#1F5FD1]" /> : d.members === undefined ? <p className="text-sm text-[#C92A2A]">Impossible de charger l&apos;équipe.</p> : <>
        {d.active ? <div className={`${card} flex items-center gap-3`} data-testid="team-seats"><Users className="w-5 h-5 text-[#1F5FD1]" />
          <p className="text-sm text-[#0B3A5C]"><strong>{d.used} sur {d.seats}</strong> place{d.seats > 1 ? "s" : ""} de secrétariat utilisée{d.used > 1 ? "s" : ""}{d.end_date ? ` · option active jusqu'au ${dateDMY(d.end_date)}` : ""}</p></div>
          : <InactiveCard d={d} reload={reload} />}
        {d.active && <InviteForm d={d} reload={reload} />}
        {(d.active || d.members.length > 0) && <Members d={d} reload={reload} />}
        <Log items={d.log} />
      </>}
    </div>);
};

// Section dans « Mon cabinet ».
export const TeamSection = () => {
  const [d, reload] = useTeam();
  if (!d || d.members === undefined) return null;
  return (
    <section id="equipe" className="space-y-3 scroll-mt-6" data-testid="cabinet-team">
      {d.active ? <div className={card}>
        <h2 className="font-heading font-bold text-[#0B3A5C] text-lg mb-1">Mon équipe</h2>
        <p className="text-sm text-[#0B3A5C]">{d.used} sur {d.seats} place{d.seats > 1 ? "s" : ""} de secrétariat utilisée{d.used > 1 ? "s" : ""}</p>
        <Link to="/medecin?v=equipe" className="inline-flex items-center min-h-[44px] text-sm font-medium text-[#1F5FD1] underline" data-testid="cabinet-team-link">Gérer mon équipe</Link>
      </div> : <InactiveCard d={d} reload={reload} />}
    </section>);
};
