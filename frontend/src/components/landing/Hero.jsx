import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useConfig } from "@/context/ConfigContext";

export const SHORTCUTS = [["Médecin généraliste", { specialty: "Médecin généraliste" }], ["Pédiatre", { specialty: "Pédiatre" }], ["Gynécologue", { specialty: "Gynécologue" }],
  ["Dentiste", { q: "dentiste" }], ["Cardiologue", { specialty: "Cardiologue" }], ["Dermatologue", { specialty: "Dermatologue" }]];
export const dirUrl = (p) => `/annuaire?${new URLSearchParams(p).toString()}`;

// Canaux de rappel réellement activés dans l'admin (e-mail par défaut).
const CH = { email: "E-mail", sms: "SMS", whatsapp: "WhatsApp" };
export const useChannels = () => {
  const { config } = useConfig();
  const on = config?.reminder_channels?.length ? config.reminder_channels : ["email"];
  const list = ["email", "sms", "whatsapp"].filter((k) => on.includes(k));
  const words = list.map((k) => (k === "email" ? "e-mail" : CH[k]));
  return { list, labels: list.map((k) => CH[k]), text: words.length > 1 ? `${words.slice(0, -1).join(", ")} ou ${words[words.length - 1]}` : words[0] || "e-mail" };
};

export const SearchBar = ({ dark = false, testId = "hero-search" }) => {
  const navigate = useNavigate();
  const [q, setQ] = useState("");
  const [place, setPlace] = useState("");
  const go = (e) => {
    e.preventDefault();
    const m = SHORTCUTS.find(([l]) => l.toLowerCase().startsWith(q.trim().toLowerCase()) && q.trim().length > 2);
    navigate(dirUrl({ ...(m ? m[1] : q.trim() ? { q: q.trim() } : {}), ...(place.trim() ? { where: place.trim() } : {}) }));
  };
  const field = "flex-1 min-w-0 px-4 py-2";
  return (
    <form onSubmit={go} className="bg-white rounded-[14px] border border-[#E2E8F0] shadow-[0_8px_30px_rgba(11,58,92,0.08)] p-2 flex flex-col sm:flex-row gap-2" data-testid={testId}>
      <label className={field}><span className="block text-xs font-semibold text-[#0B3A5C]">Spécialité ou médecin</span>
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Ex. généraliste, pédiatre..." className="w-full min-h-[32px] text-sm outline-none text-[#0B3A5C] placeholder:text-[#5F7085]" data-testid={`${testId}-q`} /></label>
      <label className={`${field} sm:border-l border-[#E2E8F0]`}><span className="block text-xs font-semibold text-[#0B3A5C]">Quartier ou ville</span>
        <input value={place} onChange={(e) => setPlace(e.target.value)} placeholder="Ex. Conakry, Labé, Kankan..." className="w-full min-h-[32px] text-sm outline-none text-[#0B3A5C] placeholder:text-[#5F7085]" data-testid={`${testId}-place`} /></label>
      <button type="submit" className={`min-h-[52px] px-6 rounded-xl font-semibold whitespace-nowrap transition-colors ${dark ? "bg-[#1F5FD1] hover:bg-[#174BB0] text-white" : "bg-[#1F5FD1] hover:bg-[#0B3A5C] text-white"}`} data-testid={`${testId}-submit`}>Rechercher</button>
    </form>
  );
};

export const Hero = () => {
  const { text } = useChannels();
  return (
    <section className="bg-gradient-to-b from-[#EEF3FC] to-white" data-testid="hero">
      <div className="max-w-7xl mx-auto px-4 pt-10 sm:pt-16 grid lg:grid-cols-2 gap-10 lg:gap-14 items-end">
        <div className="pb-2 lg:pb-16 lg:self-center">
          <span className="inline-block rounded-full bg-[#FFF4DC] text-[#0B3A5C] text-xs font-semibold px-3 py-1.5" data-testid="hero-badge">Réservation gratuite pour les patients</span>
          <h1 className="font-heading font-bold text-4xl sm:text-5xl lg:text-6xl leading-[1.05] mt-5"><span className="text-[#0B3A5C]">Votre médecin,</span><br /><span className="text-[#1F5FD1]">en quelques clics.</span></h1>
          <p className="mt-5 text-base text-[#3D5468] max-w-xl" data-testid="hero-subtitle">Trouvez un médecin près de chez vous, choisissez un créneau et recevez votre confirmation et vos rappels par {text}. Simple, rapide, même avec une petite connexion.</p>
          <div className="mt-8"><SearchBar /></div>
        </div>
        <div className="-mx-4 lg:mx-0 self-end flex justify-center lg:justify-end" data-testid="hero-photo-wrap">
          <img src="/hero-patiente-medecin-detouree.webp" alt="Une patiente souriante pendant la prise de tension par son médecin" width="834" height="621" fetchpriority="high"
            className="block w-full h-auto lg:w-auto lg:h-[500px] lg:max-w-full object-contain object-bottom" data-testid="hero-photo" />
        </div>
      </div>
    </section>
  );
};
