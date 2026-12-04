import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Users, Stethoscope, ShieldCheck, CalendarDays, CreditCard, Wallet, Banknote } from "lucide-react";
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid } from "recharts";
import api, { formatApiErrorDetail } from "@/lib/api";
import { dateDMY, titleName } from "@/lib/format";

const nf = (n) => new Intl.NumberFormat("fr-FR").format(n || 0).replace(/\u202f|\u00a0/g, " ");
const gnf = (n) => `${nf(n)} GNF`;

const Stat = ({ icon: Icon, label, value, testId }) => (
  <div className="bg-white rounded-[14px] border border-[#E2E8F0] p-4" data-testid={testId}>
    <div className="w-9 h-9 rounded-xl bg-[#E8EEF9] flex items-center justify-center mb-2"><Icon className="w-5 h-5 text-[#1F5FD1]" /></div>
    <p className="text-xs text-[#5B6B7A]">{label}</p>
    <p className="font-heading font-bold text-xl text-[#0B3A5C] tabular-nums">{value}</p>
  </div>
);

const Todo = ({ t, onGo }) => {
  const groups = [
    ["applications", "Inscriptions à vérifier", t.applications.map((a) => titleName(a.name))],
    ["secretariat", "Demandes d'option Secrétariat", t.secretariat_requests.map((r) => `${titleName(r.name)} · ${dateDMY(r.created_at)}`)],
    ["manual", "Forfaits qui expirent dans 7 jours", t.expiring.map((e) => `${titleName(e.name)} · le ${dateDMY(e.expires_at)}`)],
    ["onmg", "Médecins sans numéro d'inscription à l'Ordre", t.no_onmg.map((d) => titleName(d.name))],
  ];
  return (
    <div className="bg-white rounded-[14px] border border-[#E2E8F0] p-5" data-testid="admin-todo">
      <h2 className="font-heading font-bold text-[#0B3A5C] mb-2">À traiter</h2>
      {groups.map(([k, label, rows]) => (
        <button key={k} type="button" onClick={() => onGo(k)} className="w-full text-left py-3 border-t border-[#F1F4F8] first-of-type:border-0 hover:bg-[#F4F6F8] rounded-lg px-2" data-testid={`todo-${k}`}>
          <span className="flex items-center gap-2 text-sm font-semibold text-[#0B3A5C]">{label}
            <span className={`min-w-[24px] h-6 px-1.5 rounded-full text-xs font-bold inline-flex items-center justify-center ${rows.length ? "bg-[#FFE7B0] text-[#0B3A5C]" : "bg-[#F1F4F8] text-[#5B6B7A]"}`}>{rows.length}</span></span>
          {rows.length > 0 && <span className="block text-xs text-[#5B6B7A] mt-1">{rows.slice(0, 4).join(" · ")}{rows.length > 4 ? ` · +${rows.length - 4}` : ""}</span>}
        </button>))}
    </div>);
};

// Tableau de bord de l'administration.
export const AdminHome = ({ onGo }) => {
  const [s, setS] = useState(null);
  useEffect(() => { api.get("/admin/stats").then(({ data }) => setS(data)).catch(() => setS({})); }, []);
  if (!s) return null;
  if (!s.todo) return <p className="text-sm text-[#C92A2A]">Impossible de charger le tableau de bord.</p>;
  return (
    <div className="space-y-6" data-testid="admin-home">
      <div className="grid grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-3" data-testid="admin-stats">
        <Stat icon={Users} label="Patients" value={nf(s.patients)} testId="stat-patients" />
        <Stat icon={Stethoscope} label="Médecins visibles" value={nf(s.visible_doctors)} testId="stat-visible-doctors" />
        <Stat icon={ShieldCheck} label="Inscriptions à vérifier" value={nf(s.pending_applications)} testId="stat-pending" />
        <Stat icon={CalendarDays} label="Rendez-vous ce mois-ci" value={nf(s.appointments_month)} testId="stat-appointments-month" />
        <Stat icon={CreditCard} label="Abonnements actifs" value={nf(s.active_subscriptions)} testId="stat-active-subs" />
        <Stat icon={Wallet} label="Encaissé par DocSoins ce mois-ci (abonnements)" value={gnf(s.docsoins_revenue_month_gnf)} testId="stat-docsoins-revenue" />
      </div>
      <div className="grid lg:grid-cols-[1fr_380px] gap-6 items-start">
        <div className="space-y-4">
          <div className="bg-white rounded-[14px] border border-[#E2E8F0] p-4 flex items-center gap-3" data-testid="stat-doctor-revenue">
            <Banknote className="w-5 h-5 text-[#1F5FD1]" />
            <p className="text-sm text-[#5B6B7A] flex-1">Consultations encaissées par les médecins (total)</p>
            <p className="font-heading font-bold text-[#0B3A5C] tabular-nums">{gnf(s.revenue_gnf)}</p>
          </div>
          <div className="bg-white rounded-[14px] border border-[#E2E8F0] p-5" data-testid="revenue-by-district">
            <h2 className="font-heading font-bold text-[#0B3A5C] mb-3">Consultations encaissées par quartier</h2>
            {s.revenue_by_district?.length ? (
              <ResponsiveContainer width="100%" height={280}>
                <BarChart data={s.revenue_by_district}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#EEF2F7" />
                  <XAxis dataKey="quartier" fontSize={11} fontFamily="Poppins" />
                  <YAxis fontSize={11} width={64} fontFamily="Poppins" tickFormatter={(v) => (v >= 1000000 ? `${nf(v / 1000000)} M` : v >= 1000 ? `${nf(v / 1000)} k` : nf(v))} />
                  <Tooltip formatter={(v) => gnf(v)} />
                  <Bar dataKey="montant" fill="#1F5FD1" radius={[4, 4, 0, 0]} maxBarSize={56} />
                </BarChart>
              </ResponsiveContainer>) : <p className="text-sm text-[#5B6B7A]">Aucun encaissement pour le moment.</p>}
          </div>
        </div>
        <Todo t={s.todo} onGo={onGo} />
      </div>
    </div>);
};

// Médecins sans n° d'Ordre + relance e-mail.
export const AdminNoOnmg = () => {
  const [items, setItems] = useState(null);
  const load = () => api.get("/admin/doctors-without-onmg").then(({ data }) => setItems(data.items)).catch(() => setItems([]));
  useEffect(() => { load(); }, []);
  const remind = async (d) => {
    try { const { data } = await api.post(`/admin/doctors/${d.id}/onmg-reminder`); toast.success(data.email_status === "sent" ? "Relance envoyée par e-mail" : "Relance enregistrée (e-mail non envoyé)"); load(); }
    catch (e) { toast.error(formatApiErrorDetail(e.response?.data?.detail)); }
  };
  return (
    <div className="bg-white rounded-[14px] border border-[#E2E8F0] p-5" data-testid="admin-no-onmg">
      <p className="text-sm text-[#5B6B7A] mb-3">Sans n° d&apos;Ordre, ces médecins ne peuvent signer ni ordonnance ni compte rendu.</p>
      {items && !items.length && <p className="text-sm text-[#0B3A5C]" data-testid="no-onmg-empty">Tous les médecins ont renseigné leur n° d&apos;Ordre.</p>}
      {(items || []).map((d) => (
        <div key={d.id} className="flex flex-wrap items-center gap-3 py-3 border-t border-[#F1F4F8] first:border-0" data-testid={`no-onmg-${d.id}`}>
          <div className="flex-1 min-w-[200px]"><p className="text-sm font-semibold text-[#0B3A5C]">{titleName(d.name)}</p>
            <p className="text-xs text-[#5B6B7A]">{[d.specialty, d.district, d.email].filter(Boolean).join(" · ")}{d.onmg_reminded_at ? ` · relancé le ${dateDMY(d.onmg_reminded_at)}` : ""}</p></div>
          <button type="button" onClick={() => remind(d)} disabled={!d.email} className="min-h-[44px] px-4 rounded-xl bg-[#1F5FD1] text-white text-sm font-semibold disabled:opacity-50" data-testid={`no-onmg-remind-${d.id}`}>Relancer par e-mail</button>
        </div>))}
    </div>);
};
