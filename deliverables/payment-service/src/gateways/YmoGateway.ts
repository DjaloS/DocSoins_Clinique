/**
 * YmoGateway — Flux de paiement mobile natif YMO (Deep Linking / Redirection).
 *
 * Génère une requête de paiement puis retourne l'URL de redirection (deep link
 * de l'application YMO) que le secrétariat présente au client (QR/redirection).
 * La confirmation arrive via webhook ; verifyPayment() interroge le statut.
 */
import axios, { AxiosInstance } from "axios";
import { PaymentGateway, PaymentMetadata, PaymentResponse } from "../types";
import { PaymentError, normalizeGuineaMsisdn, translateNetworkError, translateOperatorError } from "../errors";

export interface YmoConfig {
  baseUrl: string;      // YMO_PRODUCTION_URL
  apiKey: string;       // YMO_API_KEY
  merchantId: string;   // YMO_MERCHANT_ID
  /** Schéma deep link de l'app YMO (ex: "ymo://pay"). */
  deepLinkScheme?: string;
}

export class YmoGateway implements PaymentGateway {
  readonly type = "YMO" as const;
  private http: AxiosInstance;

  constructor(private readonly config: YmoConfig) {
    if (!config.baseUrl || !config.apiKey || !config.merchantId) {
      throw new PaymentError("CONFIG_MISSING", "Configuration YMO incomplète (vérifiez les variables YMO_*).", 500);
    }
    this.http = axios.create({
      baseURL: config.baseUrl,
      timeout: 20_000,
      headers: { "X-Api-Key": config.apiKey, "Content-Type": "application/json" },
    });
  }

  async initiatePayment(amount: number, phoneNumber: string, metadata: PaymentMetadata): Promise<PaymentResponse> {
    const msisdn = normalizeGuineaMsisdn(phoneNumber);
    const amountGnf = Math.round(amount); // GNF entier, sans décimales
    if (amountGnf <= 0) throw new PaymentError("INVALID_AMOUNT", "Le montant doit être supérieur à zéro.");

    try {
      const { data } = await this.http.post("/v1/payments/initiate", {
        merchant_id: this.config.merchantId,
        amount: amountGnf,
        currency: "GNF",
        customer_msisdn: msisdn,
        external_reference: metadata.invoiceId,
        description: metadata.description ?? "Consultation médicale",
        callback_url: metadata.callbackUrl,
        return_url: metadata.returnUrl,
      });

      if (String(data.status ?? "").toUpperCase() === "FAILED") {
        throw translateOperatorError(this.type, data.error_code ?? data.code, undefined, data);
      }

      const reference = data.transaction_id ?? data.reference;
      const scheme = this.config.deepLinkScheme ?? "ymo://pay";
      const redirectUrl: string =
        data.deep_link ?? data.redirect_url ?? `${scheme}?ref=${encodeURIComponent(reference)}&amount=${amountGnf}`;

      return {
        success: true,
        status: "PENDING",
        gateway: this.type,
        flow: "REDIRECT",
        operatorReference: reference,
        redirectUrl,
        message: "Redirigez le client vers l'application YMO pour confirmer le paiement.",
        raw: data,
      };
    } catch (err) {
      throw translateNetworkError(this.type, err);
    }
  }

  async verifyPayment(operatorReference: string): Promise<boolean> {
    try {
      const { data } = await this.http.get(`/v1/payments/${encodeURIComponent(operatorReference)}/status`);
      return String(data.status ?? "").toUpperCase() === "SUCCESSFUL";
    } catch (err) {
      throw translateNetworkError(this.type, err);
    }
  }
}
