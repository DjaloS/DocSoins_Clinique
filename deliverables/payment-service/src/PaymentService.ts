/**
 * PaymentService — orchestration de haut niveau au-dessus des passerelles.
 *
 * Point d'entrée unique pour le reste de l'application e-santé :
 *   - initiate() : choisit la passerelle via la Factory et lance le paiement.
 *   - verify()   : vérifie le statut d'un paiement auprès de l'opérateur.
 *
 * Toutes les erreurs remontent sous forme de PaymentError, dont le champ
 * `message` est directement affichable au secrétariat médical.
 */
import { GatewayType, PaymentMetadata, PaymentResponse } from "./types";
import { PaymentFactory, PaymentFactoryConfig } from "./PaymentFactory";
import { PaymentError } from "./errors";

export class PaymentService {
  private factory: PaymentFactory;

  constructor(config?: PaymentFactoryConfig) {
    this.factory = new PaymentFactory(config);
  }

  /**
   * Initie un paiement sur la passerelle choisie par l'utilisateur.
   * @param gateway      'ORANGE_MONEY' | 'YMO'
   * @param amount       Montant en GNF (entier, sans décimales)
   * @param phoneNumber  Numéro du client (formats guinéens acceptés)
   */
  async initiate(
    gateway: GatewayType,
    amount: number,
    phoneNumber: string,
    metadata: PaymentMetadata = {},
  ): Promise<PaymentResponse> {
    const gw = this.factory.create(gateway);
    return gw.initiatePayment(amount, phoneNumber, metadata);
  }

  /**
   * Vérifie le statut d'un paiement (polling côté secrétariat ou post-webhook).
   * @returns true si le paiement est confirmé (SUCCESSFUL).
   */
  async verify(gateway: GatewayType, operatorReference: string): Promise<boolean> {
    const gw = this.factory.create(gateway);
    return gw.verifyPayment(operatorReference);
  }

  /** Helper : indique si une erreur est une PaymentError (message prêt à afficher). */
  static isPaymentError(err: unknown): err is PaymentError {
    return err instanceof PaymentError;
  }
}

export { PaymentError } from "./errors";
export * from "./types";
