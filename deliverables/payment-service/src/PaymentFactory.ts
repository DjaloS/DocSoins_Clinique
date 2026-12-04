/**
 * PaymentFactory — instancie la bonne passerelle selon le choix de l'utilisateur.
 */
import { GatewayType, PaymentGateway } from "./types";
import { PaymentError } from "./errors";
import { OrangeMoneyGateway, OrangeMoneyConfig } from "./gateways/OrangeMoneyGateway";
import { YmoGateway, YmoConfig } from "./gateways/YmoGateway";
import { loadOrangeConfig, loadYmoConfig } from "./config";

export interface PaymentFactoryConfig {
  orange?: OrangeMoneyConfig;
  ymo?: YmoConfig;
}

export class PaymentFactory {
  private cache = new Map<GatewayType, PaymentGateway>();

  /**
   * @param config  Configurations explicites (tests/DI). Si absent, chargées depuis l'environnement.
   */
  constructor(private readonly config: PaymentFactoryConfig = {}) {}

  create(type: GatewayType): PaymentGateway {
    const cached = this.cache.get(type);
    if (cached) return cached;

    let gateway: PaymentGateway;
    switch (type) {
      case "ORANGE_MONEY":
        gateway = new OrangeMoneyGateway(this.config.orange ?? loadOrangeConfig());
        break;
      case "YMO":
        gateway = new YmoGateway(this.config.ymo ?? loadYmoConfig());
        break;
      default:
        throw new PaymentError("UNSUPPORTED_GATEWAY", `Passerelle de paiement non supportée : ${type}`, 400);
    }
    this.cache.set(type, gateway);
    return gateway;
  }
}
