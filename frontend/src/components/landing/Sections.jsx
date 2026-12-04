import { useState } from "react";
import { Link } from "react-router-dom";
import { ShieldCheck, Clock, Zap, Check, Lock, Smartphone, Sparkles, Heart, MapPin, Sun, ChevronDown, ArrowRight } from "lucide-react";
import { useConfig } from "@/context/ConfigContext";
import { useChannels } from "@/components/landing/Hero";
import { withTrial } from "@/lib/format";
import { Bell } from "lucide-react";
import { InstallButton, StoreBadges } from "@/components/landing/InstallButton";

const wrap = "max-w-7xl mx-auto px-4";
const eyebrow = "text-xs font-bold uppercase tracking-[0.14em] text-[#1F5FD1]";
const h2 = "font-heading font-bold text-[26px] sm:text-[32px] leading-tight text-[#0B3A5C] mt-2";
const card = "bg-white rounded-[14px] border border-[#E2E8F0] shadow-[0_4px_18px_rgba(11,58,92,0.05)]";

export const TrustArgs = () => {
  const { text } = useChannels();
  return (
  <section className={`${wrap} pt-8 pb-16 grid sm:grid-cols-2 lg:grid-cols-4 gap-4`} data-testid="trust-args">
    {[[ShieldCheck, "Médecins vérifiés", "Chaque médecin est contrôlé avec son numéro d'inscription à l'Ordre."], [Clock, "Réservation 24 h/24", "Prenez rendez-vous à toute heure, sans appeler."],
      [Bell, "Rappels automatiques", `Confirmation et rappel la veille par ${text}.`], [Zap, "Léger et rapide", "Fonctionne même avec une connexion 2G/3G."]].map(([I, t, d]) => (
      <div key={t} className={`${card} p-5 flex gap-3`}><span className="w-10 h-10 shrink-0 rounded-xl bg-[#E8EEF9] flex items-center justify-center"><I className="w-5 h-5 text-[#1F5FD1]" /></span>
        <div><p className="font-heading font-semibold text-[#0B3A5C] text-sm">{t}</p><p className="text-sm text-[#5F7085] mt-1">{d}</p></div></div>))}
  </section>
  );
};

const STEPS = (ch) => ({
  patient: [["Cherchez", "Choisissez une spécialité et votre quartier. Comparez les médecins, leurs horaires et leurs tarifs."], ["Réservez", `Choisissez un créneau libre. Vous recevez la confirmation, puis un rappel la veille par ${ch}.`],
    ["Consultez et payez au cabinet", "Présentez-vous au rendez-vous et réglez directement votre médecin. Retrouvez ensuite votre ordonnance dans votre espace."]],
  medecin: [["Inscription et vérification", "Créez votre compte : votre numéro d'Ordre est vérifié avant la mise en ligne de votre fiche."], ["Horaires et tarifs", "Indiquez vos jours de consultation et votre tarif : les patients peuvent réserver."],
    ["Tout au même endroit", "Agenda, ordonnances, dictée vocale et caisse au même endroit."]],
});

export const HowItWorks = () => {
  const [tab, setTab] = useState("patient");
  const { text } = useChannels();
  return (
    <div className="bg-[#F4F6F8]">
    <section id="comment-ca-marche" className={`${wrap} py-16 sm:py-20 scroll-mt-20`} data-testid="how-it-works">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div><p className={eyebrow}>Comment ça marche</p><h2 className={h2}>Un rendez-vous en 3 étapes</h2></div>
        <div className="inline-flex rounded-xl bg-white border border-[#E2E8F0] p-1" role="tablist">
          {[["patient", "Je suis patient"], ["medecin", "Je suis médecin"]].map(([k, l]) => <button key={k} type="button" role="tab" aria-selected={tab === k} onClick={() => setTab(k)}
            className={`min-h-[44px] px-4 rounded-lg text-sm font-semibold whitespace-nowrap transition-colors ${tab === k ? "bg-[#0B3A5C] text-white" : "text-[#0B3A5C]"}`} data-testid={`how-tab-${k}`}>{l}</button>)}
        </div>
      </div>
      <div className="grid md:grid-cols-3 gap-4 mt-8">
        {STEPS(text)[tab].map(([t, d], i) => <div key={t} className={`${card} p-6`} data-testid={`how-step-${i + 1}`}>
          <span className="w-10 h-10 rounded-full bg-[#1F5FD1] text-white font-heading font-bold flex items-center justify-center">{i + 1}</span>
          <p className="font-heading font-semibold text-[#0B3A5C] mt-4">{t}</p><p className="text-sm text-[#5F7085] mt-2">{d}</p></div>)}
      </div>
      {tab === "medecin" && <Link to="/inscription-pro" className="mt-6 inline-flex items-center gap-2 min-h-[48px] px-6 rounded-xl bg-[#1F5FD1] text-white font-semibold" data-testid="how-join">Rejoindre DocSoins<ArrowRight className="w-4 h-4" /></Link>}
    </section>
    </div>
  );
};

// Orabank, Soutra Money et Kulu restent gérés dans l'admin mais sont masqués sur l'accueil.
export const PAY = [["CASH", "Espèces"], ["ORANGE_MONEY", "Orange Money"], ["MTN_MOMO", "MTN Mobile Money"], ["PAYCARD", "PayCard"]];

const CashIcon = () => (
  <span className="relative w-[46px] h-[46px] sm:w-[78px] sm:h-[52px] flex items-center justify-center" aria-hidden="true">
    <span className="absolute left-[5px] top-[9px] sm:left-2 sm:top-2 w-[40px] h-[30px] sm:w-[70px] sm:h-[44px] rounded-md bg-[#F2A516]" />
    <span className="absolute left-[1px] top-[5px] sm:left-0 sm:top-0 w-[40px] h-[30px] sm:w-[70px] sm:h-[44px] rounded-md bg-[#0B3A5C] text-white font-heading font-bold text-[11px] sm:text-sm flex items-center justify-center">GNF</span>
  </span>
);

const Logo = ({ k, name }) => {
  const [broken, setBroken] = useState(false);
  if (k === "CASH") return <CashIcon />;
  if (broken) return <span className="w-[46px] h-[46px] sm:w-[78px] sm:h-[78px] rounded-xl border border-dashed border-[#E2E8F0]" aria-hidden="true" data-testid={`pay-logo-missing-${k}`} />;
  return <img src={`/logos/${k.toLowerCase().replace("_", "-")}.png?v=3`} alt={name} onError={() => setBroken(true)} className="w-[46px] h-[46px] sm:w-[78px] sm:h-[78px] object-contain" data-testid={`pay-logo-${k}`} />;
};

export const Payments = () => {
  const { config } = useConfig();
  const active = config?.payment_methods_active || { CASH: true };
  return (
    <section className={`${wrap} py-10`} data-testid="payments">
      <div className={`${card} p-6 sm:p-8`}>
        <h2 className="font-heading font-bold text-[26px] sm:text-[32px] leading-tight text-[#0B3A5C]">Moyens de paiement</h2>
        <p className="text-sm text-[#5F7085] mt-2">Vous payez directement votre médecin. Les moyens disponibles s&apos;affichent sur sa fiche.</p>
        <div className="grid grid-cols-4 gap-2 sm:gap-4 mt-6">
          {PAY.map(([k, name]) => <div key={k} className="relative bg-white rounded-[14px] border border-[#E2E8F0] shadow-[0_2px_10px_rgba(11,58,92,0.06)] pt-6 sm:pt-7 pb-3 sm:pb-4 px-1 sm:px-2 flex flex-col items-center gap-1.5 sm:gap-2 min-w-0" data-testid={`pay-${k}`}>
            <span className={`absolute -top-2.5 text-[8px] sm:text-[10px] font-bold rounded-full px-1 sm:px-2 py-0.5 whitespace-nowrap ${active[k] ? "bg-[#1F5FD1] text-white" : "bg-[#FFE7B0] text-[#0B3A5C]"}`} data-testid={`pay-badge-${k}`}>{active[k] ? "Disponible" : "Bientôt"}</span>
            <span className="h-[48px] sm:h-[78px] flex items-center justify-center"><Logo k={k} name={name} /></span>
            <span className="text-[10px] sm:text-xs leading-tight text-[#0B3A5C] text-center">{name}</span></div>)}
        </div>
      </div>
    </section>
  );
};

export const About = () => (
  <section id="a-propos" className={`${wrap} py-16 sm:py-20 grid lg:grid-cols-2 gap-10 items-start scroll-mt-20`} data-testid="about">
    <div>
      <p className={eyebrow}>À propos de DocSoins</p>
      <h2 className={h2}>Rendre le médecin plus proche de chaque patient</h2>
      <p className="text-[#3D5468] mt-5">Trop de patients perdent une matinée dans une salle d&apos;attente, ou ne savent pas quel médecin consulter. DocSoins est une plateforme qui relie les patients aux médecins vérifiés, et qui donne aux médecins un outil simple pour gérer leur cabinet.</p>
      <p className="text-[#3D5468] mt-4">Notre ambition : commencer en Guinée, puis accompagner la santé partout en Afrique de l&apos;Ouest.</p>
      <Link to="/a-propos" className="mt-5 inline-flex items-center gap-1 min-h-[44px] font-semibold text-[#1F5FD1]" data-testid="about-more">Découvrir notre histoire<ArrowRight className="w-4 h-4" /></Link>
    </div>
    <div className="grid grid-cols-2 gap-4">
      {[[Sparkles, "Simplicité", "Des écrans clairs, pensés pour tous, même sur un petit téléphone.", "bg-[#0B3A5C] text-white"], [Heart, "Confiance", "Médecins vérifiés et données de santé protégées.", "bg-[#EEF3FC] text-[#0B3A5C]"],
        [MapPin, "Proximité", "Le bon médecin, près de chez vous, au bon moment.", "bg-[#EEF3FC] text-[#0B3A5C]"], [Sun, "Accessibilité", "Gratuit pour les patients, léger pour les petites connexions.", "bg-[#FFF4DC] text-[#0B3A5C]"]].map(([I, t, d, c]) => (
        <div key={t} className={`rounded-[14px] p-5 ${c}`}><I className="w-5 h-5" /><p className="font-heading font-semibold mt-6">{t}</p><p className="text-sm mt-1 opacity-80">{d}</p></div>))}
    </div>
  </section>
);

const FAQ = [["DocSoins est-il gratuit pour les patients ?", "Oui. La recherche et la prise de rendez-vous sont gratuites. Vous payez uniquement la consultation, directement à votre médecin."],
  ["Comment je paie ma consultation ?", "Au cabinet, selon les moyens indiqués sur la fiche du médecin (espèces pour l'instant)."],
  ["Puis-je annuler ou déplacer mon rendez-vous ?", "Oui. Vous pouvez annuler gratuitement à tout moment avant l'heure du rendez-vous, et le déplacer jusqu'à 48 h avant, depuis « Mes rendez-vous »."],
  ["Le médecin voit-il tout mon dossier quand je prends rendez-vous ?", "Seulement si vous êtes d'accord. Si vous avez déjà un dossier sur DocSoins, une case vous le demande au moment de réserver. L'accès s'ouvre le jour du rendez-vous, et vous pouvez le retirer à tout moment dans « Qui peut voir mon dossier »."],
  ["Mes données de santé sont-elles protégées ?", "L'accès est réservé à vous et aux médecins que vous autorisez. Voir la Politique de confidentialité."],
  ["Vous êtes médecin : y a-t-il un essai gratuit ?", "Oui. Essai gratuit de {essai}, sans engagement. Vous choisissez ensuite un forfait depuis « Mon forfait »."]];

export const Faq = () => {
  const [open, setOpen] = useState(0);
  const { config } = useConfig();
  return (
    <section id="faq" className={`${wrap} py-16 sm:py-20 grid lg:grid-cols-[1fr_1.4fr] gap-10 scroll-mt-20`} data-testid="faq">
      <div><p className={eyebrow}>Questions fréquentes</p><h2 className={h2}>Vous avez une question ?</h2><p className="text-sm text-[#5F7085] mt-3">Écrivez-nous à contact@docsoins.com</p></div>
      <div className="divide-y divide-[#E2E8F0]">
        {FAQ.map(([q, a], i) => <div key={q}>
          <button type="button" onClick={() => setOpen(open === i ? -1 : i)} aria-expanded={open === i} className="w-full min-h-[56px] flex items-center justify-between gap-4 text-left font-heading font-semibold text-[#0B3A5C]" data-testid={`faq-q-${i}`}>
            {q}<ChevronDown className={`w-5 h-5 shrink-0 text-[#1F5FD1] transition-transform ${open === i ? "rotate-180" : ""}`} /></button>
          {open === i && <p className="pb-4 text-sm text-[#5F7085]" data-testid={`faq-a-${i}`}>{i === 3 ? <>L&apos;accès est réservé à vous et aux médecins que vous autorisez. Voir la <Link to="/politique-confidentialite" className="text-[#1F5FD1] underline">Politique de confidentialité</Link>.</> : withTrial(a, config.trial_days)}</p>}
        </div>)}
      </div>
    </section>
  );
};

export const DoctorsBand = () => (
  <section className={`${wrap} py-10`} data-testid="doctors-band">
    <div className="rounded-[24px] bg-[#0B3A5C] p-6 sm:p-10 grid lg:grid-cols-2 gap-8 items-center">
      <div>
        <p className="text-xs font-bold uppercase tracking-[0.14em] text-[#F2A516]">Vous êtes médecin ?</p>
        <h2 className="font-heading font-bold text-[26px] sm:text-[32px] leading-tight text-white mt-2">Gérez tout votre cabinet au même endroit</h2>
        <p className="text-white/80 mt-3 text-sm">Agenda en ligne, ordonnances signées, dictée vocale, caisse et rappels automatiques à vos patients.</p>
        <div className="flex flex-wrap gap-3 mt-6">
          <Link to="/inscription-pro" className="min-h-[48px] px-5 rounded-xl bg-white text-[#0B3A5C] font-semibold inline-flex items-center" data-testid="band-join">Rejoindre DocSoins</Link>
          <Link to="/inscription-pro" className="min-h-[48px] px-5 rounded-xl border border-white/40 text-white font-semibold inline-flex items-center" data-testid="band-plans">Voir les formules</Link>
        </div>
      </div>
      <ul className="space-y-3">{["Agenda et rappels automatiques", "Ordonnances signées", "Dictée vocale des comptes rendus", "Caisse et statistiques du cabinet"].map((t) => (
        <li key={t} className="flex items-center gap-3 rounded-xl bg-white/10 px-4 min-h-[52px] text-white text-sm"><span className="w-6 h-6 rounded-full bg-[#1F5FD1] flex items-center justify-center"><Check className="w-4 h-4" /></span>{t}</li>))}</ul>
    </div>
  </section>
);

export const TwoCards = () => (
  <section className={`${wrap} py-10 grid md:grid-cols-2 gap-5`} data-testid="two-cards">
    <div className="rounded-[18px] bg-[#EEF3FC] p-6 sm:p-8 flex gap-5">
      <span className="w-14 h-14 shrink-0 rounded-2xl bg-[#0B3A5C] flex items-center justify-center"><Lock className="w-6 h-6 text-[#F2A516]" /></span>
      <div><h3 className="font-heading font-bold text-xl text-[#0B3A5C]">Votre santé. Vos données.</h3>
        <p className="text-sm text-[#3D5468] mt-2">Votre dossier médical n&apos;est visible que par vous et par les médecins que vous consultez.</p>
        <Link to="/politique-confidentialite" className="mt-4 inline-flex items-center min-h-[44px] px-4 rounded-xl bg-[#1F5FD1] text-white text-sm font-semibold" data-testid="card-privacy">Découvrir nos engagements</Link></div>
    </div>
    <div className="rounded-[18px] bg-[#FFF4DC] p-6 sm:p-8 flex gap-5">
      <span className="w-14 h-14 shrink-0 rounded-2xl bg-[#1F5FD1] flex items-center justify-center"><Smartphone className="w-6 h-6 text-white" /></span>
      <div><h3 className="font-heading font-bold text-xl text-[#0B3A5C]">DocSoins sur votre téléphone</h3>
        <p className="text-sm text-[#3D5468] mt-2">Ajoutez DocSoins à votre écran d&apos;accueil : pas de téléchargement lourd, et ça marche même avec une petite connexion.</p>
        <div className="mt-4 flex flex-wrap gap-2 items-center"><InstallButton testId="card-install" /><StoreBadges /></div></div>
    </div>
  </section>
);

export const QuestionsBar = () => (
  <section className={`${wrap} pt-2 pb-6 sm:py-8`} data-testid="questions-bar">
    <div className="sm:border-t border-[#E2E8F0] sm:pt-8 flex flex-wrap items-center justify-between gap-4">
      <p className="text-sm text-[#3D5468]"><b className="font-heading text-[#0B3A5C]">Des questions ?</b> Consultez notre centre d&apos;aide ou écrivez-nous à contact@docsoins.com</p>
      <Link to="/aide" className="min-h-[44px] px-5 rounded-xl bg-[#1F5FD1] text-white text-sm font-semibold inline-flex items-center whitespace-nowrap" data-testid="open-help">Ouvrir le centre d&apos;aide</Link>
    </div>
  </section>
);
