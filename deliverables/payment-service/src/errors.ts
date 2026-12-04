/**
 * Gestion et traduction des erreurs opérateurs en messages clairs
 * pour le secrétariat médical (réalités réseau/soldes en Guinée).
 */
import { GatewayType } from "./types";

export class PaymentError extends Error {
  constructor(
    public readonly code: string,
    message: string,
    public readonly httpStatus: number = 400,
    public readonly raw?: unknown,
  ) {
    super(message);
    this.name = "PaymentError";
  }
}

/** Numéro guinéen valide : +224 puis 8 ou 9 chiffres, ou format local 6XXXXXXXX. */
export function normalizeGuineaMsisdn(phoneNumber: string): string {
  const digits = (phoneNumber || "").replace(/[^\d]/g, "");
  if (digits.startsWith("224")) return digits;
  if (digits.length === 9 && digits.startsWith("6")) return `224${digits}`;
  if (digits.length === 8) return `224${digits}`;
  throw new PaymentError("INVALID_MSISDN", "Numéro invalide : vérifiez le numéro Mobile Money du client.");
}

const ORANGE_ERROR_MAP: Record<string, string> = {
  "60019": "Solde insuffisant sur le compte du client.",
  insufficient_funds: "Solde insuffisant sur le compte du client.",
  "60001": "Numéro invalide : le compte Orange Money n'existe pas.",
  invalid_msisdn: "Numéro invalide : le compte Orange Money n'existe pas.",
  "60021": "Le client a saisi un code PIN incorrect.",
  wrong_pin: "Le client a saisi un code PIN incorrect.",
  expired: "La demande de paiement a expiré. Relancez l'encaissement.",
  timeout: "Timeout USSD : le client n'a pas validé son code PIN à temps.",
  cancelled: "Le client a annulé la transaction sur son téléphone.",
};

const YMO_ERROR_MAP: Record<string, string> = {
  INSUFFICIENT_BALANCE: "Solde insuffisant sur le portefeuille YMO du client.",
  USER_NOT_FOUND: "Numéro invalide : aucun compte YMO associé.",
  SESSION_EXPIRED: "La session de paiement YMO a expiré. Relancez l'encaissement.",
  CANCELLED_BY_USER: "Le client a annulé le paiement dans l'application YMO.",
  TIMEOUT: "Timeout : le client n'a pas confirmé dans l'application YMO.",
};

/**
 * Traduit un code d'erreur brut opérateur en PaymentError avec message clair.
 */
export function translateOperatorError(
  gateway: GatewayType,
  rawCode: string | number | undefined,
  fallback = "Le paiement a échoué. Réessayez ou proposez un autre moyen de paiement.",
  raw?: unknown,
): PaymentError {
  const code = String(rawCode ?? "unknown").toLowerCase();
  const map = gateway === "ORANGE_MONEY" ? ORANGE_ERROR_MAP : YMO_ERROR_MAP;
  const upper = String(rawCode ?? "");
  const message = map[code] || map[upper] || fallback;
  return new PaymentError(String(rawCode ?? "UNKNOWN"), message, 400, raw);
}

/** Traduit une erreur réseau/axios en message clair. */
export function translateNetworkError(gateway: GatewayType, err: any): PaymentError {
  if (err instanceof PaymentError) return err;
  const code = err?.code;
  if (code === "ECONNABORTED" || /timeout/i.test(err?.message || "")) {
    return new PaymentError("NETWORK_TIMEOUT", "Timeout réseau : connexion opérateur trop lente. Réessayez.", 504, err);
  }
  if (code === "ENOTFOUND" || code === "ECONNREFUSED" || code === "EAI_AGAIN") {
    return new PaymentError("NETWORK_UNREACHABLE", "Service de paiement injoignable. Vérifiez la connexion internet.", 503, err);
  }
  const status = err?.response?.status;
  const operatorCode = err?.response?.data?.code || err?.response?.data?.error_code;
  if (operatorCode) return translateOperatorError(gateway, operatorCode, undefined, err?.response?.data);
  if (status === 401 || status === 403) {
    return new PaymentError("AUTH_FAILED", "Erreur d'authentification avec l'opérateur. Contactez l'administrateur.", 502, err?.response?.data);
  }
  return new PaymentError("UNKNOWN", "Le paiement a échoué pour une raison inconnue. Réessayez.", 502, err?.response?.data);
}
