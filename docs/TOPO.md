# DocSoins : situation du projet (29/11/2026, aperçu)

Lu dans le code, la base de l'aperçu et la liste des Secrets (noms seulement). « inconnu » = non trouvé.

## 1. Formules et accès

| Formule | Prix / mois | Ce qu'elle ouvre (bloqué côté serveur) |
|---|---|---|
| Patient | gratuit | aucune formule patient dans le code |
| ESSAI | 0 GNF, 60 jours | tout, puis blocage des comptes médecin et secrétaire |
| INDEPENDANT (Praticien Indépendant) | 100 000 GNF | 1 praticien, secrétariat en option à 50 000 GNF, pas d'IA |
| CABINET (Cabinet & Spécialiste) | 250 000 GNF | secrétariat avec 2 postes, 50 IA |
| CLINIQUE (Clinique & Centre Médical) | 600 000 GNF | tout CABINET, plus `clinic_access`, 10 praticiens, 10 postes, 200 IA |

- Valeurs : `backend/subscription_lock.py` (`PLANS`). Aucune valeur modifiée par l'admin dans l'aperçu (`plan_settings` vide), donc 10 praticiens et 10 postes partout. Les valeurs 6 et 3 vues par le client viennent probablement de la base de production (inconnu).
- Accès à la formule Clinique :

| Accès | Paiement | État |
|---|---|---|
| Essai en libre-service (« Essayer 2 mois gratuitement », `POST /api/clinic/trial`) | non | fait, 1 par compte, durée `clinic_trial_days` (60 par défaut) |
| Admin > DocSoins Clinique > « Créer une clinique » (essai, pilote, abonnement) | non pour essai et pilote | fait, invitation du directeur |
| Admin > Activer un forfait à la main (Clinique) | manuel | fait, crée la clinique |
| Souscription payante Djomy | oui | code fait ; les identifiants Djomy sont présents dans les Secrets ; paiement réel non vérifié |

- Interrupteur global « mode Clinique » : allumé dans l'aperçu. En production : inconnu.

## 2. Interface Clinique

| Où | Qui | Condition |
|---|---|---|
| Lien « Espace clinique » en bas de la barre du médecin (`DoctorSideNav`) | doctor | interrupteur allumé, membre actif, clinique accessible |
| Bouton « Visites » dans la barre du secrétariat (`SecretarySideNav`) | secretary | le menu Visites figure dans ses droits Clinique |
| Page d'accueil `/clinique` | comptes de rôle clinic | connexion |
| Espace `/clinique` (menu `ClinicNav` filtré par rôle et modules) | membres | mêmes conditions |

Il y a aujourd'hui deux espaces séparés : le cabinet (`/medecin`, `/caisse`) et la clinique (`/clinique`, avec son propre menu). Il n'existe pas de menu unique.

## 3. Comptes des services

- Rôles Clinique (`clinic_permissions.py`, `ROLES`) : directeur, administratrice, secretaire, medecin, infirmier, laboratoire, pharmacie. Sage-femme et aide-soignant : absents.
- Création des comptes : le directeur ou l'administratrice invite par e-mail (Équipe et droits). L'admin DocSoins invite le directeur, qui reçoit aussi le rôle administratrice. Un invité sans compte en crée un depuis l'invitation.
- Quotas : seuls les praticiens (rôle medecin, membres et invitations) sont limités, par `practitioners` de la formule CLINIQUE (10). Les postes de secrétariat du cabinet (`secretary_seats`) ne s'appliquent pas aux membres de la clinique. Pas d'autre quota par rôle.

## 4. Parcours de visite

| Étape | État |
|---|---|
| Accueil (arrivée, numéro, ticket, départ, parti avant la fin) | fait |
| Préparation infirmière (constantes, IMC) | fait |
| Consultation (motif, diagnostic, résultats, contrôle, compte rendu) | fait (API testée, clics non testés) |
| Prescription (3 colonnes, allergies, envoi par service) | fait, bloc qualité non appliqué |
| Laboratoire | fait |
| Soins (fiches, prises visées) | fait |
| Pharmacie (délivrance, solde, équivalent) | fait |
| Facturation (récapitulatif sans montant) | fait, aucun lien avec un logiciel de facturation |

## 5. Fiches et documents

| Élément | État |
|---|---|
| Fiche de consultation clinique | écran fait ; pas de fiche imprimable dédiée |
| Résultats de laboratoire | valeurs, unité, plage min et max saisies à la main, seuils critiques par défaut. Références par âge et par sexe : absentes |
| Impressions | ordonnance PDF signée avec QR, compte rendu PDF signé, résultat d'analyses, bon de délivrance, ticket |

## 6. Problèmes connus

- **Test du secrétariat (`test_iter49_secretariat`)** : 6 échecs et 2 erreurs. Les assertions montrent des écarts entre ce que le test attend et le comportement actuel :
  - route de démonstration absente (404) ;
  - invitation acceptée au lieu d'être refusée (200 au lieu de 409) ;
  - messages de connexion des comptes suspendus et de démonstration (401 au lieu de 403) ;
  - 4 erreurs de données absentes (`NoneType`).
  La cause exacte est inconnue. Ce test écrit en base : il crée et supprime une invitation « TEST_Full ».
- **Données de test restantes** :
  - comptes test-medecin, test-medecin2, test-secretaire et test-patient @docsoins.test ;
  - test-clinique-forfait@docsoins.com ;
  - un patient sans e-mail ;
  - aucune invitation « TEST_Full » restante ;
  - « Clinique de test » en essai, appartenant à dr.diallo@keneya.gn, créée le 29/11 à 3 h 11 (origine inconnue ; aucun script de test ne crée de clinique à ce nom).
- **DEMO_MODE** : `true` dans l'aperçu. Sa valeur en production est inconnue (le slot existe).
- **Djomy** : `DJOMY_API_URL`, `DJOMY_CLIENT_ID`, `DJOMY_CLIENT_SECRET` présents en test et en production. `DJOMY_WEBHOOK_SECRET` absent. `SUBSCRIPTION_SIMULATION` présent mais non utilisé dans le code.
- **Autres secrets absents** : Twilio, `GUIDOC_SMS_SECRET_KEY`, `GUIDOC_SMS_SERVICE_KEY`, modèles WhatsApp, `GOOGLE_CLIENT_SECRET`.

## 7. Domaine et déploiement

- État du déploiement de ce projet et lien actuel avec docsoins.com : inconnu (non revérifié).
- Une vérification plus ancienne indiquait que ce fork n'était relié à aucun déploiement ni domaine.
- `FRONTEND_URL`, `BACKEND_PUBLIC_URL` et `REACT_APP_PUBLIC_SITE_URL` sont présents dans les Secrets.
