import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import api, { formatApiErrorDetail } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { PasswordInput } from "@/components/PasswordInput";
import { Label } from "@/components/ui/label";
import { ArrowLeft, Loader2 } from "lucide-react";
import { PasswordChecklist, passwordOk } from "@/components/PasswordChecklist";
import { toast } from "sonner";

export default function ResetPassword() {
  const [params] = useSearchParams();
  const token = params.get("token") || "";
  const isAdmin = params.get("admin") === "1";
  const navigate = useNavigate();
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      await api.post("/auth/reset-password", { token, password });
      toast.success("Mot de passe réinitialisé. Connectez-vous.");
      navigate(isAdmin ? "/admin/connexion" : "/login");
    } catch (err) {
      setError(formatApiErrorDetail(err.response?.data?.detail) || err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center p-6 bg-[#FAFBF9]">
      <div className="gn-flag-bar absolute top-0 left-0 right-0" />
      <div className="w-full max-w-sm">
        <Link to={isAdmin ? "/admin/connexion" : "/login"} className="inline-flex items-center gap-1 text-sm text-[#5B6B7A] mb-6 hover:text-[#1F5FD1]" data-testid="reset-back-link">
          <ArrowLeft className="w-4 h-4" /> Retour à la connexion
        </Link>
        <h1 className="font-heading text-2xl sm:text-3xl font-bold text-[#0B3A5C]">{isAdmin ? "Créez votre mot de passe administrateur" : "Nouveau mot de passe"}</h1>
        <p className="text-[#5B6B7A] mt-1 mb-6 text-sm">{isAdmin ? "Choisissez votre mot de passe, puis connectez-vous sur la page Administration." : "Choisissez un nouveau mot de passe sécurisé."}</p>
        {!token && <p className="text-sm text-[#C92A2A] mb-3">Lien invalide : jeton manquant.</p>}
        <form onSubmit={submit} className="space-y-4">
          <div>
            <Label htmlFor="password">Mot de passe</Label>
            <PasswordInput id="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="8 caractères, majuscule, chiffre, symbole" required data-testid="reset-password-input" />
            <PasswordChecklist password={password} />
          </div>
          {error && <p className="text-sm text-[#C92A2A]">{error}</p>}
          <Button type="submit" className="w-full h-12 sm:h-12 rounded-xl bg-[#1F5FD1] hover:bg-[#174BB0]" disabled={loading || !token || !passwordOk(password)} data-testid="reset-submit-btn">
            {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : isAdmin ? "Créer mon mot de passe" : "Réinitialiser"}
          </Button>
        </form>
      </div>
    </div>
  );
}
