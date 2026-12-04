import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import api, { formatApiErrorDetail } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { useConfig } from "@/context/ConfigContext";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Checkbox } from "@/components/ui/checkbox";
import { Loader2 } from "lucide-react";
import { BirthDateField } from "@/components/BirthDateField";
import { DownloadDocsButton } from "@/components/patient/DeleteAccount";
import { formatPhone } from "@/lib/format";
import { toast } from "sonner";

const CHANNELS = [["EMAIL", "E-mail", "email"], ["WHATSAPP", "WhatsApp", "whatsapp"], ["SMS", "SMS", "sms"]];

// Canaux de rappel : seuls ceux activés dans l'admin sont cochables, les autres sont « Bientôt ».
const ChannelPicker = ({ value, onChange }) => {
  const { config } = useConfig();
  const on = config.reminder_channels || ["email"];
  return (
    <fieldset id="rappels" className="scroll-mt-24" data-testid="profile-channels">
      <legend className="text-sm font-medium text-[#0B3A5C] mb-1.5">Recevoir mes rappels par</legend>
      <div className="space-y-2">
        {CHANNELS.map(([k, label, cfg]) => {
          const enabled = on.includes(cfg);
          return (
            <label key={k} className={`flex items-center gap-3 min-h-[48px] px-3 rounded-xl border border-[#E2E8F0] ${enabled ? "bg-white cursor-pointer" : "bg-[#F4F6F8] text-[#94A3B8]"}`} data-testid={`profile-channel-${k.toLowerCase()}`}>
              <Checkbox checked={enabled && value.includes(k)} disabled={!enabled} onCheckedChange={(c) => onChange(c ? [...value, k] : value.filter((x) => x !== k))} data-testid={`profile-channel-${k.toLowerCase()}-check`} />
              <span className="flex-1 text-sm">{label}</span>
              {!enabled && <span className="text-xs font-semibold" data-testid={`profile-channel-${k.toLowerCase()}-soon`}>Bientôt</span>}
            </label>);
        })}
      </div>
    </fieldset>
  );
};

export const ProfileForm = () => {
  const { user, setUser } = useAuth();
  const [form, setForm] = useState({ name: user.name || "", phone: formatPhone(user.phone) || "", birth_date: user.birth_date || "", birth_date_approx: !!user.birth_date_approx, email: user.email || "" });
  const [channels, setChannels] = useState(user.notify_channels || ["EMAIL"]);
  const [loading, setLoading] = useState(false);
  const upd = (k) => (e) => setForm({ ...form, [k]: e.target.value });
  useEffect(() => { if (window.location.search.includes("focus=rappels")) document.getElementById("rappels")?.scrollIntoView({ behavior: "smooth" }); }, []);

  const save = async (e) => {
    e.preventDefault();
    setLoading(true);
    try {
      const { data } = await api.patch("/auth/me", { name: form.name, phone: form.phone ? form.phone.replace(/\s+/g, "") : null, birth_date: form.birth_date || null, birth_date_approx: !!form.birth_date_approx, notify_channels: channels });
      setUser(data);
      toast.success("Profil mis à jour");
    } catch (err) { toast.error(formatApiErrorDetail(err.response?.data?.detail)); }
    finally { setLoading(false); }
  };

  return (
    <div className="max-w-lg">
      <form onSubmit={save} className="bg-white rounded-2xl border border-[#E2E8F0] p-5 sm:p-6 space-y-4" data-testid="profile-form">
        <div><Label>Nom complet</Label><Input value={form.name} onChange={upd("name")} required data-testid="profile-name-input" /></div>
        <div><Label>Date de naissance</Label><BirthDateField value={form.birth_date} onChange={(v) => setForm((f) => ({ ...f, birth_date: v }))} approx={!!form.birth_date_approx} onApprox={(a) => setForm((f) => ({ ...f, birth_date_approx: a }))} testId="profile-birth-input" /></div>
        <div><Label>Téléphone</Label><Input value={form.phone} onChange={upd("phone")} placeholder="+224 6XX XX XX XX" data-testid="profile-phone-input" /></div>
        <div><Label>E-mail</Label><p className="mt-1 text-sm text-[#0B3A5C]" data-testid="profile-email-value">{form.email || "Non renseigné"}</p>
          <p className="text-xs text-[#5F7085] mt-1">Pour changer d&apos;e-mail, contactez contact@docsoins.com</p></div>
        <ChannelPicker value={channels} onChange={setChannels} />
        <Button type="submit" disabled={loading || !form.birth_date} className="w-full min-h-[48px] bg-[#1F5FD1] hover:bg-[#174BB0]" data-testid="profile-save-btn">
          {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : "Enregistrer"}
        </Button>
      </form>
      <div className="flex flex-wrap items-center justify-between gap-3 mt-4">
        <DownloadDocsButton />
        <Link to="/patient?tab=delete" className="min-h-[44px] inline-flex items-center text-sm font-semibold text-[#B42318]" data-testid="profile-delete-account">Supprimer mon compte</Link>
      </div>
    </div>
  );
};
