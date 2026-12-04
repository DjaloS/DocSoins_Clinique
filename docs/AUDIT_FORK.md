# Audit du fork DocSoins (mode Clinique) · lecture seule

Rédigé le 2026-11-29 en lisant le code, les routes et la base de l'aperçu (lecture seule). Aucun code, aucune donnée, aucune configuration modifiés. Aucun test lancé, aucune capture : **rien n'a été cliqué dans les écrans pour cet audit**. « OK » signifie « présent dans le code, avec le fichier et la route » ; les vérifications par appels d'API faites lors des étapes précédentes sont signalées « API vérifiée (étape précédente) ».

## 1. Identité

| Élément | Valeur |
|---|---|
| Dépôt | `origin https://github.com/DjaloS/Nymba_Soin.git` |
| Branche | `main` |
| Dernier commit | `80f1da0`, 2026-11-29 10:47 UTC (« Le paiement en ligne est maintenant coupé… ») |
| Nombre de commits | 293 (premier : 2026-10-01) |
| Point de comparaison « base » | commit `d237fce` (2026-11-29 01:07 UTC), dernier commit avant le premier commit Clinique `9b1bf22` (« étape A1a ») |

**C'est bien le fork** : il contient `backend/scripts/demo_atla.py`, `backend/routers/clinic_team.py`, `clinic_visits.py`, `clinic_consult.py`, `clinic_services.py`, `clinic_loop.py`, et la clinique `DEMO-ATLA-CLINIQUE` existe dans la base de l'aperçu.

**Non vérifiable** : le fichier `docs/AUDIT_PROFILS.md` de la base n'est pas dans ce dépôt. La comparaison « base » est donc faite contre le commit `d237fce` (diff : 67 fichiers, +5 938 / −188 lignes hors tests). Le mode Clinique existait déjà partiellement à `d237fce` (`clinic_mode.py`, `TeamView.jsx`, `ClinicNav.jsx`, `AdminClinicMode.jsx`) : ce n'est pas exactement l'état « onglet Clinique en lecture » décrit pour la base.

## 2. Socle commun du mode Clinique

- Entrée : route `/clinique` (`frontend/src/App.js`, `ProtectedRoute roles=["clinic","doctor","secretary"]`), page `pages/ClinicSpace.jsx`, menu `components/clinic/ClinicNav.jsx`.
- Menus calculés par le serveur : `clinic_permissions.MENUS` + `menus_for()` ; servis par `GET /api/clinic/me`.
- Droits : `clinic_permissions.MATRIX` (r/w par ressource), contrôle par `clinic_access(resource, action)` (`routers/clinic_mode.py`). Contenu médical (`MEDICAL_RESOURCES`) jamais délégable.
- Modules par clinique (`MODULES`) : laboratoire, soins, pharmacie, écran de salle, téléconsultation : éteints par défaut ; DEMO-ATLA : lab, soins, pharmacie allumés.
- Menus réels (calculés depuis le code, modules lab/soins/pharmacie allumés) :

| Rôle | Menu, dans l'ordre |
|---|---|
| Directeur | Accueil · Visites · Activité · Équipe et droits · Options · Journal |
| Administratrice (défaut) | Accueil · Visites · Récapitulatif de facturation · Activité |
| Administratrice (délégation équipe) | … + Équipe et droits |
| Secrétaire | Accueil · Visites · Récapitulatif de facturation |
| Médecin | Accueil · Visites · Mes patients · Échanges avec les services · Documents · Laboratoire |
| Infirmier | Accueil · Visites · Soins infirmiers |
| Laboratoire | Accueil · Visites · Laboratoire |
| Pharmacie | Accueil · Visites · Pharmacie |

Pas d'autre rôle clinique que ces 7 (`ROLES`). Rôles applicatifs hors clinique : patient, doctor, secretary, admin, clinic (compte créé par invitation).

## 3. Comptes de démonstration (DEMO-ATLA)

- Script : `backend/scripts/demo_atla.py` (création, `purge` pour supprimer). Clinique `DEMO-ATLA-CLINIQUE` « Clinique Atlantique », `billing.mode = pilot` sans fin, `status ACTIVE`.
- Mot de passe commun : `Atlantique2026` (voir `/app/memory/test_credentials.md`). Connexion sans captcha seulement si `demo_enabled()` (DEMO_MODE=true et base locale) et `users.demo_tag = "DEMO-ATLA"` (`backend/auth.py`).
- Membres lus dans `clinic_members` :

| E-mail | Rôle | Service | Fonction | Niveau |
|---|---|---|---|---|
| kane@ | directeur | Direction | - | - |
| sylla@ | administratrice | Direction | - | - |
| toure.secretariat@ | secretaire | secretariat | Secrétaire | responsable |
| camara.secretariat@ | secretaire | secretariat | Secrétaire | agent |
| bah.infirmerie@ | infirmier | infirmerie | Infirmier | responsable |
| conde.infirmerie@ | infirmier | infirmerie | Infirmier | agent |
| barry.medecin@ | medecin | medecins | Médecin | responsable |
| soumah.medecin@ | medecin | medecins | Médecin | agent |
| keita.labo@ | laboratoire | laboratoire | Responsable du laboratoire | responsable (valide) |
| diallo.labo@ | laboratoire | laboratoire | **Responsable du laboratoire** (incohérent) | agent (ne valide pas) |
| sow.pharmacie@ | pharmacie | pharmacie | Pharmacien | responsable |
| cisse.pharmacie@ | pharmacie | pharmacie | Pharmacien | agent |

- Places DEMO-ATLA : 3 par service, 1 administratrice, 1 directeur ; délégation : équipe non, listes non, parcours oui.
- Autres cliniques présentes : `DEMO-CLINIQUE-A`, `DEMO-CLINIQUE-B` (démos `clinic_demo.py`), et `024c7d6d…` « test » (essai créé le 2026-11-29 à 10:48 par un compte médecin, après le dernier commit : probablement votre essai ; non modifié).

---

## 4. Secrétariat (rôle `secretaire`)

**A. Menu** : Clinique : Accueil · Visites · Récapitulatif de facturation. Cabinet (`/caisse`, `SecretarySideNav.jsx`) : menu de la base + entrée « Visites » ajoutée si le membre a le menu `visites` (lien vers `/clinique?v=visites`).

**B. Écrans** : `VisitsView.jsx` (liste du jour par statut, recherche patient, « À suivre après départ »), `NewVisitDialog.jsx`, `CoverageFields.jsx`, `VisitLoop.jsx` (départ, parcours), récap `GET /api/clinic/billing`.

**C. Actions** :
| Bouton | Route | Effet |
|---|---|---|
| Sans rendez-vous / Labo seul (ordonnance externe) | `POST /api/clinic/visits` | crée la visite (sans RDV : marquée arrivée) |
| Rechercher / Créer la fiche | `GET /api/clinic/patients/search`, `POST /api/clinic/patients` | identité seule |
| Marquer arrivé | `POST /api/clinic/visits/{id}/arrive` (corps : prise en charge) | statut arrivé, numéro AAMMJJ-NNN, `coverage` |
| Ticket | `GET /api/clinic/visits/{id}/ticket` | impression du ticket |
| Départ / Confirmer le départ / Parti avant la fin | `POST /visits/{id}/status`, `GET /visits/{id}/open-items`, `POST /visits/{id}/left-early` | statut parti ; suivi si résultat attendu |
| Suivi fait | `POST /api/clinic/followups/{id}/done` | ferme le suivi |
| Parcours | `GET /api/clinic/visits/{id}/journey` | étapes et durées, sans médical |
| Récapitulatif : marquer | `POST /api/clinic/billing/{vid}` | facturation sans montant |

**D.** Prise en charge facultative (assurance, n° assuré, matricule, bon oui/non + n°). Aucun champ médical ; `motif` masqué pour la secrétaire (`clinic_visits._out`). Interdits : dossier médical, résultats, ordonnances (403 `DENIED_MEDICAL`).

**E.** Arrivée vers file infirmerie (`GET /nursing/patients`) et file médecin (`GET /doctor/queue`). Résultat attendu après départ : ligne « résultat attendu pour ce patient » + téléphone. **Aucun lien vers la Caisse du cabinet** (le récap clinique est sans montant).

**F.**
- IDENTIQUE à la base : écrans cabinet `SecretaryDashboard.jsx`, `components/staff/*` (aucune modification depuis `d237fce`) ; `routers/secretariat.py` modifié de 12 lignes seulement pour l'activation manuelle de formule avec clinique (côté admin, pas côté secrétaire).
- AJOUTÉ : entrée « Visites » dans `SecretarySideNav.jsx` ; tout l'écran Visites clinique ; prise en charge à l'arrivée ; suivi après départ.
- PARTIEL / NON TESTÉ AU CLIC : dialogue « Marquer arrivé » avec prise en charge, affichage du suivi « résultat attendu » (API vérifiée à l'étape précédente, écran non cliqué).

**G.** toure.secretariat (responsable), camara.secretariat (agent).

## 5. Infirmiers (rôle `infirmier` ; fonctions Infirmier, Sage-femme, Aide-soignant)

**A.** Accueil · Visites · Soins infirmiers (module `nursing`).
**B.** `NursingSpace.jsx` : patients arrivés, constantes, soins prescrits par horaire.
**C.** Constantes : `POST /api/clinic/nursing/visits/{vid}/vitals` ; « Fait » / « Non fait » (motif obligatoire) : `POST /api/clinic/nursing/requests/{rid}/doses` ; changement de statut de la demande : `POST /api/clinic/requests/{rid}/status`.
**D.** Visa (nom + heure) par geste ; motif obligatoire pour « Non fait ».
**E.** Constantes visibles du médecin (`GET /visits/{vid}/consult`) ; soin non fait signalé au médecin (retours des services). **Soin non réalisé vers Caisse : absent.**
**F.** IDENTIQUE : rien (absent de la base). AJOUTÉ : tout. NON TESTÉ AU CLIC : tout l'écran.
**Responsable (bah)** : carte « Mon service » sur l'Accueil (`ListsEditor.jsx > MyService`, `GET /api/clinic/my-service`). Pas de validation propre à l'infirmerie (n'existe pas dans le code).
**G.** bah.infirmerie (responsable), conde.infirmerie (agent).

## 6. Médecin (rôle `medecin`)

**A.** Clinique : Accueil · Visites · Mes patients · Échanges avec les services · Documents · Laboratoire. Cabinet (`/medecin`) : menu de la base, `DoctorSideNav.jsx` modifié de 2 lignes (lien Clinique conditionné à l'accès).
**B.** `ConsultScreen.jsx` (bandeau « Assuré : oui/non », onglets `VisitTabs.jsx` : consultation, prescription `Prescribe.jsx`, retours `ServiceReturns.jsx`, résultats, compte rendu), file `DoctorQueue` avec « Suivi des demandes » (`PendingResults.jsx`), alertes `DoctorAlerts.jsx`.
**C.**
| Bouton | Route |
|---|---|
| Ouvrir / démarrer | `POST /visits/{vid}/start`, `GET/PUT /visits/{vid}/consult` |
| Envoyer aux services / Enregistrer sans envoyer | `POST /visits/{vid}/orders` (idempotent, versionné) |
| Terminer / Attendre les services | `POST /visits/{vid}/finish` |
| Accepter l'équivalent / Garder le produit prescrit | `POST /requests/{rid}/lines/{line}/equivalent` |
| Annuler ce qui n'est pas encore fait | `POST /requests/{rid}/cancel` |
| Contrôle avant clôture | `GET/POST /visits/{vid}/control` |
| Compte rendu : Rédiger / Refaire le brouillon (IA) / Signer / Nouvelle version / Imprimer / Remettre dans l'espace patient | `GET/POST /visits/{vid}/report`, `PUT /reports/{rid}`, `POST /reports/{rid}/sign`, `/new-version`, `GET /reports/{rid}/print`, `POST /reports/{rid}/share` |
| Suivi des demandes : Voir les résultats / Vu | `GET /doctor/pending-results`, `POST /doctor/pending-results/{id}/seen` |
| Alertes | `GET /alerts`, `POST /alerts/{id}/read` |
**D.** Allergies (alerte, « Confirmer quand même »), catalogues (`GET /catalog/{kind}`), ordonnance clinique signée PDF (`routers/prescriptions.py`, `lib/clinicPrint.js`).
**E.** Prescription vers labo / soins / pharmacie en un envoi ; résultats validés et documents importés dans Résultats ; rupture pharmacie et équivalents vers médecin.
**F.** IDENTIQUE : espace cabinet du médecin (DoctorDashboard non modifié depuis `d237fce`). AJOUTÉ : tout l'espace clinique. NON TESTÉ AU CLIC : consultation complète, compte rendu IA, impression.
**G.** barry.medecin, soumah.medecin.

## 7. Laboratoire (rôle `laboratoire`)

**A.** Accueil · Visites · Laboratoire (module `lab`).
**B.** `LabSpace.jsx` (demandes, saisie, import `LabPhoto.jsx`, versions), externe (labo seul).
**C.**
| Bouton | Route | Effet |
|---|---|---|
| En cours (prélevé) | `POST /requests/{rid}/status` | statut en cours |
| Ajouter une valeur / Enregistrer | `PUT /lab/requests/{rid}/results` | passe « À valider » |
| Prendre une photo / Joindre une photo, un scan ou un PDF / Remplacer | `POST /lab/requests/{rid}/photo` (multipart, `replace`) | chiffré AES-256-GCM (`security.encrypt_bytes`), stockage objet, « À valider », historique gardé |
| Valider | `POST /lab/requests/{rid}/validate` | réservé à `can_validate_lab` (responsable) |
| Corriger | `POST /lab/requests/{rid}/correct` | nouvelle version |
| Imprimer | `GET /lab/requests/{rid}/print` | |
| Valeurs critiques | `GET/PUT /lab/critical` | |
| Labo externe | `POST /lab/external`, `GET /lab/external-visits` | |
**D.** Image ou PDF, 10 Mo maximum ; import impossible après validation.
**E.** Validation vers alerte « Résultat prêt » au médecin, suivi après départ mis à jour.
**F.** AJOUTÉ : tout. API vérifiée (étape précédente) : import PDF, remplacement, refus agent (403), validation responsable, saisie seule. NON TESTÉ AU CLIC : écran, appareil photo du téléphone.
**G.** keita.labo (valide), diallo.labo (agent).

## 8. Pharmacie (rôle `pharmacie`)

**A.** Accueil · Visites · Pharmacie (module `pharmacy`).
**B.** `PharmacySpace.jsx`.
**C.** Délivrer / En partie / Indisponible : `POST /pharmacy/requests/{rid}/lines/{line_id}` ; Proposer un équivalent : `POST /pharmacy/requests/{rid}/lines/{line_id}/propose` ; Terminer la délivrance : `POST /pharmacy/requests/{rid}/close` ; Imprimer le bon.
**D.** Allergies visibles (`allergies r`), ordonnance en lecture.
**E.** Rupture et équivalent vers médecin ; accord médecin `POST /requests/{rid}/lines/{line}/approve-equivalent`.
**F.** AJOUTÉ : tout. NON TESTÉ AU CLIC : tout l'écran. Pas de stock (n'existe pas).
**G.** sow.pharmacie, cisse.pharmacie.

## 9. Administratrice (rôle `administratrice`)

**A.** Accueil · Visites · Récapitulatif de facturation · Activité ; + Équipe et droits si délégation « équipe ».
**B.** Comme le secrétariat pour les données administratives (`ADMIN_DATA`) ; Activité (`GET /api/clinic/dashboard`, carte « Résultats attendus après départ » avec « En retard » > 1 h) ; listes sur l'Accueil si délégation « listes ».
**C.** Délégation lue par `delegated()` (`clinic_permissions.py`) ; réglée seulement par le directeur (`PUT /api/clinic/team/delegation`).
**D. Interdits (dans le code)** : modifier ou suspendre le directeur (`team_update`, 403), créer un compte de direction (`_director_only_roles`), contenu médical (jamais délégable : `can()` ignore `extra` pour `MEDICAL_RESOURCES`).
**F.** AJOUTÉ : délégation, interdits. API vérifiée (étape précédente) : 403 sans délégation, 200 avec, 403 sur suspension du directeur. NON TESTÉ AU CLIC.
**G.** sylla.

## 10. Directeur (rôle `directeur`)

**A.** Accueil · Visites · Activité · Équipe et droits · Options · Journal.
**B.** `TeamView.jsx` : 3 cartes (Comptes créés x / y, Services complets, Services), Direction (+ cases de délégation), Services (responsable, places, Créer un compte / Demander une augmentation / Demande envoyée), Membres des services (Suspendre, Réactiver, Modifier fonction/niveau, spécialité et signature des médecins ; invitations : Renvoyer, Annuler). `OptionsView.jsx` (infos clinique, modules, listes `ListsEditor`), `AuditView.jsx` (journal paginé).
**C.**
| Action | Route |
|---|---|
| Équipe | `GET /api/clinic/team` |
| Créer un compte (invitation) | `POST /api/clinic/team/invite` |
| Renvoyer / Annuler | `POST /api/clinic/team/invites/{id}/resend`, `DELETE /api/clinic/team/invites/{id}` |
| Suspendre / Réactiver / Modifier | `PATCH /api/clinic/team/{member_id}` |
| Demander une augmentation | `POST /api/clinic/team/seat-requests` |
| Délégation | `PUT /api/clinic/team/delegation` |
| Listes analyses / bilans / soins | `GET/POST /api/clinic/lists/{lab|panel|care}`, `PUT /api/clinic/lists/{kind}/{id}` (retirer = désactiver) |
| Options | `GET/PUT /api/clinic/options` |
| Journal | `GET /api/clinic/audit` |
| Activité | `GET /api/clinic/activity`, `GET /api/clinic/dashboard` |
**D.** Invitation : nom, e-mail, téléphone, service, fonction, niveau ; lien 7 jours (`INVITE_HOURS = 168`) ; place prise dès l'envoi ; un seul responsable par service (`assert_one_lead`) ; service complet : 409 `SEAT_FULL`. Dernier directeur actif protégé.
**F.** AJOUTÉ : tout l'écran Équipe actuel, listes modifiables, places, délégation. API vérifiée (étape précédente). NON TESTÉ AU CLIC : tout l'écran Équipe, l'acceptation d'invitation de bout en bout (choix du mot de passe), les listes.
**G.** kane.

## 11. Responsable de service (niveau, pas un rôle)

- Champ `clinic_members.level` (`responsable` / `agent`), `service`, `function` ; migration au démarrage (`ensure_indexes`, `clinic_mode.py`).
- Responsable : carte « Mon service » (équipe en lecture, actions du jour) via `GET /api/clinic/my-service` ; **aucune entrée de menu** dédiée ; refusé à `GET /api/clinic/team`.
- Validation : seule celle du laboratoire existe. Aucun visa de responsable pour secrétariat, infirmerie, médecins, pharmacie.

## 12. Transversal

- **Interrupteur global** : `app_settings.clinic_mode_enabled` (aperçu : `true`) ; Admin > Mode Clinique (`PUT /api/admin/clinic-mode`).
- **Accès** : `billing_state()` (`clinic_mode.py`) : abonnement CLINIQUE, pilote, démo ou essai ; fin : 7 jours de grâce (`GRACE_DAYS`) puis lecture seule (refus des écritures, `clinic_access`).
- **Formules** : `subscription_lock.py` ; la limite « 10 praticiens » n'est plus utilisée par la clinique, remplacée par `clinic.seats` (défaut 3 / service, 1 / 1 ; montées à l'existant à la première lecture).
- **Quotas côté admin DocSoins** : `AdminClinicMode.jsx` : nombres par clinique (`PUT /api/admin/clinic-mode/clinics/{id}/seats`), demandes (`GET /api/admin/clinic-mode/seat-requests`, `POST …/{id}` accepter / modifier / refuser, clinique prévenue par `deliver`).
- **Essai Clinique** : `POST /api/clinic/trial` (60 jours, réglable `clinic_trial_days`, un par compte, compte directeur + administratrice + médecin). Bouton « Essayer 2 mois gratuitement » sur la carte Clinique (`PlanTab.jsx`) quand les paiements sont éteints.
- **Paiement en ligne** : réglage `subscription_payments_enabled` (absent de la base de l'aperçu, donc éteint) ; `/v1/subscriptions/plans` sans moyens ni mode test, `/renew` 403 ; paiement des consultations coupé aussi (`billing.py`). Activation manuelle par l'admin : `routers/secretariat.py` (formulaire `AdminSecretariat.jsx`).
- **E-mails** : `mailer.deliver` via Brevo (clé présente) ; adresses `@keneya.gn` simulées.
- **Démos** : `clinic_demo.py` (A, B) supprimées hors aperçu ; `DEMO-ATLA` créée par script, à purger avant production (`demo_atla.py purge`) : **non garanti automatiquement**, `purge_demo_clinics()` ne vise que les démos de `clinic_demo.py` (non vérifié dans le détail).

## 13. Problèmes connus et non vérifiés

1. Aucun écran Clinique n'a été cliqué par un agent de test depuis les étapes A3, C, parcours, équipe, paiements : **tout l'UI est « non testé au clic »**.
2. Tests automatiques `backend/tests/test_clinic_*.py` (7 fichiers) : non relancés pour cet audit (ils écrivent en base). Ancien échec connu : test secrétariat (6 échecs, 2 erreurs, cause non élucidée).
3. `diallo.labo` : fonction « Responsable du laboratoire » alors que niveau agent (valeur par défaut de la migration).
4. Responsable : pas de menu dédié, pas de validation hors laboratoire, « activité du service » réduite au journal du jour.
5. Soin non réalisé vers Caisse : absent ; récap de facturation sans montant ni lien Caisse.
6. Docstring et message de `start_trial` parlent encore d'« administrateur » / « souscrivez la formule Clinique ».
7. Clinique « test » (`024c7d6d…`) créée après le dernier commit, en essai jusqu'au 2027-01-28.
8. Retard après départ : seuil fixe 1 h, non vérifié (il faut attendre).
9. DEMO-ATLA en production : exclusion non automatique (voir § 12).
10. Comparaison avec `docs/AUDIT_PROFILS.md` de la base impossible (fichier absent du dépôt).
