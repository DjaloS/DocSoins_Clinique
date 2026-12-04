/**
 * Types partagés du module PaymentService (e-santé Guinée Conakry).
 */

export type GatewayType = "ORANGE_MONEY" | "YMO";
export type PaymentStatus = "PENDING" | "SUCCESSFUL" | "FAILED";
export type PaymentFlow = "USSD_PUSH" | "REDIRECT";

export interface PaymentResponse {
  success: boolean;
  status: PaymentStatus;
  gateway: GatewayType;
  flow: PaymentFlow;
  /** Référence opérateur à conserver pour verifyPayment(). */
  operatorReference?: string;
  /** Deep link / URL de redirection (flux YMO). */
  redirectUrl?: string;
  /** Code USSD à communiquer au client (flux Orange Money). */
  ussdCode?: string;
  /** Message clair destiné au secrétariat médical. */
  message: string;
  raw?: unknown;
}

export interface PaymentMetadata {
  invoiceId?: string;
  patientName?: string;
  doctorId?: string;
  description?: string;
  /** Webhook de notification asynchrone de l'opérateur. */
  callbackUrl?: string;
  /** URL de retour après paiement (flux YMO redirection). */
  returnUrl?: string;
  [key: string]: unknown;
}

/**
 * Contrat standard que chaque passerelle de paiement doit implémenter.
 */
export interface PaymentGateway {
  readonly type: GatewayType;
  initiatePayment(amount: number, phoneNumber: string, metadata: PaymentMetadata): Promise<PaymentResponse>;
  verifyPayment(operatorReference: string): Promise<boolean>;
}
