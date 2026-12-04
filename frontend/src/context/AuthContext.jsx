import { createContext, useContext, useEffect, useState, useCallback, lazy, Suspense } from "react";
import api from "@/lib/api";
import { setActive } from "@/lib/session";

// Stockage hors ligne chargé à la demande (accueil léger).
const offline = () => import("@/lib/offlineQueue");
const CompleteProfileModal = lazy(() => import("@/components/CompleteProfileModal").then((m) => ({ default: m.CompleteProfileModal })));
const MfaSetupModal = lazy(() => import("@/components/MfaSetupModal").then((m) => ({ default: m.MfaSetupModal })));
const SessionGuard = lazy(() => import("@/components/SessionGuard").then((m) => ({ default: m.SessionGuard })));
const ForceChangePassword = lazy(() => import("@/components/patient/AccountExtras").then((m) => ({ default: m.ForceChangePassword })));

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null); // null = checking, false = anon, object = authed
  useEffect(() => { if (user !== null) setActive(!!user && !user.mfa_required); }, [user]);

  const refresh = useCallback(async () => {
    try {
      // Délai court et sans nouvel essai : la session ne doit jamais bloquer l'écran de chargement.
      const { data } = await api.get("/auth/me", { timeout: 8000, _retry: 99 });
      setUser(data);
      offline().then((m) => m.putSecure("auth:me", data)).catch(() => {});
      return data;
    } catch (e) {
      // Hors ligne : on rouvre la session gardée (chiffrée) sur l'appareil.
      const cached = !e.response ? await offline().then((m) => m.getSecure("auth:me")).catch(() => null) : null;
      // Réseau lent sans session gardée : nouvel essai (l'écran « trop de temps » s'affiche après 10 s) au lieu de renvoyer à la connexion.
      if (!e.response && !cached) {
        try { const { data } = await api.get("/auth/me"); setUser(data); return data; } catch (e2) { if (!e2.response) return null; }
      }
      setUser(cached || false);
      return cached || false;
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const login = async (email, password, turnstile_token) => {
    const { data } = await api.post("/auth/login", { email, password, turnstile_token });
    if (!data.mfa_required) setUser(data);
    return data;
  };

  const verifyMfa = async (mfa_token, code, trust_device = false) => {
    const { data } = await api.post("/auth/mfa/verify", { mfa_token, code, trust_device });
    setUser(data);
    return data;
  };

  const register = async (payload) => {
    const { data } = await api.post("/auth/register", payload);
    setUser(data);
    return data;
  };

  const loginWithGoogle = async (access_token) => {
    const { data } = await api.post("/v1/auth/google/callback", { access_token });
    if (!data.mfa_required) setUser(data);
    return data;
  };

  const logout = async () => {
    try {
      await api.post("/auth/logout");
    } catch (e) {}
    await offline().then((m) => m.clearLocalData()).catch(() => {});
    setUser(false);
  };

  return (
    <AuthContext.Provider value={{ user, setUser, login, verifyMfa, loginWithGoogle, register, logout, refresh }}>
      {user?.mfa_setup_required && !user.is_profile_incomplete ? <Suspense fallback={null}><MfaSetupModal /></Suspense> : user?.must_change_password ? <Suspense fallback={null}><ForceChangePassword /></Suspense> : children}
      {user?.is_profile_incomplete && <Suspense fallback={null}><CompleteProfileModal /></Suspense>}
      {user && user.id && <Suspense fallback={null}><SessionGuard user={user} /></Suspense>}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);
