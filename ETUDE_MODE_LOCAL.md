# Étude de faisabilité : DocSoins Clinique sur un réseau local sans internet

Date : 2026-11-30. Étude en lecture seule : le seul fichier créé est celui-ci. Rien n'a été modifié, installé ni commité.

**Comment lire les mentions :**
- « Lu » : lu dans le code seulement.
- « Testé » : commande lancée dans l'environnement d'aperçu ; la commande est indiquée à chaque fois.
- « Non vérifié » : je n'ai pas pu le vérifier.

Ce document ne contient aucun secret, seulement des noms de variables.

---

## 0. Conclusion

**Faisable avec adaptations.** En l'état, l'application NE fonctionne PAS sans internet. Trois blocages sont certains :

1. **Connexion impossible.** La connexion par e-mail et mot de passe exige le contrôle anti-robot Cloudflare Turnstile (`bot_guard.py`, appelé dans `auth.py:247`). Sans internet, le serveur répond 503 « Service anti-bot indisponible », et l'écran de connexion charge le script `challenges.cloudflare.com`. Seule exception : les comptes de démonstration quand `DEMO_MODE=true`. Lu.
2. **Fichiers déposés non enregistrés.** Les fichiers (pièces jointes des résultats de laboratoire, photos, documents pro) partent vers le stockage d'objets Emergent : `storage.py`, adresse `integrations.emergentagent.com`, clé `EMERGENT_LLM_KEY`. Sans internet, le dépôt et la lecture échouent. Lu.
3. **Installation à partir d'internet.** `requirements.txt` télécharge des paquets depuis un dépôt Emergent et une URL `customer-assets.emergentagent.com` (`emergentintegrations`, `litellm`). Il faut tout préparer à l'avance, hors ligne. Lu.

**Le reste fonctionne ou se désactive :**
- Base MongoDB standard.
- Caisse en espèces.
- Notifications internes à l'application.
- Rôles, audit, sessions.
- E-mails, SMS et Djomy, qui échouent sans bloquer ou se coupent par réglage.

**Taille globale : moyenne.** Environ 6 travaux petits ou moyens, aucun gros chantier de réécriture.

---

## 1. Base de données

| Point | Constat | Source |
|---|---|---|
| Connexion | `backend/database.py` : `AsyncIOMotorClient(os.environ["MONGO_URL"])`, base désignée par `DB_NAME`. Variables lues dans `backend/.env`. | Lu |
| Dépendance Emergent ou Atlas | Aucune : URL `mongodb://` standard. `demo.py:26` vérifie même que `MONGO_URL` pointe vers `localhost`/`127.0.0.1` pour le mode démo. | Lu |
| Transactions / flux de changements | Aucun `start_session`, `with_transaction` ni `.watch(` dans le code serveur, donc pas besoin d'un ensemble de réplication. | Lu (grep) |
| Index spéciaux | Un seul index TTL : `phone_signups.at`, expiration 7200 s (`server.py:170`). Aucun index texte ni géographique. Le TTL fonctionne sur un MongoDB autonome, sans réglage. | Lu + testé (`index_information()` sur toutes les collections) |
| Version | Aperçu : MongoDB 7.0.48 ; pilotes `motor 3.3.1`, `pymongo 4.6.3`. | Testé (`server_info`, `requirements.txt`) |
| Version minimale | Non vérifié précisément. `pymongo 4.6` gère MongoDB 3.6 et plus. **Recommandation : MongoDB 7.0**, la même version que l'aperçu, pour ne pas changer de comportement. | Lu / non vérifié |
| Volume | 81 collections ; données environ 9,5 Mo, stockage environ 7,3 Mo, index environ 5,4 Mo. Base d'aperçu, quasi vide. | Testé (`dbstats`, lecture seule) |

**Volume pour une clinique de 5 à 20 utilisateurs :** non vérifié. Les textes médicaux sont chiffrés : quelques Ko par dossier. **Estimation à confirmer sur 3 mois d'usage réel :** moins de 5 Go par an hors fichiers.

---

## 2. Dépendances à internet

Toutes ces dépendances sont « lu dans le code », sauf mention contraire.

| Service | Où | Sans internet | Désactivable ? |
|---|---|---|---|
| Anti-robot Cloudflare Turnstile | `bot_guard.py`, `auth.py:206/247` (inscription, connexion), `phone_auth.py`, `pro.py`, `Turnstile.jsx` | **Bloque la connexion** (503) | Non : aucun réglage. **À modifier** (travail 1) |
| Stockage de fichiers Emergent | `storage.py` ; utilisé par `clinic_services.py:188/208` (pièces jointes du laboratoire), `doctors.py:308/330` (photos), `pro.py:58/89` | **Erreur** au dépôt et à la lecture des fichiers | Non. **À remplacer** par un dossier local (travail 2) |
| E-mails Brevo | `mailer.py` (`BREVO_API_KEY`, `EMAIL_FROM`) | Échec silencieux : statut « failed » dans `email_log`, la notification interne est quand même créée. Délai jusqu'à 15 s par envoi. | Oui en partie : un interrupteur « e-mail » dans l'administration, mais les e-mails de compte (`ACCOUNT_KINDS` : mot de passe, sécurité…) partent toujours. Sans `BREVO_API_KEY`, échec immédiat. |
| Invitations de l'équipe par e-mail | `clinic_mode.py:262` `mail_invite` (lien `FRONTEND_URL/clinique/invitation/…`) | L'e-mail n'arrive pas ; non vérifié si le lien s'affiche à l'écran pour être recopié | Non. **À adapter** (travail 3) |
| SMS GuiDoc / WhatsApp / Twilio | `sms.py`, `whatsapp.py`, `dlr.py` (`GUIDOC_SMS_*`, `TWILIO_*`, `WHATSAPP_API_KEY`) | SMS : erreur capturée (`try/except`). WhatsApp/Twilio : non vérifié. | Oui : `sms_enabled()` est faux si les variables `GUIDOC_SMS_*` sont absentes |
| Paiement Djomy | `djomy.py` (`DJOMY_API_URL`, `DJOMY_CLIENT_ID`, `DJOMY_CLIENT_SECRET`, webhooks) | Erreur d'appel | Oui : `djomy_live()` est faux sans ces variables. Moyens de paiement par réglage `payment_methods_active` (`billing.py:121`, `CASH` par défaut). |
| IA (rédaction de compte rendu, dictée vocale) | `report_ai.py` (`LlmChat`), `drugs.py:280` (`OpenAISpeechToText`), via `EMERGENT_LLM_KEY` | Erreur sur ces fonctions seulement | Non vérifié s'il existe un interrupteur. **À masquer** (travail 4) |
| Connexion Google | `bot_guard.py:25` (`googleapis.com`), `REACT_APP_GOOGLE_CLIENT_ID` | Échec de cette méthode | Oui : en retirant la variable (affichage du bouton non vérifié) |
| Polices Google Fonts | `frontend/public/index.html:28-30` | Silence : police de secours, lenteur possible au chargement | Oui : la police Poppins existe déjà dans `frontend/public/fonts/`, il suffit de retirer le lien |
| Lien WhatsApp support, site public | `REACT_APP_SUPPORT_WHATSAPP` (`wa.me`), `REACT_APP_PUBLIC_SITE_URL`, `REACT_APP_APPSTORE_URL` | Liens morts, sans blocage | Oui (variables) |
| Tâches planifiées Emergent | `/app/.emergent/crons.yml` : rappels SMS à 18 h, e-mail de messages non lus toutes les 5 min (`WEBHOOK_CRON_SECRET`) | Ne tournent pas hors d'Emergent | À remplacer par la planification système, ou à abandonner (sans SMS ni e-mail, inutiles) |
| Notifications push | Non trouvé : les notifications sont stockées dans la collection `notifications` (internes). | Fonctionne | — |
| Cartes, mesure d'audience, vidéo | Non trouvé dans le code de l'interface (recherche d'URL `http(s)://`) | — | — |
| Vérification de licence ou d'abonnement | `subscription_lock.py` (`assert_subscription`), `SUBSCRIPTION_SIMULATION` | Non vérifié : logique interne à la base, pas d'appel extérieur trouvé. À confirmer pour l'offre Clinique. | Non vérifié |

---

## 3. Ce qu'il faut retirer ou désactiver

| Élément | Réglage existant ? | Lu ou testé |
|---|---|---|
| SMS | Global par variables : ne pas renseigner `GUIDOC_SMS_*`. Pas d'interrupteur par clinique trouvé. | Lu |
| Djomy | Global par variables (`DJOMY_*`) et par réglage `payment_methods_active` ; par défaut `["CASH"]`. | Lu |
| Caisse en espèces seulement | `billing.py:104-172` : moyen `CASH` par défaut, référence `CASH-…`. Les autres moyens sont « déclarés ». Laisser seulement `CASH` actif dans les réglages de paiement. Rappel : la « Caisse clinique » du profil directeur n'est pas construite (reportée). | Lu |
| Accès des patients (espace patient, inscription, prise de RDV en ligne, connexion par téléphone) | Pas d'interrupteur global trouvé. Masquer ces routes demande un réglage « mode local ». | Lu / non trouvé |
| Invitations par e-mail | Pas d'alternative trouvée. Prévoir l'affichage du lien d'invitation à l'écran (copie ou QR code) pour l'administrateur. | Lu |
| Mode démo | `DEMO_MODE` absent ou `false` = désactivé (`demo.py:23`, valeur par défaut `false`). `SHOW_DEMO_DOCTORS` à ne pas définir. | Lu |
| Modules par clinique | La clinique a des « modules » (par exemple `nursing`) dans `clinics.modules`. Aucun module « SMS » ni « paiement » par clinique trouvé. | Lu |

---

## 4. Adresse sécurisée (HTTPS)

**HTTPS est indispensable, même en local.** Les cookies de session sont posés avec `secure=True, samesite="none"` (`auth.py:70-71`) : en simple HTTP, le navigateur les refuse et personne ne reste connecté. Lu ; le refus du navigateur est un comportement standard, non testé ici. Le service worker (`index.js:22`), l'installation sur téléphone et le micro de la dictée exigent aussi un « contexte sécurisé ».

**Méthode proposée (non testée) :**
1. Nom interne fixe, par exemple `docsoins.clinique.lan`, donné par la box ou un DNS local, et IP fixe pour le serveur.
2. Créer une autorité de certification locale (outil `mkcert` ou `step-ca`), puis un certificat pour ce nom.
3. Installer le certificat racine **une fois** sur chaque poste et téléphone : Android « Certificat CA » ; iPhone profil plus « Confiance totale ».
4. Un serveur web frontal (Caddy ou Nginx) sert l'interface compilée en HTTPS et transmet `/api` au serveur Python sur le port 8001.
5. Garder un seul nom pour l'interface et l'API : `FRONTEND_URL` = `REACT_APP_BACKEND_URL` = `https://docsoins.clinique.lan`. Les échanges restent alors sur le même site.

**Risque :** l'expiration du certificat. Prévoir une durée de 2 à 3 ans et un rappel.

---

## 5. Installation sur un serveur

| Élément | Version de l'aperçu | Lu ou testé |
|---|---|---|
| Python | 3.11.18 | Testé (`python3 --version`) |
| FastAPI / uvicorn | 0.110.1 / 0.25.0 | Lu |
| Node (compilation de l'interface seulement) | 24.19.0 ; React 19, craco / react-scripts 5 | Testé (`node --version`) + lu |
| MongoDB | 7.0.48 | Testé |
| Serveur web | Caddy ou Nginx (proposition) | — |

**Démarrage :** au lancement, le serveur crée les index et lance le peuplement `seed_all()` (`server.py:166-221`). Il lit `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `SEED_USER_PASSWORD`. Ce que crée le peuplement n'est pas vérifié en détail : à relire avant l'ouverture.

**Variables à fournir côté serveur :** `MONGO_URL`, `DB_NAME`, `JWT_SECRET`, `DMP_ENCRYPTION_KEY`, `FRONTEND_URL`, `CORS_ORIGINS`, `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `SEED_USER_PASSWORD`.

**Variables à ne pas renseigner :**
- `DJOMY_*`, `GUIDOC_*`, `TWILIO_*` ;
- `BREVO_API_KEY` ;
- `EMERGENT_LLM_KEY` et `EMERGENT_EMAIL_KEY` : il faudra quand même retirer leurs usages ;
- `GOOGLE_CLIENT_*`, `CLOUDFLARE_TURNSTILE_*`.

**Docker : oui, possible. Non testé, aucun Dockerfile n'existe dans le projet.**
- Un fichier `docker-compose.yml` avec 3 services : `mongo:7`, `backend` (Python 3.11), `web` (Caddy, avec l'interface déjà compilée).
- Volumes : données MongoDB, dossier des fichiers, certificats.
- `restart: unless-stopped` sur chaque service, plus Docker activé au démarrage du système : redémarrage automatique après une coupure de courant.

**Mémoire et disque pour 5 à 20 utilisateurs (estimation, non mesurée) :**
- 8 Go de mémoire : MongoDB environ 1 à 2 Go, Python moins de 1 Go, système.
- Disque SSD 256 Go minimum, 500 Go conseillés pour les fichiers et les sauvegardes locales.

**Fichiers déposés :**
- Aujourd'hui, ils ne sont PAS sur le serveur mais dans le stockage Emergent. Les pièces jointes du laboratoire sont chiffrées avant l'envoi (`encrypt_bytes`).
- Après le travail 2 : un dossier local, par exemple `/srv/docsoins/files`, à sauvegarder avec la base.

---

## 6. Sauvegarde et restauration (méthode proposée, non testée)

**Chaque nuit, par une tâche planifiée du système :**
1. `mongodump --uri "$MONGO_URL" --db "$DB_NAME" --archive=… --gzip`.
2. Archive du dossier des fichiers (`tar`).
3. Copie vers un disque externe chiffré : LUKS sous Linux, ou BitLocker si serveur Windows. Ou chiffrement de l'archive avec `age`/`gpg` avant la copie.
4. Garder 14 sauvegardes quotidiennes et 12 mensuelles, avec 2 disques en rotation dont un hors du bâtiment.

**Restaurer :**
1. `mongorestore --drop --archive=… --gzip` sur un serveur de test.
2. Remettre le dossier des fichiers.
3. Démarrer avec **la même** `DMP_ENCRYPTION_KEY`.
4. Ouvrir 3 dossiers patients et un résultat avec pièce jointe pour vérifier la lecture.

**Contrôle mensuel :** une restauration complète, notée dans un registre.

**`DMP_ENCRYPTION_KEY` :**
- Lue par `security.py:18` : 64 caractères hexadécimaux, AES-256. Elle chiffre les textes médicaux et les ordonnances (lu).
- Sans elle, une sauvegarde est **illisible**. Elle ne doit jamais être sur le même disque que les sauvegardes.
- Conservation proposée : 2 copies papier sous enveloppe scellée (coffre de la direction et un second lieu), plus un gestionnaire de mots de passe hors ligne.
- Même règle pour `JWT_SECRET` : sa perte force seulement la reconnexion de tout le monde.

---

## 7. Sécurité en local

**Ce qui existe déjà (lu) :**
- **Mots de passe** : hachage bcrypt (`bcrypt 4.1.3`), règles de robustesse (`check_password`).
- **Verrouillage** : après plusieurs échecs, « Trop de tentatives. Réessayez dans 15 minutes. » (`auth.py:146-260`, collection `login_attempts`). Le seuil exact n'a pas été vérifié.
- **Double authentification** : par application TOTP (`PyOTP`), avec codes de secours et appareils de confiance (`trusted_device.py`). Elle fonctionne **sans internet**, l'application d'authentification calculant les codes sur le téléphone. Lu ; non testé hors ligne.
- **Sessions** : jeton d'accès de 15 min, renouvellement 7 jours. Déconnexion des professionnels après 12 h d'inactivité (`IDLE_HOURS = 12`).
- **Droits par rôle et cloisonnement par clinique** : `clinic_permissions.py`, `clinic_mode.py` ; journal d'audit de la clinique (`clinic_audit`, `audit_log`, routes `audit.py`).
- **Chiffrement des données médicales** au repos (AES-256).

**À ajouter ou régler :**
- Remplacer Turnstile par une limite de tentatives locale (travail 1). La limite actuelle par e-mail reste en place.
- Rendre la double authentification obligatoire pour la direction et l'administration (non vérifié si c'est déjà imposé par rôle).
- **MongoDB** : activer l'authentification (`security.authorization: enabled`), créer un utilisateur dédié limité à la base DocSoins (`MONGO_URL` avec identifiant), `bindIp: 127.0.0.1` (ou réseau Docker interne seulement), aucun port 27017 ouvert sur le réseau de la clinique. Standard MongoDB, non testé ici.
- **Pare-feu du serveur** : seul le port 443 est ouvert sur le réseau local, plus 22 depuis un poste d'administration. Wi-Fi des patients séparé du réseau du personnel.
- Disque du serveur chiffré, verrouillage de session des postes, onduleur.

---

## 8. Mises à jour sans internet (méthode proposée, non testée)

1. Côté éditeur, avec internet, préparer un paquet :
   - les images Docker exportées (`docker save`) avec toutes les dépendances Python déjà installées (y compris `emergentintegrations`/`litellm` si encore présents) ;
   - l'interface déjà compilée ;
   - une somme de contrôle SHA-256 et un numéro de version.
2. Livraison par clé USB. Sur le serveur : `docker load`, sauvegarde complète AVANT, puis `docker compose up -d`.
3. Retour arrière : garder l'image précédente et la sauvegarde de la veille.

**Migrations de la base :**
- Aucun système de migration versionné n'a été trouvé. Le schéma est souple (MongoDB) et les index sont créés au démarrage (`server.py`). Lu.
- Recommandation : une collection `schema_version` et des scripts de migration numérotés, exécutés au démarrage et rejouables sans risque.

---

## 9. Données de démonstration (méthode seulement, à NE PAS exécuter ici)

**État de l'aperçu :** 12 comptes `demo_tag: "DEMO-ATLA"` et 2 cliniques (`DEMO-ATLA-CLINIQUE`, `DEMO-ATLA-CABINET`). Testé (comptage en lecture seule).

**Méthode la plus sûre :** installer le serveur de la clinique **à partir d'une base vide**, avec `DEMO_MODE` absent. Les données de démonstration ne sont alors jamais copiées. À vérifier : ce que `seed_all()` crée sans `DEMO_MODE`.

**Si une base existante devait être nettoyée :**
1. Sauvegarde complète.
2. Lister tous les documents liés aux identifiants `DEMO-ATLA-*` : `clinic_id` ou `demo_tag` dans chaque collection (visites, demandes, factures, notifications, membres, audit…), et l'identifiant des comptes démo.
3. Supprimer collection par collection, puis recompter à zéro.

Aucun script prêt n'a été trouvé pour cela. Non vérifié : `demo_prep.py` sert peut-être à cette préparation.

---

## 10. Tester sans internet

**Méthode proposée :**
1. Poste de test ou machine virtuelle avec Docker et le paquet de la section 8.
2. Couper l'accès extérieur : débrancher la sortie internet de la box, ou une règle de pare-feu qui bloque tout sauf le réseau local, ou un réseau Docker `internal: true`.
3. Vérifier que les noms extérieurs ne répondent pas, par exemple `curl https://api.brevo.com` en échec.
4. Rejouer le parcours complet, en notant chaque erreur et chaque attente de plus de 3 s :
   - connexion ;
   - secrétariat : arrivée, envoi à l'infirmier ou direct ;
   - infirmier : constantes ;
   - médecin : consultation, ordonnance, demande de laboratoire ;
   - laboratoire : résultat avec pièce jointe ;
   - pharmacie : délivrance ;
   - caisse : espèces ;
   - impression du ticket.
5. Dans le navigateur, onglet Réseau : aucune requête vers un domaine autre que le serveur local.
6. Coupure de courant simulée : arrêt brutal, puis vérification que tout redémarre seul.

**Ce que je peux faire depuis mon environnement :** seulement la lecture du code (fait ici) et des requêtes en lecture. Je ne peux pas couper internet dans l'aperçu ni installer Docker ou MongoDB sans toucher l'environnement, ce que tu as exclu. Aucun test hors ligne n'a donc été fait.

---

## 11. Travaux à faire, dans l'ordre

| N° | Travail | Taille | Risques |
|---|---|---|---|
| 1 | Réglage « mode local » (`LOCAL_MODE`) : pas de Turnstile à la connexion (ni dans l'interface ni sur le serveur), à la place une limite locale par adresse IP | Petit | Oublier un point d'appel : 4 routes trouvées (`auth`, `phone_auth`, `pro`) |
| 2 | Stockage des fichiers sur disque local (même interface que `put_object`/`get_object`) et migration éventuelle des fichiers existants | Moyen | Fichiers existants à rapatrier ; droits d'accès au dossier |
| 3 | Invitations, mot de passe oublié et réinitialisation sans e-mail : lien ou code affiché à l'administrateur, réinitialisation par la direction | Moyen | Sécurité du lien affiché ; parcours à repenser |
| 4 | En mode local, masquer SMS, WhatsApp, Djomy, IA (compte rendu, dictée), connexion Google, espace patient et inscription publique | Moyen | Écrans qui supposent ces fonctions ; tests de non-régression |
| 5 | Retirer les ressources extérieures de l'interface : Google Fonts (police locale déjà présente), script Turnstile | Petit | Faible |
| 6 | Paquet d'installation : Dockerfile(s), `docker-compose.yml`, serveur web HTTPS, certificats locaux, dépendances embarquées (`emergentintegrations`/`litellm` à retirer si l'IA est coupée) | Moyen | Compilation hors ligne ; cohérence des versions |
| 7 | Sauvegarde nocturne chiffrée, restauration testée, procédure de garde de `DMP_ENCRYPTION_KEY` | Petit (scripts) + organisation | Clé perdue = données perdues ; disque jamais changé |
| 8 | MongoDB avec authentification, écoute locale, pare-feu | Petit | Erreur de configuration qui ouvre le port |
| 9 | Remplacer les tâches planifiées Emergent (ou les supprimer) ; numérotation des migrations | Petit | Tâches oubliées |
| 10 | Base neuve sans démonstration, vérification de `seed_all()`, essai complet hors ligne (section 10) | Petit à moyen | Données démo copiées par erreur |

---

## 12. Ce que le client perd par rapport à la version hébergée

- Aucun accès depuis l'extérieur : médecin de garde à domicile, direction en déplacement.
- SMS, WhatsApp et e-mails : rappels de rendez-vous, invitations, mot de passe oublié par e-mail.
- Paiement mobile Djomy.
- Espace patient en ligne et prise de rendez-vous par internet.
- Fonctions d'IA : aide au compte rendu, dictée vocale.
- Mises à jour et corrections automatiques : elles passent par une livraison manuelle (clé USB).
- Sauvegarde et surveillance gérées par l'hébergeur : la clinique devient responsable du matériel, des sauvegardes, de la clé de chiffrement et du courant.
- Assistance à distance impossible sans intervention sur place, ou un accès ponctuel ouvert volontairement.

---

## 13. Matériel minimal recommandé (sans prix)

- **Serveur** : mini-PC ou petit serveur, processeur 4 cœurs, **16 Go de mémoire** (8 Go minimum), **SSD 500 Go** (2 SSD en miroir conseillés), réseau filaire 1 Gbit/s.
- **Onduleur** de 30 min ou plus, avec arrêt automatique du serveur ; un second onduleur pour le commutateur et la borne Wi-Fi.
- **2 disques externes chiffrés** (1 To ou plus), en rotation, un hors site.
- **Réseau** : commutateur, borne Wi-Fi pour le personnel (réseau séparé du Wi-Fi des patients), IP fixe pour le serveur.
- **Postes** : navigateurs récents (Chrome ou Edge) ; téléphones avec le certificat racine installé.
- **Imprimante** pour les tickets et les ordonnances (modèle non vérifié).
