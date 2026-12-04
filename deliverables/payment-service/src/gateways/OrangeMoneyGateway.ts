/**
 * OrangeMoneyGateway — Flux C2B Push avec OTP / USSD.
 *
 * Authentification OAuth2 (Bearer token) auprès d'Orange Developer MEA,
 * puis initiation d'un paiement marchand (payload merchant_key, montant en
 * GNF SANS décimales). La confirmation finale arrive via webhook asynchrone ;
 * verifyPayment() interroge le statut à la demande (polling côté secrétariat).
 */
import axios, { AxiosInstance } from "axios";
import { PaymentGateway, PaymentMetadata, PaymentResponse } from "../types";
import { PaymentError, normalizeGuineaMsisdn, translateNetworkError, translateOperatorError } from "../errors";

export interface OrangeMoneyConfig {
  baseUrl: string;        // OM_PRODUCTION_URL
  clientId: string;       // OM_CLIENT_ID
  clientSecret: string;   // OM_CLIENT_SECRET
  merchantKey: string;    // OM_MERCHANT_KEY
}

interface CachedToken {
  token: string;
  expiresAt: number;
}

export class OrangeMoneyGateway implements PaymentGateway {
  readonly type = "ORANGE_MONEY" as const;
  private http: AxiosInstance;
  private tokenCache: CachedToken | null = null;

  constructor(private readonly config: OrangeMoneyConfig) {
    if (!config.baseUrl || !config.clientId || !config.clientSecret || !config.merchantKey) {
      throw new PaymentError("CONFIG_MISSING", "Configuration Orange Money incomplète (vérifiez les variables OM_*).", 500);
    }
    this.http = axios.create({ baseURL: config.baseUrl, timeout: 20_000 });
  }

  /** Récupère (et met en cache) un Bearer token OAuth2. */
  private async getAccessToken(): Promise<string> {
    const now = Date.now();
    if (this.tokenCache && this.tokenCache.expiresAt > now + 30_000) {
      return this.tokenCache.token;
    }
    try {
      const basic = Buffer.from(`${this.config.clientId}:${this.config.clientSecret}`).toString("base64");
      const { data } = await this.http.post(
        "/oauth/v3/token",
        new URLSearchParams({ grant_type: "client_credentials" }).toString(),
        { headers: { Authorization: `Basic ${basic}`, "Content-Type": "application/x-www-form-urlencoded" } },
      );
      const token = data.access_token as string;
      const ttl = Number(data.expires_in ?? 3600) * 1000;
      this.tokenCache = { token, expiresAt: now + ttl };
      return token;
    } catch (err) {
      throw translateNetworkError(this.type, err);
    }
  }

  async initiatePayment(amount: number, phoneNumber: string, metadata: PaymentMetadata): Promise<PaymentResponse> {
    const msisdn = normalizeGuineaMsisdn(phoneNumber);
    // Le GNF n'a pas de sous-unité : on envoie un entier, sans décimales.
    const amountGnf = Math.round(amount);
    if (amountGnf <= 0) throw new PaymentError("INVALID_AMOUNT", "Le montant doit être supérieur à zéro.");

    try {
      const token = await this.getAccessToken();
      const { data } = await this.http.post(
        "/omcoreapis/1.0.2/mp/pay",
        {
          merchant_key: this.config.merchantKey,
          currency: "GNF",
          amount: amountGnf,
          customer_msisdn: msisdn,
          order_id: metadata.invoiceId,
          description: metadata.description ?? "Consultation médicale",
          notif_url: metadata.callbackUrl,
        },
        { headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" } },
      );

      const status = String(data.status ?? "").toUpperCase();
      if (status === "FAILED" || status === "REJECTED") {
        throw translateOperatorError(this.type, data.code ?? data.error_code, undefined, data);
      }

      return {
        success: true,
        status: status === "SUCCESSFUL" ? "SUCCESSFUL" : "PENDING",
        gateway: this.type,
        flow: "USSD_PUSH",
        operatorReference: data.pay_token ?? data.txnid ?? data.transaction_id,
        ussdCode: "#144#",
        message: "Demande envoyée. Le client doit valider le paiement avec son code PIN sur son téléphone.",
        raw: data,
      };
    } catch (err) {
      throw translateNetworkError(this.type, err);
    }
  }

  async verifyPayment(operatorReference: string): Promise<boolean> {
    try {
      const token = await this.getAccessToken();
      const { data } = await this.http.get(`/omcoreapis/1.0.2/mp/paymentstatus/${encodeURIComponent(operatorReference)}`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      return String(data.status ?? "").toUpperCase() === "SUCCESSFUL";
    } catch (err) {
      throw translateNetworkError(this.type, err);
    }
  }
}
