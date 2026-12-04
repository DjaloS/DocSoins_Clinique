import { useEffect, useState } from "react";
import api from "@/lib/api";

// État du mode Clinique pour l'utilisateur connecté ({ enabled:false } si l'interrupteur est coupé).
export const useClinicMe = () => {
  const [me, setMe] = useState(null);
  const load = () => api.get("/clinic/me").then(({ data }) => setMe(data)).catch(() => setMe({ enabled: false }));
  useEffect(() => { load(); }, []);
  return [me, load];
};

// Médecin membre d'une clinique active (mode clinique) : renvoie le profil clinique, sinon null.
export const useDoctorClinic = (enabled = true) => {
  const [me, setMe] = useState(null);
  useEffect(() => { if (enabled) api.get("/clinic/me").then(({ data }) => setMe(data)).catch(() => setMe(null)); }, [enabled]);
  return me?.enabled && me.clinics?.length && me.roles?.includes("medecin") ? me : null;
};

export const errText = (e) => {
  if (e && !e.response) return "Connexion impossible. Vérifiez le réseau puis réessayez : rien n'a été perdu.";
  const d = e?.response?.data?.detail;
  return typeof d === "string" ? d : typeof d?.message === "string" ? d.message : "Une erreur est survenue. Réessayez.";
};

// Heure au format « 8 h 05 », toujours à l'heure de la clinique (même instant = même affichage pour tous).
export const CLINIC_TZ = "Africa/Conakry";
export const fmtTime = (iso) => {
  if (!iso) return "";
  const [h, m] = new Date(iso).toLocaleTimeString("fr-FR", { timeZone: CLINIC_TZ, hour: "2-digit", minute: "2-digit", hour12: false }).split(":");
  return `${Number(h)} h ${m}`;
};
export const hhmmClinic = (iso) => (iso ? new Date(iso).toLocaleTimeString("fr-FR", { timeZone: CLINIC_TZ, hour: "2-digit", minute: "2-digit", hour12: false }) : "");

export const dayHm = (iso) => (iso ? `${clinicToday(new Date(iso)) === clinicToday() ? "Aujourd'hui" : new Date(iso).toLocaleDateString("fr-FR", { day: "numeric", month: "short", timeZone: CLINIC_TZ })} · ${fmtTime(iso)}` : "");
export const seatsTxt = (used, limit) => { const free = Math.max(0, limit - used); return `${used} membre${used > 1 ? "s" : ""} · ${free ? `${free} place${free > 1 ? "s" : ""} libre${free > 1 ? "s" : ""}` : "complet"}`; };
export const clinicDate = (d = new Date()) => { const s = d.toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long", year: "numeric", timeZone: CLINIC_TZ }); return `${s.charAt(0).toUpperCase()}${s.slice(1)}, ${fmtTime(d.toISOString())}`; };
export const clinicToday = (d = new Date()) => d.toLocaleDateString("en-CA", { timeZone: CLINIC_TZ });
export const fmtDateTime = (iso) => (iso ? `${new Date(iso).toLocaleDateString("fr-FR")} à ${fmtTime(iso)}` : "");

export const fmtDay = (day) => (day ? day.split("-").reverse().join("/") : "");

export const fmtMinutes = (m) => (m == null ? "" : m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, "0")}`);

export const TIMEZONES = [
  ["Africa/Conakry", "Guinée (Conakry)"], ["Africa/Dakar", "Sénégal (Dakar)"], ["Africa/Bamako", "Mali (Bamako)"],
  ["Africa/Abidjan", "Côte d'Ivoire (Abidjan)"], ["Africa/Ouagadougou", "Burkina Faso"], ["Africa/Lagos", "Afrique de l'Ouest (UTC+1)"],
];
