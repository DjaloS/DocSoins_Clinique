import { useState } from "react";
import { Loader2 } from "lucide-react";

const CLIENT_ID = process.env.REACT_APP_GOOGLE_CLIENT_ID;
const SRC = "https://accounts.google.com/gsi/client";
let loader;

const loadGis = () => {
  if (window.google?.accounts?.oauth2) return Promise.resolve();
  loader = loader || new Promise((resolve, reject) => {
    const s = document.createElement("script");
    s.src = SRC; s.async = true; s.onload = resolve; s.onerror = reject;
    document.head.appendChild(s);
  });
  return loader;
};

const GoogleG = () => (
  <svg viewBox="0 0 48 48" className="w-5 h-5" aria-hidden="true">
    <path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z" />
    <path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z" />
    <path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z" />
    <path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z" />
  </svg>
);

// Bouton « Continuer avec Google » (patients) ; renvoie un access_token vérifié côté serveur.
export const GoogleButton = ({ onCredential, disabled }) => {
  const [busy, setBusy] = useState(false);
  if (!CLIENT_ID) return null;

  const start = async () => {
    setBusy(true);
    try {
      await loadGis();
      window.google.accounts.oauth2.initTokenClient({
        client_id: CLIENT_ID, scope: "openid email profile", prompt: "select_account",
        callback: async (r) => { if (r.access_token) await onCredential(r.access_token); setBusy(false); },
        error_callback: () => setBusy(false),
      }).requestAccessToken();
    } catch { setBusy(false); }
  };

  return (
    <div data-testid="google-login-section">
      <div className="flex items-center gap-3 my-4 text-xs text-[#5B6B7A]"><span className="h-px flex-1 bg-[#E2E8F0]" />ou<span className="h-px flex-1 bg-[#E2E8F0]" /></div>
      <button type="button" onClick={start} disabled={busy || disabled} data-testid="google-login-btn"
        className="w-full h-12 flex items-center justify-center gap-3 rounded-xl border border-[#CBD5E1] bg-white text-[15px] font-semibold text-[#0B3A5C] transition-[background-color,border-color,transform] duration-150 hover:bg-[#F4F6F8] hover:border-[#1F5FD1] active:scale-[0.99] disabled:opacity-60">
        <span className="w-6 h-6 flex items-center justify-center shrink-0">{busy ? <Loader2 className="w-5 h-5 animate-spin text-[#4285F4]" /> : <GoogleG />}</span>
        Continuer avec Google
      </button>
      <p className="text-[11px] text-center text-[#5B6B7A] mt-2">Connexion Google réservée aux patients</p>
    </div>
  );
};
