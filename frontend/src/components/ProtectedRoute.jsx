import { Link, Navigate } from "react-router-dom";
import { useAuth } from "@/context/AuthContext";
import { ShieldOff } from "lucide-react";
import { PageLoader } from "@/components/AppErrorBoundary";

const AccessDenied = () => (
  <div className="min-h-[60vh] flex items-center justify-center p-4" data-testid="access-denied">
    <div className="max-w-md bg-white rounded-[14px] border border-[#E2E8F0] p-6 text-center">
      <ShieldOff className="w-10 h-10 text-[#C92A2A] mx-auto" />
      <h1 className="font-heading text-xl font-bold text-[#0B3A5C] mt-3">Accès réservé au médecin</h1>
      <p className="text-sm text-[#5B6B7A] mt-2">Le secrétariat n&apos;a pas accès aux ordonnances, aux comptes rendus ni au contenu médical des patients.</p>
      <Link to="/caisse" className="inline-flex items-center justify-center mt-5 min-h-[44px] px-5 rounded-xl bg-[#1F5FD1] text-white text-sm font-semibold" data-testid="access-denied-back">Retour à l&apos;espace secrétariat</Link>
    </div>
  </div>
);

export default function ProtectedRoute({ children, roles }) {
  const { user } = useAuth();

  if (user === null) {
    return <PageLoader testId="auth-loading" />;
  }
  if (user === false) {
    return <Navigate to="/login" replace />;
  }
  if (roles && !roles.includes(user.role)) {
    return user.role === "secretary" ? <AccessDenied /> : <Navigate to="/" replace />;
  }
  return children;
}
