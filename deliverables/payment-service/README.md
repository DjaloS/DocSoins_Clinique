# PaymentService — Orchestration Fintech (Guinée Conakry)

Module Node.js / TypeScript découplé pour orchestrer les paiements Mobile Money
dans l'application e-santé **GuiDoc**.

## Passerelles supportées
| Gateway | Flux | Notes |
|---------|------|-------|
| `ORANGE_MONEY` | C2B Push (OTP / USSD) | OAuth2 Bearer, montant GNF sans décimales |
| `YMO` | Paiement natif (Deep Link / Redirection) | retourne une `redirectUrl` |

## Architecture
```
src/
├── types.ts                      # Interface PaymentGateway, PaymentResponse, PaymentMetadata
├── errors.ts                     # PaymentError + traduction des codes opérateurs (FR)
├── config.ts                     # Chargement typé depuis process.env
├── gateways/
│   ├── OrangeMoneyGateway.ts     # OAuth2 + POST paiement + statut
│   └── YmoGateway.ts             # initiation + deep link + statut
├── PaymentFactory.ts             # instancie la bonne passerelle
└── PaymentService.ts             # point d'entrée (initiate / verify)
```

## Dépendances
```bash
npm install axios
npm install -D typescript @types/node
```

## Exemple d'utilisation
```ts
import { PaymentService } from "./src/PaymentService";

const service = new PaymentService(); // configs chargées depuis l'environnement

try {
  // Orange Money (Push USSD)
  const om = await service.initiate("ORANGE_MONEY", 150000, "+224620000003", {
    invoiceId: "INV-001",
    description: "Consultation Dr. Diallo",
    callbackUrl: "https://api.guidoc.com/api/billing/webhook",
  });
  console.log(om.message); // -> message clair pour le secrétariat

  // YMO (Deep Link)
  const ymo = await service.initiate("YMO", 150000, "+224620000003", {
    invoiceId: "INV-002",
    returnUrl: "https://app.guidoc.com/caisse",
  });
  console.log("Rediriger le client vers :", ymo.redirectUrl);

  // Vérification (polling)
  const paid = await service.verify("ORANGE_MONEY", om.operatorReference!);
} catch (err) {
  if (PaymentService.isPaymentError(err)) {
    // err.message est déjà en français, prêt à afficher : "Solde insuffisant", etc.
    console.error("Échec paiement :", err.code, err.message);
  }
}
```

## Gestion des erreurs (réalités Guinée)
Les codes bruts des opérateurs sont traduits en messages clairs pour le secrétariat :
- `Solde insuffisant sur le compte du client.`
- `Timeout USSD : le client n'a pas validé son code PIN à temps.`
- `Numéro invalide : le compte Orange Money n'existe pas.`
- `Service de paiement injoignable. Vérifiez la connexion internet.`

Variables d'environnement : voir `.env.production.example`.
