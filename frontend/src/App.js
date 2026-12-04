import "@/App.css";
import { lazy, Suspense, useEffect } from "react";
import { BrowserRouter, Routes, Route, Navigate, useLocation } from "react-router-dom";
import { Toaster } from "@/components/ui/sonner";
import { AuthProvider } from "@/context/AuthContext";
import { ConfigProvider } from "@/context/ConfigContext";
import ProtectedRoute from "@/components/ProtectedRoute";
import { AppErrorBoundary, PageLoader } from "@/components/AppErrorBoundary";
import Landing from "@/pages/Landing";
import { setMeta } from "@/lib/seo";

const Layout = lazy(() => import("@/components/Layout"));
const StepUpDialog = lazy(() => import("@/components/StepUpDialog").then((m) => ({ default: m.StepUpDialog })));

// Pages chargées à la demande : l'accueil reste léger sur réseau 2G/3G.
const Login = lazy(() => import("@/pages/Login"));
const ClinicSpace = lazy(() => import("@/pages/ClinicSpace"));
const ClinicInvite = lazy(() => import("@/pages/ClinicInvite"));
const Register = lazy(() => import("@/pages/Register"));
const ProRegister = lazy(() => import("@/pages/ProRegister"));
const ForgotPassword = lazy(() => import("@/pages/ForgotPassword"));
const LegalPage = lazy(() => import("@/pages/LegalPage"));
const SharedPrescription = lazy(() => import("@/pages/SharedPrescription"));
const SharedDocuments = lazy(() => import("@/pages/SharedDocuments"));
const VerifyDocument = lazy(() => import("@/pages/VerifyDocument"));
const ManageAppointment = lazy(() => import("@/pages/ManageAppointment"));
const SecuritySettings = lazy(() => import("@/pages/SecuritySettings"));
const ResetPassword = lazy(() => import("@/pages/ResetPassword"));
const Directory = lazy(() => import("@/pages/Directory"));
const DoctorProfile = lazy(() => import("@/pages/DoctorProfile"));
const Rebook = lazy(() => import("@/pages/Rebook"));
const PatientDashboard = lazy(() => import("@/pages/PatientDashboard"));
const DoctorDashboard = lazy(() => import("@/pages/DoctorDashboard"));
const SecretaryDashboard = lazy(() => import("@/pages/SecretaryDashboard"));
const AdminDashboard = lazy(() => import("@/pages/AdminDashboard"));
const AcceptInvite = lazy(() => import("@/pages/AcceptInvite"));
const AdminLogin = lazy(() => import("@/pages/AdminLogin"));

// Nouvelle page : on repart du haut (le titre n'est jamais caché sous la barre) ; pages privées en noindex.
const PRIVATE = /^\/(medecin\/?$|patient|caisse|encaissement|admin|login|forgot-password|reset-password|securite|o\/|d\/|rdv\/|invitation\/|verifier\/)/;
function ScrollTop() {
  const { pathname, search } = useLocation();
  useEffect(() => { window.scrollTo(0, 0); }, [pathname, search]);
  useEffect(() => {
    let m = document.querySelector('meta[name="robots"]');
    if (!m) { m = document.createElement("meta"); m.name = "robots"; document.head.appendChild(m); }
    m.content = PRIVATE.test(pathname) ? "noindex, nofollow" : "index, follow";
    setMeta();
  }, [pathname]);
  return null;
}

function Shell({ children }) {
  return <Layout>{children}</Layout>;
}

function App() {
  return (
    <div className="App">
      <AuthProvider>
        <ConfigProvider>
          <BrowserRouter>
            <ScrollTop />
            <AppErrorBoundary>
              <Suspense fallback={<PageLoader />}>
                <Routes>
                  <Route path="/" element={<Landing />} />
                  <Route path="/login" element={<Login />} />
                  <Route path="/register" element={<Register />} />
                  <Route path="/inscription-pro" element={<ProRegister />} />
                  <Route path="/forgot-password" element={<ForgotPassword />} />
                  <Route path="/reset-password" element={<ResetPassword />} />
                  <Route path="/conditions-utilisation" element={<LegalPage />} />
                  <Route path="/politique-confidentialite" element={<LegalPage />} />
                  <Route path="/mentions-legales" element={<LegalPage />} />
                  <Route path="/a-propos" element={<LegalPage />} />
                  <Route path="/aide" element={<LegalPage />} />
                  <Route path="/messages-frauduleux" element={<LegalPage />} />
                  <Route path="/cookies" element={<LegalPage />} />
                  <Route path="/supprimer-mon-compte" element={<LegalPage />} />
                  <Route path="/o/:token" element={<SharedPrescription />} />
                  <Route path="/d/:token" element={<SharedDocuments />} />
                  <Route path="/verifier/:code" element={<VerifyDocument />} />
                  <Route path="/rdv/:token" element={<ManageAppointment />} />
                  <Route path="/invitation/:token" element={<AcceptInvite />} />
                  <Route path="/clinique/invitation/:token" element={<ClinicInvite />} />
                  <Route path="/clinique" element={<ProtectedRoute roles={["clinic", "doctor", "secretary"]}><ClinicSpace /></ProtectedRoute>} />
                  <Route path="/admin/connexion" element={<AdminLogin />} />
                  <Route path="/securite" element={<ProtectedRoute roles={["doctor", "secretary", "admin"]}><Shell><SecuritySettings /></Shell></ProtectedRoute>} />

                  <Route path="/annuaire" element={<Shell><Directory /></Shell>} />
                  <Route path="/medecin/:id" element={<Shell><DoctorProfile /></Shell>} />
                  <Route path="/c/:token" element={<Shell><Rebook /></Shell>} />

                  <Route path="/patient" element={<ProtectedRoute roles={["patient"]}><Shell><PatientDashboard /></Shell></ProtectedRoute>} />
                  <Route path="/medecin" element={<ProtectedRoute roles={["doctor", "admin"]}><Shell><DoctorDashboard /></Shell></ProtectedRoute>} />
                  <Route path="/caisse" element={<ProtectedRoute roles={["secretary", "admin"]}><Shell><SecretaryDashboard /></Shell></ProtectedRoute>} />
                  <Route path="/forfaits" element={<Navigate to="/inscription-pro" replace />} />
                  <Route path="/encaissement" element={<Navigate to="/medecin?v=cabinet&s=encaissement" replace />} />
                  <Route path="/admin" element={<ProtectedRoute roles={["admin"]}><Shell><AdminDashboard /></Shell></ProtectedRoute>} />
                </Routes>
              </Suspense>
            </AppErrorBoundary>
          </BrowserRouter>
          <Toaster position="bottom-right" richColors offset={{ bottom: 24, right: 24 }} mobileOffset={{ bottom: 84 }} duration={4000} />
          <Suspense fallback={null}><StepUpDialog /></Suspense>
        </ConfigProvider>
      </AuthProvider>
    </div>
  );
}

export default App;
