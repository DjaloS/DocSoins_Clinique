/**
 * Chargement typé de la configuration depuis les variables d'environnement.
 */
import { OrangeMoneyConfig } from "./gateways/OrangeMoneyGateway";
import { YmoConfig } from "./gateways/YmoGateway";

function required(name: string): string {
  const v = process.env[name];
  if (!v) throw new Error(`Variable d'environnement manquante : ${name}`);
  return v;
}

export function loadOrangeConfig(): OrangeMoneyConfig {
  return {
    baseUrl: required("OM_PRODUCTION_URL"),
    clientId: required("OM_CLIENT_ID"),
    clientSecret: required("OM_CLIENT_SECRET"),
    merchantKey: required("OM_MERCHANT_KEY"),
  };
}

export function loadYmoConfig(): YmoConfig {
  return {
    baseUrl: required("YMO_PRODUCTION_URL"),
    apiKey: required("YMO_API_KEY"),
    merchantId: required("YMO_MERCHANT_ID"),
    deepLinkScheme: process.env.YMO_DEEPLINK_SCHEME,
  };
}
