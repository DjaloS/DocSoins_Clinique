# DocSoins — contexte pour le développement local

Document préparé en lecture seule du dépôt (fork Emergent, 3 déc. 2026). « à confirmer » = information non trouvée dans le code.

## 1. Vue d'ensemble

- DocSoins : plateforme e-santé pour la Guinée (rendez-vous, dossier patient chiffré, consultations, ordonnances, caisse Mobile Money). Le nom interne du projet est `keneya-sante-guinee` (voir `emergent.toml`).
- Formules (`backend/subscription_lock.py`) : Indépendant, Cabinet, `CLINIQUE` (« Clinique & Centre Médical », 600 000 GNF).
- Mode Clinique :
  - routes frontend `/clinique` (directeur, administratrice, labo, infirmier, pharmacie), `/medecin` (médecin) et `/caisse` (secrétariat) ;
  - API `/api/clinic/*` (routeurs `clinic_*.py`).
- Clinique de démonstration DEMO-ATLA :
  - « Clinique Atlantique », Nongo Tady, Ratoma ;
  - `clinic_id` = `DEMO-ATLA-CLINIQUE`, marqueur `demo_tag = "DEMO-ATLA"` (constantes dans `backend/demo.py`).

## 2. Stack et versions (relevées dans l'environnement)

| Élément | Version |
|---|---|
| Python | 3.11.18 |
| Node | 24.19.0 |
| Gestionnaire de paquets frontend | yarn 1.22.22 (ne pas utiliser npm) |
| FastAPI | 0.110.1 |
| Uvicorn | 0.25.0 |
| Motor / PyMongo | 3.3.1 / 4.6.3 |
| Pydantic | 2.13.5 |
| PyJWT / bcrypt / cryptography | 2.15.1 / 4.1.3 / 50.0.2 |
| emergentintegrations | 0.2.2 (index privé Emergent, sert aux appels IA) |
| MongoDB | 7.0.48 |
| React / React DOM | 19.0.0 |
| react-router-dom | 7.18.4 |
| CRA + craco | @craco/craco 7.1.0 |
| Tailwind CSS | 3.4.17 |
| Bibliothèques clés | jspdf ^4.2.1, qrcode ^1.5.4, qrcode.react ^4.2.0, axios 1.18.0, lucide-react 0.516.0, sonner 2.0.3, shadcn/ui (`frontend/src/components/ui/`) |

## 3. Arborescence

```
backend/            API FastAPI (server.py), modules métier à la racine, routers/, scripts/, tests/
backend/routers/    un fichier par domaine (voir ci-dessous)
backend/scripts/    demo_atla.py, seed_demo_day.py, clean_test_visits.py
backend/tests/      tests pytest (107 fichiers test_*.py) + scripts de test ponctuels (it1xx_*.py, _ui_*.py)
frontend/           React (CRA + craco), src/pages, src/components, src/lib
tests/              gen_atla_tokens.py (jetons de démo), parsers_test.mjs (dictée)
docs/               documents commerciaux, TOPO.md, AUDIT_FORK.md, migrations/, schema.sql
memory/             PRD.md (historique et feuille de route), test_credentials.md
test_reports/       rapports de l'agent de test Emergent (iteration_*.json)
.emergent/          configuration de la plateforme (crons.yml, emergent.yml) — propre à Emergent
```

Routeurs (`backend/routers/`) :
```
admin admin_accounts ai appointments audit billing care claim clinic_consult clinic_direction
clinic_loop clinic_mode clinic_services clinic_team clinic_visits clinics consult_drafts
consultations cron deliveries demo_prep devices dlr doctors documents drugs followup icd10 live
messages notifications_center patients payment_help payout phone_auth prescriptions pro rebook
receipts records reports reviews schedules search secretariat subscriptions team waitlist walkin
```

Modules backend à la racine : `server.py` (application et routeurs), `database.py` (connexion `db`), `auth.py`, `security.py` (chiffrement), `demo.py`, `clinic_demo.py`, `clinic_permissions.py` (rôles, libellés d'état, `title_name`, quotas), `subscription_lock.py` (formules et verrous), `clinic_catalogs.py`, `mailer.py`/`email_utils.py`, `sms.py`, `whatsapp.py`, `djomy.py`, `storage.py`, `report_ai.py`, `ai_control.py`.

Composants clinique :
```
frontend/src/components/clinic/   ConsultScreen, ClinicConsultReadOnly, MoreActions, VisitTabs, VisitLoop, VisitsView,
                                  ClinicBridge, NewVisitDialog, ServiceReturns, ServiceQueue, PendingResults,
                                  LabSpace, LabShell, LabSheet, NursingSpace, NurseRoom, NurseShell, NurseMessages,
                                  NurseTeam, NurseKit, PharmacySpace, PharmaShell, PharmaSheet, PharmaTicket,
                                  DirBoard, DirTeam, DirectorShell, TeamView, TeamDialogs, ListsEditor, OptionsView,
                                  AuditView, ClinicUi, ClinicNav, ClinicMarks, DoctorAlerts, DoctorRequests,
                                  Prescribe, PrescribeColumns, CatalogSearch, VitalsCard, CoverageFields, LabPhoto, ClinicFileGate
frontend/src/components/doctor/   TodayView, ClinicDay, AgendaView, CabinetView, DayList, DoctorSideNav, PlanPage, ...
frontend/src/components/staff/    SecCash, SecAgenda, SecPatients, SecReceipts, WalkInPanel, NewApptPanel, StaffTopBar, ...
frontend/src/components/          SecretaryToday.jsx, PatientFile.jsx, PatientList.jsx, NotificationBell.jsx
```

Fichiers clés :
```
frontend/src/lib/clinic.js           fuseau CLINIC_TZ, clinicDate, clinicToday, dayHm, seatsTxt, fmtTime, hhmmClinic
frontend/src/lib/api.js              axios (baseURL REACT_APP_BACKEND_URL + /api), noms « Prénom Nom » sur les réponses /clinic*
frontend/src/lib/format.js           titleName, fmtDur (« 9 h 04 »), relWhen (« Aujourd'hui · 9 h 24 »), formatGNF
frontend/src/lib/clinicStates.js     états de visite partagés
frontend/src/lib/prescriptionPdf.js  PDF de l'ordonnance (jsPDF)
frontend/src/lib/reportPdf.js        PDF du compte rendu
backend/clinic_permissions.py        rôles, VISIT_LABELS, REQUEST_LABELS, DEFAULT_SEATS, title_name
backend/subscription_lock.py         formules et verrous d'abonnement
```

## 4. Lancer en local

Prérequis : Python 3.11, Node 20 ou plus récent (24 testé), yarn 1.x, Docker (pour MongoDB).

MongoDB :
```bash
docker run -d --name docsoins-mongo -p 27017:27017 mongo:7.0
```
Nom de la base : celui de `DB_NAME` (valeur réelle de l'aperçu à confirmer ; en local, prendre par exemple `docsoins`).

Backend :
```bash
cd backend
python3.11 -m venv .venv
source .venv/bin/activate            # Windows : .venv\Scripts\activate
pip install emergentintegrations --extra-index-url https://d33sy5i8bnduwe.cloudfront.net/simple/
pip install -r requirements.txt
uvicorn server:app --host 0.0.0.0 --port 8001 --reload
```

Frontend :
```bash
cd frontend
yarn install
yarn start        # craco start, http://localhost:3000
```

Ports et URL :
```
frontend  http://localhost:3000
backend   http://localhost:8001      toutes les routes sous /api
```
- Dans Emergent, un proxy envoie `/api` vers le port 8001.
- En local, le frontend appelle directement `REACT_APP_BACKEND_URL` + `/api`. Mettre `REACT_APP_BACKEND_URL=http://localhost:8001` et inclure `http://localhost:3000` dans `CORS_ORIGINS`.

`backend/.env` (noms relevés ; valeurs d'exemple pour le local, jamais les vraies) :
```
MONGO_URL=mongodb://localhost:27017              # obligatoire ; hôte local requis pour la démo
DB_NAME=docsoins                                 # obligatoire
CORS_ORIGINS=http://localhost:3000
FRONTEND_URL=http://localhost:3000               # liens dans les e-mails ; contrôle aussi la démo (voir §5)
BACKEND_PUBLIC_URL=http://localhost:8001         # URL publique (webhooks)
JWT_SECRET=change-me-local-jwt-secret            # signature des sessions
DMP_ENCRYPTION_KEY=<clé Fernet locale>           # chiffrement du dossier patient : python -c "from cryptography.fernet import Fernet;print(Fernet.generate_key().decode())"
ADMIN_EMAIL=admin@local.test                     # compte super-admin créé au démarrage
ADMIN_PASSWORD=ChangeMe-Local-1
SEED_USER_PASSWORD=ChangeMe-Seed-1               # comptes de démonstration généraux
DEMO_MODE=true                                   # démo / connexion rapide (voir §5)
SHOW_DEMO_DOCTORS=false                          # rôle exact : à confirmer
SUBSCRIPTION_SIMULATION=true                     # paiements d'abonnement simulés (rôle exact : à confirmer)
MOBILE_MONEY_WEBHOOK_SECRET=local-webhook-secret
DJOMY_API_URL=https://sandbox.example            # paiements Djomy (Mobile Money / carte)
DJOMY_CLIENT_ID=  DJOMY_CLIENT_SECRET=  DJOMY_WEBHOOK_SECRET=  DJOMY_DIRECT_PATH=  DJOMY_CARD_METHODS=
CLOUDFLARE_TURNSTILE_SECRET_KEY=1x0000000000000000000000000000000AA   # clé de test Cloudflare « toujours valide »
GOOGLE_CLIENT_ID=  GOOGLE_CLIENT_SECRET=         # connexion Google
EMERGENT_EMAIL_KEY=                              # e-mails via Emergent (indisponible hors Emergent)
BREVO_API_KEY=  EMAIL_FROM=  EMAIL_FROM_NAME=    # autre fournisseur d'e-mail (usage exact : à confirmer)
EMERGENT_LLM_KEY=                                # IA (dictée, rédaction) via emergentintegrations
INTEGRATION_PROXY_URL=                           # proxy Emergent (stockage de fichiers) — Emergent seulement
GUIDOC_SMS_API_URL=  GUIDOC_SMS_SERVICE_KEY=  GUIDOC_SMS_SECRET_KEY=  GUIDOC_SMS_SENDER_NAME=  GUIDOC_DLR_TOKEN=
GUIDOC_WA_TEMPLATE_CONFIRM=  GUIDOC_WA_TEMPLATE_REMINDER=  GUIDOC_WA_TEMPLATE_ALERT=   # SMS / WhatsApp GuiDoc
SMS_PROVIDER_API_KEY=  WHATSAPP_API_KEY=         # usage exact : à confirmer
TWILIO_ACCOUNT_SID=  TWILIO_AUTH_TOKEN=  TWILIO_FROM_NUMBER=   # SMS de secours
WEBHOOK_CRON_SECRET=local-cron-secret            # protège /api/cron/*
```

`frontend/.env` :
```
REACT_APP_BACKEND_URL=http://localhost:8001
REACT_APP_PUBLIC_SITE_URL=http://localhost:3000
REACT_APP_CLOUDFLARE_TURNSTILE_SITE_KEY=1x00000000000000000000AA   # clé de test Cloudflare
REACT_APP_GOOGLE_CLIENT_ID=
REACT_APP_APPSTORE_URL=
REACT_APP_SUPPORT_WHATSAPP=
WDS_SOCKET_PORT=3000
ENABLE_HEALTH_CHECK=false
```

Ce qui ne marche pas en local sans clé, et comment contourner :

| Service | Sans clé | Contournement |
|---|---|---|
| IA (`EMERGENT_LLM_KEY`) | dictée et rédaction automatique en échec | laisser vide ; le reste fonctionne. Pour l'utiliser : remplacer par un SDK OpenAI ou Anthropic avec votre clé (à adapter dans `report_ai.py`, `routers/ai.py`) |
| E-mail (`EMERGENT_EMAIL_KEY`) | e-mails non envoyés | lire les journaux backend ; `email_log` en base (à confirmer) |
| SMS / WhatsApp (GuiDoc, Twilio) | pas d'envoi | laisser vide |
| Cloudflare Turnstile | connexion bloquée si clé invalide | clés de test officielles Cloudflare (ci-dessus) |
| Paiements Djomy | pas de paiement réel | `SUBSCRIPTION_SIMULATION=true`, encaissement « Espèces » en caisse |
| Stockage de fichiers (proxy Emergent) | envoi de photos et pièces jointes en échec | à remplacer par un stockage local ou S3 (`backend/storage.py`) |
| Connexion Google | bouton inopérant | e-mail + mot de passe |

## 5. Données de démonstration

```bash
cd backend
python scripts/demo_atla.py setup        # crée la clinique DEMO-ATLA et ses comptes (refusé si la démo n'est pas active)
python scripts/demo_atla.py purge        # supprime toute la démo
python scripts/seed_demo_day.py          # 3 cas fixes J/J-1 (voir ci-dessous), recréés à chaque lancement
python scripts/clean_test_visits.py --dry   # liste les visites TEST_
python scripts/clean_test_visits.py         # supprime les TEST_ sans document, archive les autres
python ../tests/gen_atla_tokens.py       # jetons de session de chaque compte → /tmp/atla_tokens.json (tests automatisés)
```
- Les scripts contiennent le chemin `/app/backend` en dur (`sys.path`, `load_dotenv`) : à remplacer par le chemin local.
- `seed_demo_day.py` crée 3 patients (numéros DS-xxxx, marqueur `demo_key` en base) avec le médecin Dr Alpha Barry :
  - « Démo Minuit » : visite d'hier terminée, départ non fait ;
  - « Démo Retard » : chez le médecin depuis 1 h 15 ;
  - « Démo Départ » : consultation terminée aujourd'hui.

Comptes DEMO-ATLA (mot de passe commun : constante `ATLA_PASSWORD` dans `backend/demo.py`) :

| Rôle | Comptes |
|---|---|
| directeur | kane@atlantique.gn (Dr Kane) |
| administratrice | sylla@atlantique.gn (Mme Sylla) |
| secrétaire | toure.secretariat@ (responsable), camara.secretariat@ |
| infirmier | bah.infirmerie@ (responsable), conde.infirmerie@ |
| médecin | barry.medecin@ (Dr Alpha Barry, responsable), soumah.medecin@ (Dr Kadiatou Soumah) |
| laboratoire | keita.labo@ (responsable), diallo.labo@ |
| pharmacie | sow.pharmacie@ (responsable), cisse.pharmacie@ |

Voir aussi `memory/test_credentials.md`.

Connexion rapide démo (bloc « Connexion rapide (démo) » de `pages/Login.jsx`, données de `GET /api/config/demo`) : `demo_enabled()` dans `backend/demo.py` ne l'active que si les quatre conditions suivantes sont réunies.
1. `DEMO_MODE=true`.
2. `MONGO_URL` pointe vers localhost / 127.0.0.1.
3. `FRONTEND_URL` contient le domaine d'aperçu (`PREVIEW_DOMAIN`).
4. La requête vient de ce domaine et pas du domaine de production (`PROD_DOMAIN`).

En local, la condition 3 échoue avec `http://localhost:3000`. Pour l'avoir en local, il faut ajouter `localhost` à la règle dans `demo.py` (à faire volontairement, jamais en production).

Pour la masquer en production :
- laisser `DEMO_MODE` absent ou à `false` (valeur par défaut) ;
- la base de production n'est pas en localhost, ce qui la coupe aussi.

## 6. Règles métier implémentées

- **États d'une visite** : à venir / confirmé → accueil (arrivé) → infirmier (préparation) → prêt pour le médecin → en consultation → en attente des services → retour des services → terminé → parti, ou parti avant la fin.
  - Libellés : `VISIT_LABELS` (`clinic_permissions.py`) et `lib/clinicStates.js`.
  - Un envoi direct au médecin (« Sans infirmier ») ne saute que les constantes.
- **Services** (labo, soins, pharmacie) :
  - une réponse partielle alerte le médecin (« Résultats à lire ») ;
  - « Retour des services » quand tous les services ont répondu.
- **Soin non réalisé** (avec motif) : réponse terminée avec réserve, libellé « Non réalisé » ; « Partielle » seulement si une partie reste à faire.
- **Pharmacie** : « délivrée en partie » seulement si 0 < quantité délivrée < quantité prescrite, sinon « Non délivrée ».
- **Retard** : au-delà d'1 h dans la même étape, jamais à l'étape « Départ ». Une même source de temps pour « depuis » et pour le retard (`_stage`, `clinic_direction.py`).
- **« À clôturer »** : patient présent depuis plus de 4 h sans départ (`SecretaryToday.jsx`).
- **Badge « Hier »** :
  - les visites d'hier non parties restent dans « Aujourd'hui », en tête (`day_q` dans `clinic_visits.py`) ;
  - elles ne comptent pas dans les compteurs du jour ;
  - la Caisse « Aujourd'hui » inclut les montants d'hier non réglés.
- **Suppression d'une visite** : uniquement via `remove_visit()` (`clinic_visits.py`). Si une ordonnance ou un compte rendu existe, la visite est archivée (`archived: true`) au lieu d'être supprimée. Aucune route HTTP ne supprime de visite.
- **Consultation terminée** :
  - s'ouvre en lecture seule ; « Nouvelle version » permet de la modifier ;
  - les anciennes versions sont gardées dans `clinic_consults.versions`.
- **Quotas par service** : `DEFAULT_SEATS` = 3 par service d'équipe, 1 administratrice, 1 directeur. Affichage « n membres · k places libres ».
- **Abonnement** :
  - formule `CLINIQUE` ; états active / grace (7 jours) / read_only / none (`clinic_mode.py`) ;
  - le mode `pilot` sans date de fin et la démo comptent comme actifs.
- **Heure de la clinique** : `Africa/Conakry` (UTC+0), réglable par clinique (`timezone`) ; côté frontend, `CLINIC_TZ`.
- **Noms** : « Prénom Nom » via `titleName` (frontend) et `title_name` (backend). L'intercepteur de `lib/api.js` les corrige sur toutes les réponses `/clinic*`.
- **Argent du jour** : visible par le directeur seulement (`_money`) ; l'administratrice ne voit pas l'argent.

## 7. Ordonnance PDF

- Code : `frontend/src/lib/prescriptionPdf.js`, fonction `buildPrescriptionPDF(rx, format = "a5")`, `new jsPDF({ format, compress: true })`.
- Format A5 portrait = 419,53 × 595,28 pt (format jsPDF « a5 »). L'unité du document est le mm par défaut de jsPDF : à confirmer.
- Une seule page, de 1 à 8 médicaments (taille du texte adaptée si besoin).
- Structure :
  - en-tête du praticien ou de la clinique ;
  - cadre patient ;
  - titre « ORDONNANCE » espacé (`charSpace: 1.4`) ;
  - lignes de médicaments avec les prises Matin / Midi / Soir / Coucher (libellés dans `lib/posology.js`, clé `bedtime` = « Coucher ») ;
  - quantité en boîtes ;
  - pied signé (`signedFooter`) : signature, « Signé électroniquement le … », QR code, « Code de vérification » et petit logo.
- Code court de vérification à 8 caractères : la règle exacte de génération est à confirmer.
- Fichier de référence (modèle PDF validé) : à confirmer, non trouvé dans le dépôt.
- Compte rendu : `frontend/src/lib/reportPdf.js`.

## 8. Tests

```bash
cd backend && pytest tests -q            # tests test_*.py ; demandent une base MongoDB locale de test et le .env
cd frontend && yarn test                 # craco test : aucun test frontend trouvé (à confirmer)
node tests/parsers_test.mjs              # parsers de dictée ; importe /tmp/stepDictation.mjs : adapter le chemin
```
- **Couvert (backend)** : comptes et authentification, isolation cabinet/clinique, règles d'agenda clinique, facturation clinique, garde des ressources, etc. (107 fichiers).
- **Non couvert** :
  - pas de tests automatisés de l'interface ;
  - la vérification visuelle a été faite par l'agent de test Emergent (`test_reports/iteration_*.json`).
- Les fichiers `backend/tests/it1xx_*.py`, `_ui_*.py`, `_seed_*.py` sont des scripts ponctuels de l'agent de test, pas des tests pytest. Certains écrivent dans la base : ne pas les lancer sur des données réelles.

## 9. Déploiement

Aujourd'hui sur Emergent :
- `emergent.toml` : conteneurs backend (`backend/Dockerfile`, port 8001) et frontend (`frontend/Dockerfile`) ;
- variables injectées par l'interface Emergent ;
- base MongoDB gérée par Emergent ;
- tâches planifiées dans `.emergent/crons.yml` (appels POST vers `/api/cron/*`, par exemple rappels de RDV à 18 h, messages non lus toutes les 5 min).

Pour héberger ailleurs :
- deux images Docker (Dockerfiles existants) derrière un reverse proxy :
  - `/api` vers le backend (8001) ;
  - le reste vers le frontend statique (`yarn build`, dossier `frontend/build`) ;
- une base MongoDB 7 (Atlas ou auto-hébergée) avec sauvegardes ;
- un domaine et HTTPS ; mettre à jour `FRONTEND_URL`, `BACKEND_PUBLIC_URL`, `CORS_ORIGINS` et `REACT_APP_BACKEND_URL` (ce dernier au moment du build) ;
- recréer les tâches planifiées (cron système ou ordonnanceur) avec l'en-tête `Authorization: Bearer <WEBHOOK_CRON_SECRET>` (format exact : à confirmer) ;
- remplacer les services propres à Emergent :
  - `emergentintegrations` / `EMERGENT_LLM_KEY` (IA) ;
  - `EMERGENT_EMAIL_KEY` (e-mail) ;
  - `INTEGRATION_PROXY_URL` (stockage de fichiers).
- Ne jamais mettre `DEMO_MODE=true` en production.

## 10. Dette et risques connus

- **Heures** : toujours passer par `CLINIC_TZ` / `clinicDate` / `dayHm`. Des écrans du Cabinet et quelques libellés utilisent encore l'heure du navigateur.
- **Passage de minuit** :
  - `day_q` (visites d'hier non parties) n'est pas appliqué à tous les écrans : les files infirmier, labo et pharmacie n'ont pas le badge « Hier » ;
  - le filtre « Terminés » du secrétariat et le bas de liste du médecin comptent encore la veille.
- **Doublons de patients** : regroupement par patient dans « Votre journée » (`dayRows`). Pas de détection de doublon à la création d'un patient sans RDV (à confirmer).
- **Données de test** : plusieurs nettoyages passés ont supprimé des visites ayant des documents. Utiliser seulement `scripts/clean_test_visits.py` (archivage si document).
- **Anciennes visites** : des visites ouvertes depuis plus d'un jour (« en consultation ») sortent de « Aujourd'hui » et ne sont visibles qu'ailleurs.
- **« Retour au dossier »** : redirige vers `/medecin?v=patients&pid=…` par rechargement complet (`window.location.assign`).
- **Barre du Compte rendu** :
  - 4 boutons au plus, le reste dans « Plus » (`MoreActions.jsx`) ;
  - la position du menu à 390 px a été corrigée sans être revérifiée à l'écran.
- **Fiche de suivi du directeur** : libellés « Consultation terminée (Caisse) » et « Préparé par l'infirmier » encore présents, même pour un envoi direct au médecin.
- **Journal d'équipe** :
  - les anciennes lignes sont réécrites à l'affichage seulement ;
  - les lignes identiques ne sont regroupées (×n) que si elles se suivent.
- **Lint backend** : quelques avertissements existants (F841 `vitals_today` dans `clinic_services.py`, F401 dans `clinic_team.py`).
- **Chemins en dur** : `/app/backend` dans les scripts et `/tmp` dans les scripts de test.

## 11. Conventions du code

- **Backend** :
  - toutes les routes sous `/api` ; routeurs par domaine ; accès clinique via `clinic_access(...)` et `p["repo"]` (filtre automatique par `clinic_id`) ;
  - dates ISO UTC (`datetime.now(timezone.utc)`) ; identifiants `id` (UUID) ;
  - ne jamais renvoyer `_id` ;
  - commentaires d'une ligne, en français.
- **Frontend** :
  - composants nommés `export const X` ; pages en export par défaut ;
  - Tailwind avec couleurs en dur (#0B3A5C, #1F5FD1, #5F7085…) ; shadcn/ui et lucide-react ; toasts `sonner` ;
  - `data-testid` en kebab-case sur chaque élément interactif ou porteur d'information.
- **Libellés français** :
  - directement dans les composants ;
  - états et demandes dans `backend/clinic_permissions.py` (`VISIT_LABELS`, `REQUEST_LABELS`) et `frontend/src/lib/clinicStates.js` ;
  - posologie dans `lib/posology.js`.
- **Règles d'affichage** :
  - un bloc ou un compteur n'apparaît que s'il contient des données (`components/common/ShowWhenUseful.jsx`, composant `Useful`) ;
  - le filtre « Tout » n'affiche pas de nombre ;
  - journaux et listes paginés par 8 lignes puis « Afficher plus » (`usePagedList(fetchPage, key, size = 8)`) ;
  - durées « 12 min » / « 9 h 04 » (`fmtDur`) ;
  - dates relatives « Aujourd'hui · 9 h 24 » (`relWhen`, `dayHm`).
