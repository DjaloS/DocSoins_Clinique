# DocSoins — PRD

## RÈGLE PERMANENTE : NE JAMAIS PERDRE LES IMAGES (demandée par le client)
- Photo d'accueil : frontend/public/hero-patiente-medecin-detouree.webp (détourée, transparente, 834×621, ~70 Ko) — sauvegarde assets-backup/photos/, couverte par le test. L'ancienne hero-patiente-medecin.webp (arrondie) est retirée du site à la demande du client (copie conservée dans assets-backup/photos/).
- Ne jamais supprimer, renommer ni remplacer les fichiers de frontend/public/logos/ (orange-money.png, mtn-momo.png, paycard.png, badges des stores s'ils sont ajoutés) ni le logo DocSoins (DocSoinsLogo.jsx, favicon.*, icon-*.png, apple-touch-icon.png), sauf demande explicite du client.
- Avant ET après chaque modification de l'accueil, du service worker ou du déploiement : vérifier que ces fichiers existent et s'affichent, et le dire dans le rapport.
- Copie de sauvegarde : /app/assets-backup/ (logos/, brand/, SHA256SUMS). Restaurer depuis là si un fichier manque.
- Test automatique : `cd /app/backend && python -m pytest tests/test_assets_guard.py -q` (échoue si un logo manque, diffère de la sauvegarde, n'est pas servi comme image PNG, ou si le service worker peut cacher du HTML à la place d'une image).
- Badges App Store / Google Play : fichiers /badges/*.svg pas encore fournis (affichés seulement si liens admin + fichiers présents).

## Original problem statement (user's words, latest)
"SUITE. Ne déploie pas. 1. LOGOS : voici orange-money.png, mtn-momo.png et paycard.png. Place-les dans frontend/public/logos/ et vérifie qu'ils s'affichent sur l'accueil (capture ordinateur et mobile). 2. SECRÉTARIAT (partie A du prompt précédent), en entier : interrupteur admin, nombre de places et dates, lien avec les formules (Cabinet = 2, Clinique = 10) ; « Demander l'activation » côté médecin ; invitations par e-mail valables 72 h et section « Mon équipe » ; blocage serveur du contenu médical pour les secrétaires ; suspension automatique quand l'abonnement expire ; boutons de connexion démo et comptes de démonstration absents en production. 3. MON FORFAIT – ce qui reste : page admin « Formules » pour modifier les prix, les options et les quotas sans code ; flèche retour dans l'en-tête sur mobile. 4. TESTS : fais passer l'agent de test sur tout (secrétariat, forfaits, ordonnance, dictée, /verifier, noms, statut admin). Envoie les captures des PDF (compte rendu et ordonnance) et de l'espace secrétaire qui refuse d'ouvrir une ordonnance. Ensuite, donne-moi la liste finale de ce qui reste avant la mise en ligne."
Earlier: "PROMPT UNIQUE – SECRÉTARIAT + MON FORFAIT + MOYENS DE PAIEMENT", physician redesign parts 1–3, public homepage, admin Notifications, BDPM import.

## Architecture
React + FastAPI + MongoDB. JWT/MFA, care-links, encrypted records, offline queue, Brevo e-mail, Emergent object storage. Palette navy #0B3A5C, blue #1F5FD1, yellow #F2A516, no green.
- Secrétariat: backend/secretariat.py (state = admin option or plan "included" + dates + active subscription; sync_owner suspends/restores, emails doctor), routers/secretariat.py (/api/v1/secretariat/*, /api/v1/admin/secretariat, /api/v1/admin/plans). Plans editable in db.plan_settings (subscription_lock.get_plans).
- Medical block: auth.get_current_user denies secretaries on MEDICAL_PREFIXES (403). Secretary with team_owner_id → 402 when option/subscription inactive.
- Demo: demo.py, DEMO_MODE=true (serveur, désactivé par défaut, jamais en production) + FRONTEND_URL/hôte d'aperçu ; /api/config/demo (404 hors démo) feeds Login quick buttons.

## Implemented
- 2026-10-30: doctor nav + Aujourd'hui; corrections A–I; Part 2 (rx, boxes, dictation, PDFs, verify page).
- 2026-10-30/11-06: public homepage, admin Notifications, BDPM import, booking block, 24 h selects, mobile step bar, payments section 4 cards, Mon forfait in doctor space.
- 2026-11-06: official logos in /frontend/public/logos; full Secrétariat option (admin tab, plans tab, Mon équipe, invites 72 h + /invitation/:token, activation request, member suspend/resume/remove, action log, auto-suspension + email, medical block, AccessDenied page); dynamic Mon forfait; mobile header back arrow; demo accounts preview-only. Testing agent iteration_49: backend 16/16, frontend all flows pass (audit ACTION_TYPES fix applied).

- 2026-11-06 (finitions): login page DocSoins colors (no green, Google button white bordered, toasts blue); /login?email= prefill after invite; DateInputFR (JJ/MM/AAAA) in admin Secrétariat + DMP due date; formatDateFr → JJ/MM/AAAA; « Bientôt » badges #0B3A5C on #FFE7B0; secretary nav single highlight + ?tab= drives tabs; new signed rx PDF shows signature (verified); subscription payment: simulation removed → offline message « Paiement par Orange Money ou en espèces auprès de DocSoins : contactez-nous », admin manual activation (POST /api/v1/admin/subscriptions/manual) with e-mailed receipt REC-…; demo accounts only on *.preview.emergentagent.com. Testing iteration_50: all pass.
- Production check (deployer): no deployment yet; preview .env is copied verbatim on first deploy → FRONTEND_URL must be set to https://www.docsoins.com in production secrets.

- 2026-11-06 (avant publication): rx PDF — title « Nom · forme » (no duplicate), dose line « 1 matin, 1 midi, 1 soir · pendant le repas · 7 jours », bold « Qté : N boîtes (boîte de X · Y unités) » (boxes computed from box_size); same in report treatment; signing rx/report blocked without n° d'Ordre (409 + toast « Ouvrir Mon profil »); payment logos 4 on one row on mobile; owner admin Souleymane Diallo (souleymaned441@gmail.com): old password disabled, MFA reset (enrol at first login), setup link e-mailed (72 h), /admin/connexion with « Renvoyer le lien », lockout 5 attempts, e-mail alert each admin login; seed creates admin without password in production. Demo doctor ONMG set to DEMO-0001 (preview). Testing iteration_51 passed.

- 2026-11-06 (refonte admin): AdminSideNav (#0B3A5C, groups, burger mobile), AdminHome (6 KPIs, doctors revenue card, 280px district chart, « Quartier non renseigné », À traiter), Sans n° d'Ordre + onmg-reminder, Fonctionnalités, Vérification des cabinets, téléconsultation hidden, Poppins numbers, formatGNF with spaces, DateInputFR calendar « Selon le forfait », all admin pages restyled (no grey-green), header/footer hidden on /admin. Testing iteration_52 passed; minor fixes applied after.

- 2026-11-06 (logos): root cause of missing payment logos = service worker cache-first images + install failing (addAll with missing /hero-consultation.webp) → stale cache/HTML stored for /logos/*.png. Fix: SW v3, per-file precache, never cache non-image responses for images, logos URL ?v=3.

- 2026-11-06 (accueil final): Hero photo (hero-patiente-medecin.webp, rounded 28px, single reminder card with active channels only), trust args dynamic channels, Discover.jsx (AvailableDoctors ≥3 real, SpecialtyTiles 10 colored line icons, Communes, FinalCta gradient, StickyBookCta mobile), HowItWorks on #F4F6F8, dark PublicFooter (#0B3A5C, Spécialités 2 aligned columns, Recherches fréquentes only if ≥3), h2 32/26px. Testing iteration_53 passed (title sizes fixed after).

- 2026-11-06 (accueil corrections): photo détourée transparente (fond blanc retiré, fondu bas mask-image), en-tête #EEF3FC→blanc, carte rappel unique ; bandeau médecins « Ordonnances signées » ; pied de page sans colonne Spécialités (2–3 colonnes égales) ; suspension/réactivation praticien désormais tracée dans le journal d'activité.

- 2026-11-06 (accueil version finale): ligne « Recherches courantes » et carte « Rappel envoyé la veille » supprimées ; photo détourée nette (aucun masque, cadre, ombre), 500 px sur ordinateur, alignée en bas, pleine largeur sous la recherche sur mobile ; ancienne photo arrondie retirée de assets-backup/photos ; gris #5F7085 ; pied de page foncé aussi sur /annuaire et /medecin/:id ; test automatique : transparence, absence de masque/carte, absence des anciennes photos. Testing iteration_54: 100 %.


- 2026-11-06 (accès aux dossiers médicaux) : accès complet seulement avec l'accord du patient (partage, code e-mail 6 chiffres 15 min), urgence avec motif (24 h, e-mail) ou dossier créé par le médecin (patient sans compte) ; un rendez-vous ne donne qu'un accès limité (identité, motif, allergies + ce que le médecin écrit) ; retrait immédiat + e-mail ; « Qui peut voir mon dossier » + onglet « Historique des consultations de mon dossier » ; admin : aucun contenu médical (403) ; chiffrement AES-256-GCM par champ (dossiers + notes), migration sans perte (9 dossiers, 16 notes vérifiés) ; clé DMP_ENCRYPTION_KEY dans les Secrets ; rattachement du dossier quand le patient crée son compte (e-mail : lien mot de passe ; téléphone : code remis par le médecin). Fichiers : care.py, routers/care.py, routers/records.py, routers/claim.py, CareAccess.jsx, EmergencyAccess.jsx. Tests iteration_55 : 100 %.
- 2026-11-06 (recherche de patients) : recherche par nom limitée aux patients suivis par le cabinet (rdv, consultation, ordonnance, compte rendu, création, accès accordé) ; nouveau patient = téléphone (9 chiffres) ou e-mail EXACT via GET /api/patients/lookup, résultat « Prénom I. » ; 20 recherches/h/utilisateur puis 429 + alerte SEARCH_LIMIT dans le journal admin ; chaque recherche journalisée (PATIENT_SEARCH) ; staff-book refusé si patient non suivi et non trouvé par recherche exacte (24 h) ; walk-in 409 masqué ; admin exclu de la recherche. FindPatient : onglets « Mes patients » / « Nouveau patient ». Tests iteration_56 : 100 %.
- 2026-11-06 (doublons + confidentialité) : POST /api/patients et /api/walkin/new refusent une fiche si téléphone ou e-mail existe déjà (409 PATIENT_EXISTS / PHONE_EXISTS, nom masqué) → bouton « Prendre rendez-vous » dans NewPatientDialog ; carte accueil « Votre santé. Vos données. » mise à jour ; Politique de confidentialité réécrite (accès limité, accord/code, urgence 24 h, contrôles patient, recherche limitée, secrétaires/admin sans contenu médical, chiffrement, hébergement États-Unis, contact@docsoins.com). Clé DMP_ENCRYPTION_KEY : valeurs séparées aperçu/production dans les Secrets — sauvegarde hors hébergement à faire par le propriétaire.
- 2026-11-06 (Espace médecin – Partie 1) : causes des échecs hors ligne de Test1 Test1 = 403 (Dr Aminata suspendue jusqu'au 06/11 16:44 UTC) et 409 (n° d'Ordre absent à ce moment) ; la sécurité ne bloque pas (accès « managed »). File hors ligne : statut HTTP gardé, nouvel essai automatique des refus 403/409 à chaque ouverture, « Tout réessayer », message précis + bouton de correction, confirmation avant suppression, panneau fermable, pastille au-dessus de la barre sur mobile. Badge « Hors ligne » seulement sans réponse serveur. RxLineSummary corrigée. SUSPENDED bloqué côté serveur ; fin de consultation : brouillon supprimé si erreur, 503 si déjà en cours. Tests iteration_57/58 OK. Parties 2 à 7 à faire (dans l'ordre).
- 2026-11-06 (urgent avant Partie 2) : bd210252 = Dr. Sékou Keïta (fiche de démonstration sans compte), pas de doublon pour la Dr Aminata (1 compte médecin + 1 profil ; 2 comptes PATIENT distincts à son nom). Suspendre/Réactiver agissaient déjà sur compte + profil ; journal : nom du médecin (target_name) + détail « compte et profil ». Adresse admin conservée souleymaned441@gmail.com (choix utilisateur), compte patient souleymanebowel441 non supprimé. Pas de pied de page dans les espaces médecin/secrétaire.
- 2026-11-06 (Partie 2) : écran consultation reconstruit (ConsultLayout.jsx : bandeau patient en haut, 8 onglets horizontaux, une étape à la fois, barre fixe « Enregistré automatiquement à HH h MM » / précédente / suivante / Terminer) ; ordonnance minmax(600px,1fr) + aperçu 340 px dès 1200 px, panneau « Voir l'aperçu » en dessous ; formulaire 50/25/25, libellés 15 px nowrap ; note interactions « bientôt disponible » ; « Enregistrer le brouillon » supprimé. Largeur formulaire : 734 px (1440), 660 px (1366). Tests iteration_59 OK. Parties 3 à 7 à faire.
- 2026-11-06 (retouches + Partie 3) : recherche patient masquée pendant la consultation (lien « Changer de patient ») ; champ Sexe (création + PATCH /api/patients/{id}/sex) affiché dans le bandeau. Prescription : dictée avec champ texte, semaines/mois sans « pendant », « Appliquer » jamais grisé ; signature + n° d'Ordre exigés (serveur 409 + vérif écran) ; envoi « par e-mail » seul (SMS/WhatsApp masqués tant que désactivés), canal EMAIL accepté ; annulation avec motif obligatoire (dialogue) ; traçabilité db.prescription_events (ISSUED, CANCELLED, CORRECTED, RENEWED) + GET /{id}/events ; /verifier : état VALID/REPLACED/CANCELLED/EXPIRED + code de la nouvelle version (motif non public) ; contrôle : date/heure manuelles si aucun créneau (réutilise un créneau libre existant, refuse passé/occupé) ; cartes « Ordonnances à signer » / « À faire » cliquables (ouverture directe étape 5). Tests iteration_60/61.
- 2026-11-06 (Suite espace médecin – Partie A) : « Ordonnances à signer » affiche le vrai nom (nom déchiffré de l'action en attente) ; « Ouvrir et signer » (accueil + étape Ordonnance du dossier) recharge l'ordonnance en attente (même client_ref → aucun doublon, correction en attente garde replaces_id). Conditionnement selon la forme (packKind) : boîtes, boîtes de X sachets, ampoules/flacons (injectables, 1 par dose), flacons (sirops), tubes (pommades) ; unité déduite (sachet, goutte, ml, injection). Historique : badge « Remplacée » + motif d'annulation visible du médecin. followup/book : date impossible → 400. Tests iteration_62/63. Reste : parties B à F.
- 2026-11-06 (avant B) : /verifier → initiales + année de naissance (plus de nom complet). BDPM : virgule décimale conservée dans les noms (« Acular 0,5 % »), séparateurs de milliers/UI/MU/unités reconnus ; 1 729 fiches corrigées sur place (identifiants conservés), 0 ordonnance tronquée. Quantités : sirop = volume total ml ÷ volume du flacon ; stylo/cartouche/flacon d'insuline = UI totales ÷ (U/ml × ml) ; sinon « calcul impossible » + saisie obligatoire avant signature.
- 2026-11-06 (Partie B) : consultation modifiable en versions. API /api/consultations/patient/{pid}, /by-appointment/{id}, /{id}, POST /{id}/revise (auteur seul, motif SAISIE/COMPLEMENT/TRAITEMENT/AUTRE+texte, base_version → 409 si périmée, réservation atomique), GET /{id}/versions (auteur ou patient). Archives db.consultation_versions en insertion seule (aucune route de modification/suppression). Note DMP mise à jour en place (version, modified_at, consultation_id) → badge « Modifiée le … (vN) » (dossier, espace patient). Ordonnance rechargée en correction (nouveau code, ancienne « Remplacée »), envoi e-mail si changée ; compte rendu lié par consult_ref (1 par consultation), ancienne version « Remplacée » sur /verifier ; caisse : facture d'ajustement ADJ- (COMPLEMENT/REMBOURSEMENT) + journal, paiement d'origine conservé. Tests iteration_64/65.
- 2026-11-06 : comptes de test permanents TEST- (backend/tests/test_accounts.py, idempotent, is_test → masqués de l'annuaire ; jamais supprimés au nettoyage). Partie B retestée (caisse rattachée au rendez-vous modifié, retour étape 1, onglet périmé → 409 via base_version).
- 2026-11-06 (Partie C) : compte rendu unique par consultation (consult_ref + index unique partiel + renvoi du document existant ; boutons de création masqués ; réponses de chargement périmées ignorées). Texte d'aide gris sous « Anamnèse » ; « Dicter » dans chaque section (ajout en fin) ; « Traitement » repris automatiquement de l'ordonnance signée et enregistré aussitôt (plus dans « Conduite à tenir »), format « 1 matin, 1 soir pendant 5 jours ». « Abandonner » la modification efface le brouillon local. Tests iteration_66/67.
- 2026-11-06 : brouillon local lié à UN patient et à la NOUVELLE consultation (aucun chargement ni enregistrement de brouillon en mode modification ; changer de patient quitte la modification). « Repris de l'ordonnance signée » toujours affiché (indicateur rx_auto). Tests iteration_68/69.
- 2026-11-06 (Partie D) : « Encaissé aujourd'hui » = « 0 GNF » ; « Formule Cabinet · active jusqu'au JJ/MM/AAAA » ; « Messages » dans le menu (ordinateur + menu « Plus » mobile) avec badge des non-lus si l'option Secrétariat est active.
- 2026-11-06 (Partie F, avancée) : messagerie interne /api/messages (conversations cabinet + 1 à 1, fil, lu ✓✓, carte patient abrégée sans contenu médical, réponses rapides, notification dans l'application, e-mail après 15 min via cron /api/cron/unread-messages, refus serveur autres cabinets / secrétaires suspendues). Écrans médecin (/medecin?v=messages) et secrétaire (/caisse?tab=messages).
- 2026-11-06 (retouches mobile + corrections groupées) : badge non-lus sur « Plus » et « Messages » (mobile) ; indicateurs mobiles titres courts + chiffres 26 px ; boutons pleine largeur. Titres de compte rendu figés par le modèle (PUT et brouillon IA) + 2 comptes rendus réparés (8 sections, texte conservé ; versions signées intactes, copie réparée en enc_repaired). Espace secrétaire : SecretarySideNav (badge « Secrétariat · Cabinet Dr X », choix du médecin), plus de barre du haut ni d'onglets, titre « Caisse », encaissement uniquement rattaché à un rendez-vous, journal limité aux moyens actifs, clôture bleu marine avec espèces comptées + écart (counted_cash_gnf, cash_gap_gnf), paiement après clôture → caisse rouverte (previous_closures), rafraîchissement auto après envoi hors ligne, plus de vert. Page /forfaits supprimée (redirection /inscription-pro ; 402 : médecin → « Mon forfait », secrétaire → message). « Contrôle » coché après passage ; pastille de synchronisation en haut à droite, masquée 3 s après envoi. Tests iteration_70.
- 2026-11-06 (maquette secrétaire + clôture) : caisse clôturée jamais rouverte — paiement tardif enregistré dans la caisse du jour suivant (invoice.date = lendemain, original_date, late_note « Paiement du JJ/MM reçu après clôture ») ; bordereau PDF limité aux moyens actifs ; pastille de synchronisation dans le menu latéral (ordinateur) / la barre du haut en icône (mobile) ; envoi hors ligne relancé 2,5 s après le retour du réseau. Modèles de compte rendu : titres choisis uniquement parmi ceux du modèle (cases à cocher, serveur refuse le texte libre) ; modèle abîmé de Dr Aminata Diallo réinitialisé. Espace secrétaire : menu Aujourd'hui / Agenda / Patients / Caisse / Messages ; Caisse = CashDesk (3 indicateurs, filtres, lignes 16 px, panneau « Encaisser » 440 px, monnaie à rendre en grand, reçu imprimable) ; sous-menu Encaissements / Journal de caisse / Clôtures précédentes ; clôture avec confirmation + récapitulatif + écart. Tests iteration_71.
- 2026-11-07 (Partie 1 – accueil secrétaire) : SecretaryToday (Bonjour <prénom>, date, « + Patient sans rendez-vous » / « + Nouveau rendez-vous » — « + Sans RDV » / « + Rendez-vous » sur mobile, 4 indicateurs 2×2 mobile, carte Salle d'attente #FFF4DC avec heure d'arrivée + badge « sans RDV » + « Prévenir le médecin » → message automatique conversation cabinet, rendez-vous du jour un seul bouton par ligne, carte Dernier message). Badge messages non lus dans l'en-tête mobile secrétaire. Ancien écran « Encaissements sur place » supprimé. Tests iteration_72 (débordement 360 px et erreurs réseau corrigés ensuite). Reste : Partie 2 (caisse médecin + export PDF/Excel), 3 (Djomy), 4 (envoi au patient), 5 (recherche annuaire).













- 2026-11-07 Partie 1 (accueil secrétaire) finalisée : anciens blocs supprimés, fenêtre « Patient sans rendez-vous » (téléphone exact puis création), Encaisser / Voir le reçu ouvrent le panneau / reçu du patient, « Bonjour <prénom> », « 0 GNF ». Test-agent itérations 73-74 OK (reçu OK, paiement hors ligne OK).
- 2026-11-07 Partie 2 (caisse médecin) : composant partagé CashRegister (encaissements, journal avec comptage/écart/clôture, clôtures précédentes, export journal PDF + Excel /api/billing/journal/export.xlsx). Médecin peut clôturer sa caisse. Clôture atomique.
- 2026-11-07 Partie 3 (abonnements Djomy, SANDBOX réel) : diagnostic — Orange Money absent car paiement en ligne dépendait d'un DJOMY_WEBHOOK_SECRET inexistant et des moyens de la caisse patients. Correctif : webhook signé avec le clientSecret (doc officielle), paiement direct POST /v1/payments (OM/MOMO), suivi /v1/subscriptions/status/{ref}, montant serveur, vérif montant/devise/référence, activation idempotente, interrupteurs admin « subscription_methods ».

## SPEC PARTIE 4 (G) – CONSULTATION TERMINÉE + ENVOI AU PATIENT (maquette Medecin-Envoi.png) — texte utilisateur
- Dès « Terminer la consultation » : statut « Terminé » partout (accueil, agenda, dossier, espace secrétaire, espace patient), avec l'heure de fin ; badge « Terminé » et bouton « Voir / Envoyer » sur l'accueil.
- Bouton « Envoyer au patient » sur toute consultation terminée (accueil, agenda, dossier, historique). Fenêtre : documents signés (ordonnance, compte rendu, reçu, certificat ; toujours la dernière version) ; canal : Espace patient (toujours), E-mail (si adresse), WhatsApp et SMS (seulement si activés dans l'admin et consentement patient ; sinon grisés avec la raison : « Pas d'adresse e-mail », « WhatsApp non activé »).
- Message = lien sécurisé (7 jours, code de vérification), jamais de contenu médical en clair. Envoi illimité, même des semaines après.
- Suivi sur la consultation : « Envoyé par e-mail le JJ/MM à HH:MM », statut (envoyé, délivré, échec), « Renvoyer ». Tout tracé dans l'historique.
- Patient : documents dans « Mes documents » (PDF), notification « Nouveau document disponible ».
- Secrétaire : peut renvoyer le reçu seulement ; ordonnance et compte rendu : médecin seulement.
- Tests : e-mail le jour même puis 2 jours plus tard (date simulée) ; WhatsApp et SMS grisés ; document visible dans « Mes documents ».

## SPEC PARTIE 5 (H) – RECHERCHE INTELLIGENTE DANS L'ANNUAIRE (maquette Annuaire-Recherche.png) — texte utilisateur
1. Suggestions dès 2 lettres, groupées Spécialités / Praticiens / Établissements (« médecin » → Médecin généraliste, Gynécologue, Pédiatre…), nombre de résultats, lettres tapées en gras, navigation clavier et toucher.
2. Insensible accents/majuscules/fautes. Synonymes modifiables dans l'admin : généraliste ← médecin, docteur, consultation générale ; gynécologue ← gynéco, grossesse ; pédiatre ← enfant, bébé ; dentiste ← dent, mal de dents ; cardiologue ← cœur, tension ; dermatologue ← peau ; ophtalmologue ← yeux, vue ; ORL ← oreille, gorge, nez ; urgences ← urgence, urgentiste ; sage-femme ← accouchement.
3. Classement (ex. « médecin généraliste ») : 1) médecins dont c'est la spécialité principale ; 2) cabinets, centres, cliniques qui proposent cette consultation ; 3) « Urgences et hôpitaux » (liseré rouge). Jamais d'autres spécialités mélangées. À égalité : quartier demandé, puis créneau le plus proche. Sections titrées avec compteur.
4. Champ Quartier / ville : communes et quartiers (Kaloum, Dixinn, Matam, Ratoma, Matoto, Kipé, Lambanyi, Coyah, Dubréka…), avec « Autour de moi ».
5. Données : médecins spécialité principale + secondaires ; établissements : type, spécialités, case « Urgences 24 h/24 » ; admin : spécialités et synonymes.
6. Aucun résultat : « Aucun médecin généraliste à Matam pour l'instant », puis « Voir les communes voisines » et « Voir toutes les spécialités ».
7. < 300 ms, côté serveur, léger 2G/3G.
- Tests : « medecin », « gyneco », « mal de dents », « urgence », « pediatre ratoma », « generalist ».

## Retouches demandées 2026-11-07 (avant P4/P5)
1. Fenêtre paiement abonnement (maquette Mobile-Secretaire-Paiement écran 2) : bandeau « Mode test · aucun argent réel n'est débité », logos OM/MoMo, numéro pré-rempli +224 6XX XX XX XX, récap durée × prix + « Actif jusqu'au » + total, « Payer » grisé seulement si numéro invalide + message.
2. Caisse mobile : 3 onglets sur une ligne défilante ; « Exporter » = un bouton avec menu PDF/Excel.
3. Mois de l'export en français (liste mois + année).
4. Totaux du jour justes avec paiement tardif reporté.
5. Badge « En attente d'envoi » sur paiement non synchronisé.
6. Captures : caisse médecin 1366, forfait 1440 et 360.

## Livré 2026-11-07 (itérations 75-76, testé)
- Retouches 1-5 faites : fenêtre de paiement abonnement (bandeau mode test, logos, numéro +224, récap, message numéro invalide, compte à rebours) ; onglets caisse défilants + menu Exporter ; mois en français ; totaux avec paiements reportés ; badge « En attente d'envoi » (bouton Encaisser bloqué).
- Partie 4 : routers/deliveries.py, components/SendToPatient.jsx, pages/SharedDocuments.jsx (/d/:token, code 6 chiffres, 7 jours, 5 essais), « Documents reçus » dans Mes documents, statut « Terminé à HH:MM ». WhatsApp/SMS : grisés tant que non activés (pas de fournisseur branché).
- Partie 5 : routers/search.py (/api/search, /suggest, /places, admin spécialités/établissements), components/SmartSearch.jsx, admin « Annuaire et recherche ». SHOW_DEMO_DOCTORS="true" en préversion pour les exemples.

## RÈGLE PERMANENTE (utilisateur, 2026-11-07)
- À la fin de chaque partie : lancer une compilation complète (build de production, `yarn build`) et vérifier qu'il n'y a ni erreur ni avertissement bloquant AVANT d'envoyer le rapport. Indiquer « Build OK » dans chaque rapport.
- Ne jamais toucher aux logos. Ne pas déployer sans demande explicite.

## Livré 2026-11-07 (itération 78, testé) — corrections annuaire / spécialités / notifications
- E-mail réactivé (était désactivé en base ; rappels bloqués). Données d'exemple purgées au démarrage (seed._purge_examples, aperçu + production au prochain démarrage). SHOW_DEMO_DOCTORS retiré.
- Noms de spécialités = nom du praticien (values[0] de la liste officielle), migration automatique (search.migrate_specialties), « Dr » sans point.
- Spécialités secondaires publiques seulement si APPROVED ; retrait d'une spécialité absente → 404.
- 10 tuiles de spécialités sous la recherche (ordinateur). WhatsApp : champs de l'autre fournisseur vidés, erreur de test sous le bouton (5 s).

## Livré 2026-11-07 (itération 79, testé) — annuaire finitions, e-mail, connexion, paiement, caisse, envoi
- Annuaire : « médecin/docteur/dr » = tous les médecins (généralistes d'abord) ; aucun résultat → « Médecins disponibles » (3, prochain créneau, /api/search/available) ; colonne « Médecins disponibles cette semaine » sur ordinateur ; initiales si pas de photo ; icône de la tuile sur les cartes ; libellé « Spécialité, médecin ou lieu » ; © en bas du pied de page.
- Production : seed.seed_users ne crée plus aucun compte ni donnée de démonstration hors aperçu (demo_enabled) ; _purge_examples supprime les exemples.
- E-mail : vérification unique de l'interrupteur dans mailer.deliver et notifications.send_email (seuls les e-mails de compte : security/test/password_reset/verify_email/admin_login passent toujours) ; bandeau rouge + confirmation avant désactivation.
- Connexion rapide (aperçu seulement) : sans Turnstile ni double authentification pour les 3 comptes démo ; nouveau texte d'accroche.
- Paiement : « +224 » toujours prérempli, raison sous le bouton Payer. Caisse : boutons pleine largeur mobile, badge « En attente de synchronisation ».
- Envoi : badge « ✓ Terminé à HH h MM », version modifiée + historique dans la fenêtre d'envoi, dernier envoi sous la consultation (appointments.last_delivery).

## Livré 2026-11-07 (itérations 80-81, testé) — corrections après test
- Chargement : PageLoader/ProtectedRoute limités à 10 s → « Le chargement prend trop de temps » + Recharger (désinscrit le service worker et vide le cache) ; /auth/me délai 8 s puis un nouvel essai (jamais renvoyé à la connexion sur réseau lent) ; retour en haut de page à chaque changement de page (cause du titre caché sur mobile : défilement gardé depuis la page de connexion).
- Accueil médecin mobile : « Sans rendez-vous » / « Rendez-vous » sur une ligne (même texte côté secrétariat), « Rendez-vous du jour » + « Voir l'agenda » sur une ligne, plus de bouton dans « Patient suivant » vide.
- Envoi (maquette) : carte « Consultation du … · HH h MM » dans le dossier (badges, Historique des versions à droite, tuiles documents, Modifier / Envoyer au patient, historique des envois) ; fenêtre sans badges, texte exact, bouton sans icône, se ferme après envoi. Documents = uniquement ceux de CETTE consultation (rx_client_refs / consult_ref, dernière version).
- Données de démo : demo_enabled exige FRONTEND_URL d'aperçu (preview.emergentagent.com) → aucune donnée ni bouton de connexion rapide en production.
- Notifications : les 23 étaient réelles mais en double (tests de forfait) ; doublons supprimés, notifications identiques non lues regroupées ; marquées lues à l'ouverture de la cloche.

## Livré 2026-11-07 (itération 82, testé) — finitions et sécurité avant mise en ligne
- Accueil secrétaire 360 px : noms en entier (retour à la ligne), badge « Terminé à » sur une ligne sous le nom, bouton d'action pleine largeur dessous. Accueil médecin : carte « Rendez-vous du jour » à la même largeur que les autres.
- Bandeau visibilité : compte démo → « Compte de démonstration : il n'apparaît pas dans l'annuaire » ; vrai médecin → Photo, Spécialité, Adresse, Tarif, Horaires, N° d'Ordre manquants, chacun cliquable (Mon cabinet › section).
- Sécurité : sessions admin révoquées (token_version +1) ; réglage serveur DEMO_MODE (désactivé par défaut) + site d'aperçu obligatoires pour connexion rapide et données de démo ; /api/config/demo → 404 hors démo. Aucune route ne crée de session de test (jetons de test = script local tests/test_accounts.py, pas d'API).
- Accusé d'ouverture (médecin seulement) : « Ouvert par le patient le … », « Pas encore ouvert », « Lien expiré, renvoyer » (puis « renvoyé le … »).

## Livré 2026-11-07 (itérations 83-85, testé) — derniers ajustements avant mise en ligne
- Annuaire : visible seulement avec spécialité, quartier, adresse (non vides), tarif, horaires et validation admin (_public_query, admin _visible ; recherche q en $and). Téléphone, photo, n° d'Ordre : facultatifs (« Facultatif » dans le bandeau). Chaque élément manquant ouvre la rubrique de « Mon cabinet ».
- Langues de consultation (facultatif) : liste alphabétique (Anglais … Toma (Loma)) + « Autre » à préciser ; jamais filtre/recherche/classement ; absentes des cartes et de la liste API ; affichées seulement sur la fiche détaillée, triées. Aucune stat/export admin par langue. Inscription pro : langues vides par défaut.
- Espace médecin : spécialité officielle partout (inscription normalisée) ; sommaire de « Mon cabinet » qui suit le défilement et les liens ?s= ; boutons d'accueil à 360 px avec marge (13 px) ; date « Samedi 7 novembre » sur les deux accueils ; Mon cabinet et fiche publique sans débordement à 360 px.
- Historique des envois (envoi, ouverture, expiré, renvoi) re-testé : médecin seulement.

## Livré 2026-11-07 (itération 86, testé) — parties E à H
- E : plus aucun tiret long/moyen dans le code, les textes et le build (grep = 0) ; valeurs vides en clair (« Aucune », « Pas encore de données », « Non renseigné ») ; « Email » → « E-mail » ; « Super Admin » → « administrateur principal » ; « Assistant IA » → « Assistant de rédaction », « Dictée IA » → « Dictée automatique » (brouillons toujours signalés comme automatiques, à relire) ; index.html sans script Emergent ni PostHog, titre « DocSoins, santé à Conakry ».
- F : phrase du dossier médical raccourcie sur l'accueil.
- G : téléphone du cabinet obligatoire (+224, 6XX ou 3XX, normalisé « +224 622 12 34 56 ») ; fiches déjà visibles sans téléphone gardées (phone_grandfathered, retiré dès qu'un numéro valide est saisi) avec bandeau « Votre fiche reste visible pour l'instant ».
- H : jauge « Fiche complète à N % » (9 éléments) sur l'accueil médecin et dans Mon cabinet, éléments cliquables bloquants d'abord, masquée à 100 %.
- Espace patient : onglet « Historique des accès » (libellé raccourci).

## Livré 2026-11-07 — nettoyage avant mise en ligne
- Sauvegarde : /app/backups/docsoins_20261107_133859.archive.gz (mongodump complet de l'aperçu, avant suppression).
- Aperçu : 16 comptes supprimés avec toutes leurs données (rendez-vous, consultations, ordonnances, comptes rendus, reçus, caisses, messages, notifications, journaux, liens d'envoi, créneaux, cabinets). Restent : admin souleymaned441@gmail.com + 3 comptes de démonstration. Référentiels conservés (médicaments, spécialités, forfaits, réglages).
- Démo : demo_enabled exige aussi une base MongoDB locale (aperçu) → démo coupée en production dès le 1er démarrage, même si DEMO_MODE=true est recopié.
- Annuaire vide : « Aucun médecin pour l'instant. »
- Production : jamais publiée ; base neuve et séparée créée à la 1re publication.

## Livré 2026-11-07 — derniers points avant publication
- Fichiers orphelins : 3 trouvés (1 photo, 2 justificatifs ONMG). Le stockage refuse la suppression (405) ; plus aucun lien en base, donc inaccessibles depuis l'application.
- ADMIN_PASSWORD : lue seulement par d'anciens scripts de test (backend/tests), jamais par l'application.
- E-mail de bienvenue médecin à la validation admin (Brevo, docsoins.com) : objet « Bienvenue sur DocSoins, Dr [Nom] », liste à cocher des 9 éléments, bouton « Compléter ma fiche » → /medecin?v=cabinet. Refus : e-mail existant inchangé.

## Livré 2026-11-07 — e-mails 100 % Brevo
- Tous les e-mails passent par Brevo (mailer.deliver, expéditeur EMAIL_FROM @docsoins.com) : validation/bienvenue, refus d'inscription, réinitialisation du mot de passe, création du mot de passe admin. Service e-mail de la plateforme retiré (email_utils.py, notifications.send_email supprimé).
- E-mails de compte toujours envoyés, même interrupteur E-mail coupé : security, password_reset, verify_email, admin_login, welcome, doctor_decision.
- Testé avec envoi réel sur un compte temporaire (souleymaned441+docsoinstest@gmail.com), interrupteur simulé coupé : bienvenue, refus, réinitialisation envoyés ; compte et journaux supprimés ensuite.

## Livré 2026-11-07 — production publiée (sante-guinee.emergent.host)
- Audit production : base gérée séparée ; DEMO_MODE = false ; mais 3 comptes de démonstration @keneya.gn recopiés à la publication (4 comptes : 1 admin, 1 médecin, 1 secrétariat, 1 patient).
- Correctif : seed._purge_demo_accounts() au démarrage hors aperçu (demo_enabled False) supprime les comptes de démonstration et toutes leurs données (référentiels conservés). Testé sur base temporaire ; aperçu inchangé (démo OK). Effectif en production après republication.
- Domaine docsoins.com (OVH) : à relier via Republish → Domain ; puis FRONTEND_URL=https://docsoins.com, supprimer ADMIN_PASSWORD, origines Google OAuth.

## Livré 2026-11-07 — ADMIN_PASSWORD
- Plus aucun code ne lit ADMIN_PASSWORD : 4 anciens scripts de test supprimés, creds.py nettoyé. Démarrage serveur testé sans la variable (iteration_87). Le Secret lui-même ne peut pas être supprimé par l'agent : à vider ou supprimer par l'utilisateur via le support.
- Aperçu : profil du médecin démo recréé automatiquement s'il manque (seed_all) ; comptes TEST- recréés par l'agent de test supprimés ; DoctorDashboard gère l'absence de profil sans erreur.

## Livré 2026-11-07 — nettoyage production + installation
- Audit production (déployeur) : 1 seul compte (admin), DEMO_MODE=false, FRONTEND_URL=https://docsoins.com ; restes orphelins recopiés de l'aperçu : 4 rendez-vous, 9 factures, 7 journaux de caisse, 24 abonnements, 6 dossiers patients, 11 notifications (doctors = 0).
- seed._purge_orphans() : une seule fois hors aperçu (drapeau settings orphans_purged_v1), supprime les données liées à un compte/médecin absent, les médecins is_demo et la clinique démo non utilisée. Référentiels, admin, journaux admin conservés. Testé sur bases temporaires (iteration_88).
- PWA : manifest start_url « / », service worker v4, robots.txt (pages privées en Disallow), meta robots noindex sur les pages privées ; bouton/bandeau d'installation : Android (invite), iPhone (Partager → Sur l'écran d'accueil), navigateur intégré (« Ouvrez docsoins.com dans Chrome ou Safari pour installer. ») ; badge App Store masqué sans lien ; une seule capture de l'invite (lib/pwaInstall).
- À faire par le client : domaine principal docsoins.com (aujourd'hui docsoins.com redirige vers www), puis republier.

## Backlog / before go-live
- P0: en production, DEMO_MODE absent ou false.
- P1: secrétariat mobile : noms patients coupés et badge « Terminé à » sur 2 lignes dans « Rendez-vous du jour ».
- P0: Configurer l'URL webhook Djomy (https://<domaine>/api/billing/djomy-webhook) dans l'espace développeur Djomy.
- P0: production deploy + domain (user to confirm), check production env (DEMO_MODE absent/false, FRONTEND_URL = docsoins.com), real Djomy LIVE keys for subscription payment (sandbox works), Turnstile keys.
- P1: French date pickers in admin Secrétariat; contrast of « Bientôt » badges and quick-login buttons; prefill e-mail on /login after invite; secretary header double highlight; Login page still uses old green tones; signature image missing on older prescriptions PDF.
- P2: store badges once admin links set.

## 2026-11-07 : DocSoins pour toute la Guinée (SEO et textes)
- Adresse officielle https://docsoins.com : canonical dynamique (lib/seo.js), REACT_APP_PUBLIC_SITE_URL=https://docsoins.com, robots.txt (Sitemap: /sitemap.xml statique + /api/sitemap.xml dynamique), og-image.png 1200×630 bleu marine.
- Accueil : title « DocSoins : rendez-vous chez un médecin en Guinée », description fournie, onglet par défaut « DocSoins, santé en Guinée ».
- Villes du pays (CITIES dans doctors.py et search.py) + communes de Conakry ; champ `city` sur les médecins (migration : Coyah/Dubréka deviennent villes, le reste Conakry) ; inscription médecin et Mon cabinet : ville puis quartier.
- Annuaire : filtre Ville, recherche « Quartier ou ville » groupée (VILLES / COMMUNES ET QUARTIERS DE CONAKRY), section « Ailleurs en Guinée », titres par page (« Pédiatre à Labé | DocSoins », « Dr X, Pédiatre à Labé | DocSoins », « Inscription médecin | DocSoins »).
- Recherches fréquentes : spécialité + ville, vrais médecins seulement.
- Testé : iteration_89 (backend 14/14, frontend OK) ; débordement 360 px des cartes « Médecins disponibles » corrigé ; canonical annuaire aligné sur le titre.
- Reste (hébergement) : www.docsoins.com → docsoins.com en 301. Aujourd'hui c'est l'inverse (docsoins.com → www, 308). À régler dans les réglages de domaine.


## 2026-11-08 : Titre d'accueil et documents de formation
- Accueil : <title> et og:title « Le bon médecin, à deux pas de chez vous | DocSoins », description « Fini les heures d'attente… ». L'onglet affiche « DocSoins, santé en Guinée » (fixé par JavaScript).
- Documents de formation (captures réelles de l'aperçu, patients fictifs) : /app/frontend/public/docs/DocSoins_Formation.zip (Guide médecin .docx, Présentation commerciale .pptx, Formation médecins .pptx, Formation secrétariat .pptx). Scripts de génération dans /tmp/docs (non conservés).
- Données fictives supprimées après les captures (5 patients, rendez-vous, consultations, ordonnances, comptes rendus, reçus, caisses, messages, partages). Signature et n° d'Ordre fictifs retirés du compte de démonstration.


## 2026-11-08 : Accord d'accès au dossier et annulations
- Accord à la prise de RDV (backend/consent.py) : case affichée seulement si le patient a déjà un dossier et que le médecin n'a pas d'accès ; cochée par défaut, décochée si accès retiré ; message si accès déjà présent. Stocké dans appointment.record_consent. Ouverture le jour du RDV (apply_consents dans care_basis), jamais si RDV annulé ; retrait avant le jour J annule l'accord en attente. Historique des accès (basis appointment / oral, raison « rendez-vous du JJ/MM ») + e-mail patient sans contenu médical.
- Accord oral : StaffBookingDialog (oral_consent) et WalkInDialog (POST /api/walkin/oral), avec nom, date et heure. GET /api/care/consent-state (patient, médecin, secrétaire, sans contenu médical).
- Bandeau médecin « Accès complet : accord donné lors de la prise de rendez-vous. » ; compteurs annulations tardives / absences (GET /api/appointments/patient-history/{id}).
- Annulation non payée : patient à tout moment avant l'heure (motif facultatif), lien /rdv/{token} dans l'e-mail de confirmation ; cabinet avec motif obligatoire (Médecin absent, Urgence, Cabinet fermé, Autre), e-mail patient « Choisir un autre créneau » ; créneau libéré ; cancel_late (< 2 h) ; agenda barré avec motif.
- Paiement en ligne patient : refunds.py préparé et DÉSACTIVÉ ; réglage refund_deadline_hours (2/24/48) dans Mon cabinet.
- Onglet d'accueil : « Le bon médecin, à deux pas de chez vous | DocSoins ». ZIP de formation supprimé de l'aperçu.
- Tests : iteration_90 (3 bugs) puis iteration_91 (100 %).
- Reste à faire : documents de formation corrigés (PDF, captures sans « Mode test », compte rendu rempli, historique des envois, reçu, iPhone, nouvelles règles) : scripts de génération perdus, à refaire. Vidéos : textes envoyés, en attente de validation.



## 2026-11-09 : Badge d'annulation, documents v2, vidéo test
- Accueil « Aujourd'hui » (médecin et secrétariat) : badge « Annulé : motif » (statusText dans lib/format.js).
- /app/docs-source/ : programmes (seed.py, capture.py, capture_cancel.py, build.py, video1.py), captures, polices, sorties. Voir README.md.
- Documents v2 (Word/PowerPoint + PDF, police Poppins intégrée) avec accord de rendez-vous, accord oral, annulation, compte rendu rempli, historique des envois, reçu, installation iPhone. ZIP : /app/frontend/public/docs/DocSoins_Formation_v2.zip (à supprimer après téléchargement).
- Vidéo test 1 (9:16, avec et sans voix, voix OpenAI tts-1-hd onyx, 215 caractères). Autres vidéos en attente d'accord.

## 2026-11-11 : Bandeau « Connexion lente » supprimé
- ConnectionBanner supprimé (plus aucun bandeau, pages publiques comprises).
- SyncChip (OfflineSync.jsx) à côté de la cloche : « Hors ligne… » ou « N éléments en attente d'envoi » / refusés ; rien si en ligne et tout envoyé ; icône seule sur mobile.
- Panneau des actions : ouvert par l'indicateur ; en bas à gauche sur bureau pour médecin/secrétariat.
- Hors ligne vérifié (iteration_92) : caisse + fin de consultation mises en attente puis envoyées au retour du réseau.
- ZIP v2 et anciens fichiers NimbaSoin supprimés de /docs ; sources gardées dans /app/docs-source.

## 2026-11-11 : Partie 1, finitions de l'espace médecin (iteration_93)
- Bulle hors ligne : fermeture après 5 s ou au toucher ailleurs ; dans le flux sous l'en-tête sur mobile ; à droite de la barre de gauche sur ordinateur.
- Barre de gauche : indicateur + cloche sur une ligne, Déconnexion sur sa propre ligne ; panneau des notifications ouvert à droite de la barre.
- « Bienvenue, Dr Mariama Diallo » (titleName) ; nouveaux noms « Dr X » sans point (pro.py, seed.py) ; Poppins sur les toasts.
- « À faire » : liens de 44 px (signature : /medecin?v=cabinet&s=signature) ; sur mobile la carte passe sous les 4 chiffres.
- En-tête mobile : zones de 44 px ; plage de semaine de l'agenda qui revient à la ligne à 360 px ; marge de défilement sous l'en-tête pour les rubriques de Mon cabinet.
- Partie 2 (espace patient) : découpage en lots proposé, en attente de validation.


## 2026-11-11 : Corrections médecin + Lot 1 espace patient (iteration_94)
- « Dr. » converti en « Dr » au démarrage du serveur (toutes collections, champs name/doctor_name/full_name).
- KPI médecin : sous-textes sur 2 lignes à 360 px ; attente moyenne depuis arrived_at (posé au passage « Arrivé » et à l'accueil sans RDV).
- Espace patient : accueil (PatientHome/HomeCards), écran ordonnance avec QR + cache hors ligne (RxScreen), sous-pages par ?tab=, menu bas 4 boutons, en-tête « Trouver un médecin / Mon espace », pied de page public.
- « Qui peut voir mon dossier » + historique sur une page ; profil : « Téléphone », « Recevoir mes rappels par » (notify_channels filtrés par l'admin).
- API : GET /api/appointments/mine/rebook ; clinic_street/district/city dans /appointments/mine.
- Captures : /app/docs-source/patient_seed.py (seed / clean).
- Suivants : lot 2 suppression du compte, lot 3 jour J + liste d'attente, lot 4 proches. Le rang « Dossiers : Moi / proches » arrive au lot 4.

## 2026-11-12 : Retouches lot 1, 2FA facultative, œil mot de passe, lot 2 suppression du compte (iterations 95 et 96)
- Lot 1 retouches : documents sur 2 lignes (Voir / Télécharger / QR), « Déplacer » grisé avec raison, adresse cabinet > rue > quartier > ville, accord en attente « Accord donné » + « Accès complet à partir du JJ/MM », badge « Rendez-vous pris, accès limité », heures « 9 h 00 », téléphone espacé, e-mail en texte normal.
- 2FA facultative (médecin, secrétaire, patient) : activation QR + code + 10 codes de secours (hachés), connexion par code de secours, désactivation par mot de passe (5 essais) ou code e-mail (cooldown 60 s). Carte « Protégez votre compte » sur l'accueil médecin, « Plus tard » = 30 jours (POST /api/auth/mfa/snooze). Admin : 2FA toujours obligatoire. Connexion Google demande le code si 2FA activée.
- Composant PasswordInput (œil, 44 px, aria-label) sur tous les champs mot de passe.
- Lot 2 : /api/account/deletion (code e-mail 6 chiffres, SUPPRIMER, 30 jours, réactivation à la connexion après 2FA, purge définitive, journal admin anonyme), ZIP des PDF via lib/pdfSink.js, patient DELETION_PENDING caché de la recherche, page publique /supprimer-mon-compte, politique et FAQ à jour.
- Suivant : lot 3 (jour du rendez-vous, liste d'attente) après accord du client, puis lot 4 (proches).

## 2026-11-12 : Petites corrections + Lot 3 jour du rendez-vous et liste d'attente (iteration_97)
- Corrections : ordonnance une seule fois dans « Mes documents », carte « Mes derniers documents », « Faire confiance à cet appareil » décoché + avertissement, activation 2FA limitée à 5 essais puis 15 min, accueil patient sans rendez-vous compact (4 cartes en 2x2 sous la carte bleue).
- Jour J patient (routers/live.py, LiveDay.jsx) : patients avant vous (nombre seul), passage estimé, retard du cabinet, mis à jour chaque minute ; « j'aurai du retard » 10/20/30 min, badge « En retard : N min » côté cabinet.
- Cabinet (CabinetLive.jsx) : « Annoncer un retard » 10/15/30/45/60 ou « Plus de retard » (cabinet_delays par jour), notification + e-mail aux patients du jour sans info médicale, bandeau en haut de la liste du jour, nombre en liste d'attente dans l'agenda.
- Liste d'attente (routers/waitlist.py) : inscription liée au rendez-vous, prévenus par ordre d'inscription avec lien /patient?tab=creneau, premier qui clique obtient le créneau (ancien rendez-vous déplacé), les suivants voient « Ce créneau a déjà été pris », fin automatique après le rendez-vous ou à l'annulation.

## 2026-11-13 : Application mobile, sans pied de page, logo vers son espace (iterations 98 et 99)
- Espaces connectés : aucun pied de page sur téléphone, tablette et appli installée ; ordinateur : petite ligne pour le patient (MiniFooter app), liens « Aide · Conditions · Confidentialité » dans la barre de gauche médecin et secrétariat (SideLegal).
- Pages publiques : < 1024 px une petite ligne 12 px (MiniFooter), tous les liens dans le menu ☰ (PublicBurger) ; appli installée : rien ; >= 1024 px pied de page complet.
- Menu « Plus » médecin et secrétariat (MorePage, /medecin?v=plus, /caisse?tab=plus) ; Profil patient en liste (ProfileMenu), formulaire = « Mes informations » (tab=infos), 2FA = tab=securite.
- En-tête téléphone : logo, cloche, initiales (vers Profil ou Plus), déconnexion retirée de l'en-tête. Espace patient en mode téléphone jusqu'à 1023 px.
- Logo connecté vers l'accueil de son espace (HOME dans Layout.jsx) ; appli installée + connecté sur / : redirection vers son espace.
- Accueil patient : recherche, carte « Aucun rendez-vous à venir » d'une ligne, carte bleue compacte (Agenda, Déplacer, Annuler), documents en petites cartes défilantes, « Accès rapide » 2 × 2, ligne « protégé et chiffré ». Écrans vides documents et rendez-vous (EmptyState). Secrétariat : « Annoncer un retard » en lien sur la ligne du titre, heures « 10 h 00 », « Fin de la liste du jour ».

## 2026-11-13 : Finitions mobile et en-tête connecté (iteration_100)
- Messages de confirmation sous l'en-tête sur téléphone (offset et mobileOffset 76 px), durée 3 s.
- Aide, Conditions et Confidentialité dans l'espace connecté (InAppLegal) : patient tab=aide|conditions|confidentialite, médecin v=..., secrétariat tab=..., bouton Retour, menu du bas actif.
- Tuiles « Accès rapide » raccourcies (Rendez-vous, Documents, Mon dossier, Accès au dossier), résumés sans troncature.
- Accueil public téléphone : moins de vide avant « Des questions ? », bouton Rechercher bleu.
- En-tête public connecté : bouton initiales + prénom · Mon espace avec menu (nom, type de compte, Aller à mon espace, Changer de compte, Se déconnecter), « Vous êtes médecin ? » caché pour médecin, secrétaire et admin ; mêmes options dans le menu ☰.

## 2026-11-13 : Centre d'aide + inscription et connexion patient par téléphone (iteration_101)
- FAQ, conditions et e-mail de confirmation : annulation gratuite à tout moment avant l'heure, déplacement jusqu'à 48 h avant.
- routers/phone_auth.py : /api/auth/phone/register (Turnstile, 5 créations/h/appareil, mot de passe 8 car. + chiffre, numéro E.164 unique via index login_phone sparse, e-mail factice @sans-email.guidoc masqué), /auth/phone/login (5 essais puis 15 min, 2FA), /auth/phone/forgot (lien si e-mail, sinon message), /auth/change-password, /auth/email/add-code et /verify, /staff/online-account (+ /link, /temp-password, journal des accès). Flag admin phone_signup_enabled (par défaut activé). SMS_VERIFICATION_ENABLED = False (prévu, non branché).
- Jamais de rattachement automatique (claim._candidate ignore signup_method phone) ; fusion seulement par la secrétaire (claim.merge_into).

## 2026-11-13 : Corrections connexion par téléphone (iteration_102)
- Liste des pays : panneau qui monte du bas sur téléphone (recherche, « Fermer », fond cliquable), liste sous le champ sur ordinateur (fermeture au clic extérieur et Échap), aucun défilement horizontal.
- Numéro national tapé sans le 0 mis en forme pendant la saisie (formatTyping).
- Réinitialisation du mot de passe : même règle qu'à l'inscription pour les comptes téléphone (8 caractères + chiffre).
- 6 corrections précédentes vérifiées dans le navigateur avec de vrais comptes téléphone.

- Front : PhoneAuth.jsx (indicatif + drapeaux + recherche, onglets Téléphone/E-mail, inscription, écran Bienvenue), OnlineAccounts.jsx (Plus > Comptes en ligne), AccountExtras.jsx (Ajouter un e-mail, changement de mot de passe provisoire obligatoire), suppression avec mot de passe pour les comptes téléphone.



- Suivant : lot 4 (mes proches) après accord du client.




## 2026-11-17 : Reprise de consultation, session expirée, rendez-vous en onglets, essai 60 jours (iteration_103, iteration_104)
- Brouillon de consultation sur le serveur (chiffré, /api/consult-drafts), toutes les 10 s et à chaque étape, y compris l'ordonnance en cours. « Enregistré à » seulement après confirmation du serveur, sinon « Non enregistré, nouvel essai… ». Brouillon supprimé après une fin de consultation réussie.
- Carte bleue « Consultation en cours » sur Aujourd'hui, sur l'onglet Patients et sur la fiche patient (Abandonner avec confirmation, Reprendre). Badge « En cours » et bouton « Reprendre » dans la liste du jour.
- Carte d'abonnement retirée de l'accueil. Rappel seulement dans les 7 derniers jours ou après expiration.
- Session : prolongée pendant l'activité (/auth/refresh renouvelle les deux jetons et renvoie session_expires_at). Avertissement 5 min avant la fin. Fenêtre de reconnexion au centre (panneau du bas sur téléphone) sans changer de page. Les requêtes attendent la reconnexion puis repartent.
- Fiche patient médecin et secrétariat : + Rendez-vous, Consultation (médecin seulement), onglets À venir / Passés (/api/appointments/patient/{id}).
- Patient « Mes rendez-vous » : onglets À venir / Passés, + Prendre rendez-vous, Ajouter à mon agenda / Déplacer / Annuler, Documents, badges Annulé et Absent, Reprendre rendez-vous.
- Drapeaux en SVG (flag-icons). Champs remplis automatiquement en blanc. Raison sous les boutons grisés.
- Essai gratuit de 60 jours, réglable par l'admin (trial_days). Les essais en cours gardent leur date. Texte mis à jour : inscription pro, Mon forfait, FAQ, centre d'aide, e-mail de bienvenue.
- Reste à faire : les horaires (point mis de côté par le client).


## 2026-11-17 : Annoncer un retard, gestion admin des abonnements et des comptes, optimisation mobile (iteration_105, iteration_106)
- « Annoncer un retard » seulement s'il reste un rendez-vous dans la journée, sur la ligne du titre « Rendez-vous du jour » (la ligne passe à la ligne sur téléphone).
- Admin « Médecins > Comptes et abonnements » et « Patients » (/api/admin/accounts) : filtres (état, essais finissant sous 7 jours, forfait, ville ; patients Actif/Bloqué/En cours de suppression), tableau sur ordinateur, cartes sur téléphone.
- Fiche compte : Abonnement (état, forfait, fin, historique des paiements ; Prolonger, Activer un forfait en main propre avec reçu admin, Changer, Suspendre/Réactiver, Mettre fin maintenant ou à la date de fin) et Compte (Bloquer avec choix pour les rendez-vous, Débloquer, Supprimer définitivement si aucun dossier médical). Prolongation groupée des essais avec liste avant confirmation.
- Chaque action : motif, nom du compte retapé, code de double authentification (utilisé une seule fois), e-mail au médecin, journal admin (compte, action, motif, ancienne et nouvelle valeur).
- Serveur : connexion refusée pour un compte bloqué (e-mail, téléphone, Google, rafraîchissement), secrétaires du cabinet bloquées avec le médecin, fiche masquée (drapeaux séparés hidden_block et hidden_sub), réservations refusées si suspendu ou bloqué. Admin jamais bloquable ni supprimable.
- Mobile : listes déroulantes de 44 px, liens de retour et liens du pied de page de 44 px, boutons Agenda et photo en pleine largeur, fenêtre « Nouveau rendez-vous » sans débordement, menu du retard gardé dans l'écran.

## 2026-11-17 : Corrections mobile, cartes spécialités, annuaire connecté, liste des patients, date de naissance, date de fin admin (iteration_107, iteration_108)
- Accueil médecin et Agenda : « Sans RDV » et « Nouveau RDV » côte à côte. Caisse : export en icône, onglets courts sous 1024 px, montants dans une carte en trois colonnes, filtres sur une ligne qui défile.
- Agenda téléphone : jour par jour sous les boutons (flèches, ligne des jours, créneaux de 48 px, « + Ajouter »), grille de la semaine sur tablette et ordinateur. Blocs vides sur une ligne grise.
- Mon cabinet : photo centrée, trois boutons Changer / Prendre / Supprimer sur une ligne.
- Annuaire : recherche unique, « Filtres » en panneau du bas, exemples courts. Cartes spécialités centrées (SPEC_GRID, 5/4/3 par ligne).
- Annuaire connecté : « Retour à mon espace », bouton « Mon espace », barre du bas gardée, pied de page public masqué.
- Onglet Patients (médecin et secrétariat) : liste /api/patients/mine (infos administratives, triée par dernière visite, recherche, filtres, 20 par page).
- BirthDateField (saisie JJ/MM/AAAA, calendrier années puis mois puis jours, âge, erreurs, date approximative birth_date_approx) dans accueil sans rendez-vous, nouveau patient, recherche patient, inscription e-mail, profil et fin de profil Google. Téléphone de l'accueil sans rendez-vous avec drapeau et indicatif.
- Admin : nouvelle date de fin au calendrier (dates passées grisées) et raccourcis + 1, 2, 3, 6 mois depuis la fin actuelle.
- Données de démonstration : seed_demo_patients.py (6 patients, rendez-vous dont deux aujourd'hui, is_demo_data).
- Non fait : date de naissance dans l'inscription par téléphone (champ absent de ce formulaire). Tests iPhone en émulation WebKit seulement.

## 2026-11-17 : Finitions avant publication
- Connexion rapide de démonstration : bouton type="button" et connexion directe (plus de passage par le formulaire e-mail). Fonctionne dans les onglets Téléphone et E-mail. Toujours masquée hors aperçu (demo.py et contrôle de l'adresse).
- Caisse à 360 px : libellés courts (Encaissé, À encaisser, Facturé, « n consult. »), onglets avec marge intérieure (colonne Encaissements plus large).
- Annuaire à 768 px : bloc « Ou parcourez » remplacé par le bouton « Filtres » et son panneau (affiché sous 1024 px).


- Note : « Mettre fin à la date de fin » marque seulement l'abonnement (end_at_term), car il n'existe pas de renouvellement automatique.


## 2026-11-19 · Refonte espace médecin, lot 1 sur 6 : navigation (non publié)
- Menu de gauche médecin refait (carte cabinet, groupes Mon activité / Mon cabinet, badges Agenda, Documents, Messages, Aide et raccourcis, Déconnexion, actif translucide + liseré jaune).
- Barre du haut médecin et secrétaire (components/staff/StaffTopBar.jsx) : recherche globale (5 patients, âge, téléphone masqué, prochain RDV), pastille En ligne / Hors ligne, cloche, identité.
- Bandeau hors ligne + message « Connexion revenue, N saisies envoyées » (staff/NetStatus.jsx).
- Fenêtre « Votre journée en 4 gestes » + raccourcis Ctrl K, N, Échap (staff/HelpDialog.jsx). Support WhatsApp : REACT_APP_SUPPORT_WHATSAPP vide (placeholder).
- Page Documents (components/DocumentsPage.jsx, backend routers/documents.py : GET /api/documents, GET /api/documents/nav). Secrétaire : reçus seulement (filtré côté serveur).
- Téléphone : panneau « Plus » qui monte du bas (staff/MoreSheet.jsx). Phrase de résumé sous « Bonjour Dr ».
- Recherche patients : accepte aussi la date de naissance au format AAAA-MM-JJ.
- Lots 2 à 6 à venir.


## 2026-11-19 · Refonte espace médecin, lot 2 sur 6 : Aujourd'hui, Agenda, Nouveau RDV, Sans RDV (non publié)
- Corrections lot 1 : n° d'Ordre fictif « DEMO-ONMG-0001 (démonstration) » pour le médecin de démo (aperçu seulement, donnée de la base locale), Documents « Voir » dans un nouvel onglet + « Télécharger », secrétaire au nouveau style (SecretarySideNav), phrase de résumé (singulier/pluriel, cas sans RDV), placeholder mobile « Rechercher un patient ».
- Aujourd'hui (doctor/TodayView.jsx) : en-tête 3 boutons, carte fiche incomplète (VisibilityNotice), 4 chiffres, « Votre journée » à onglets, Patient suivant, À traiter. Allergies : GET /api/documents/allergies (médecin avec lien de soin).
- Agenda (doctor/AgendaView.jsx) : semaine avec couleurs et légende, salle d'attente (Appeler), créneaux libres → Nouveau RDV prérempli ; Jour = WeekAgenda existant.
- Nouveau RDV (StaffBookingDialog.jsx) et Sans RDV (WalkInDialog.jsx, champ sexe) restylés.
- Rendez-vous de démonstration du jour (id DEMO_L2_) ajoutés dans l'aperçu.
- Restant : REACT_APP_SUPPORT_WHATSAPP vide ; PATCH statut CANCELLED ne libère pas le créneau ; vue Jour ordinateur = grille WeekAgenda.


## 2026-11-19 · Refonte espace médecin, lot 3 sur 6 : Patients, fiche patient, consultation terminée (non publié)
- Créneaux libres : exclut les RDV actifs même sans créneau lié (_taken_times), contrôle serveur anti double réservation ; toute annulation (PATCH statut compris) libère le créneau (do_cancel). Vue semaine/jour : ARRIVED et RDV sans créneau affichés.
- Heures au format « 9 h 00 » (hFmt) dans l'app et les messages patients (patient_notify.hfr).
- Accueil sans RDV patient connu : case « Le patient est présent et donne son accord » (walkin/oral accepte aussi quand l'accord n'est pas requis).
- Fiche patient refaite (PatientFile.jsx, patient/MedicalSummary.jsx), identité GET /api/patients/{id}/identity, résumé médical modifiable avec historique db.record_history (champ no_known_allergy), consultation terminée en lecture seule (consult/ConsultReadOnly.jsx), parcours de soins (GET /consultations/patient enrichi).
- Données démo aperçu : Aissatou Bah (partage du dossier, allergie pénicilline, consultation demo-l3-aissatou-1).


## 2026-11-19 · Refonte espace médecin, lot 4 sur 6 : partie A faite, parties B à F à faire (non publié)
- Sécurité : update_status, remind, staff_book limités à médecin et secrétaire du cabinet (assert_cabinet), admin refusé (403) dans _staff_appt. Test : backend/tests/test_cabinet_isolation.py.
- Vue Jour de l'agenda (doctor/DayList.jsx) : un jour, flèches, « Aujourd'hui », barres colorées, « + Ajouter un rendez-vous », menu d'actions. Listes à venir/passés retirées de l'agenda.
- Heures « 9 h 00 » : caisse (CashDesk, CashRegister), messagerie, contrôle, prochain RDV patient.
- Téléphone : bouton « Consultation » dans la fiche, icônes des chiffres 28 px. Ordonnance PDF sans n° ONMG.
- RESTE À FAIRE (lot 4) : A5 données démo complètes, B consultation (barre des étapes, dictée à chaque étape, colonne de droite), C ordonnance (modèles, bloc médicament, boîtes, alerte allergie par famille), D contrôle enregistré, E compte rendu prérempli, F encaissement.


## 2026-11-19 · Lot 4, suite 1 : écran de consultation, Résumé, Constantes, Ordonnance, Encaissement (non publié)
- Écran : ← Retour (saisie enregistrée), en-tête patient, « Enregistré à », barre 8 étapes (retour à la ligne sur ordinateur, défilement sur téléphone), colonne de droite selon l'étape, pied « ← précédente / Suivant : ».
- Résumé = MedicalSummary (même fenêtre Modifier) + dernière visite ; Constantes en grille avec exemples (courbe retirée de l'étape).
- Ordonnance (rx/ConsultRx.jsx, rx/MedBuilder.jsx) : dictée, modèles par médecin, bloc médicament, boîtes « 2 boîtes (21 comprimés) » (qtyLabel, aussi dans le PDF), Valable / Renouvellement, alerte allergie par famille (backend drug_families.py, /api/drugs/families, champ family du catalogue), dérogation motivée POST /api/records/allergy-override (historique + note). Signature manquante : Mon cabinet > Signature puis retour.
- Encaissement (consult/ConsultPay.jsx) : tarif, moyens actifs, totalité / partiel (billing partial=true, statut PARTIAL) / plus tard ; reçu avec montant reçu et monnaie.
- Consultation : started_at enregistré. Démo : seed_demo_consult.py (DEMO_MODE), tarif démo 30 000 GNF, 3 modèles démo.
- Reste lot 4 : dictée à chaque étape, contrôle, compte rendu (message suivant).



## 2026-11-19 · Corrections urgentes de la consultation (non publié)
- Fin de consultation (consult/FinishParts.jsx) : liste « Avant de terminer, vérifiez », bouton unique « Encaisser et terminer la consultation » avec confirmation si document non signé, écran de fin (récapitulatif, reçu, Imprimer CR + ordonnance, contrôle, patient suivant, Voir la consultation, Retour à l'accueil).
- Clôture en ligne directe (/consultations/finish) puis paiement sur le RDV renvoyé ; serveur : 409 si RDV déjà terminé ; sans RDV, un RDV « Terminé » non payé est créé (source consultation_sans_rdv) pour la Caisse ; followup enregistré.
- RDV terminé rouvert (agenda, aujourd'hui) : lecture seule (PatientFile openAppt). Vue Jour : « Terminé ».
- Coches d'étapes : données saisies ou « Suivant » seulement.
- CR PDF : sans n° d'Ordre, date longue unique, posologie en phrase (rxPhrase), rubriques vides masquées, nom du médecin sous la signature (aussi ordonnance) ; rx_items liés à la consultation (rx_client_refs / consult_ref).
- Démo : allergies de tous les patients ; no_known_allergy visible en accès limité et conservé à la clôture.
- Vert retiré (Statistiques, signature, contrôle, compte rendu) ; courbe des constantes dans un panneau « Voir l'évolution ».


## 2026-11-19 · Lot 4, suite 2 : dictée à chaque étape, contrôle, compte rendu (non publié)
- Encaissement : colonne droite « À garder en tête » ; « Aucune ordonnance » et « Pas de contrôle » avec tiret gris.
- Dictée : consult/StepMic.jsx (moteur useListen de DictationPanel, 2 touchers), analyseurs lib/stepDictation.js (constantes, motif/examen, diagnostic, résumé, délai de contrôle) ; anciens boutons « Dicter » retirés.
- Contrôle : consult/ControlSection.jsx (délais, créneaux libres autour de la date) ; RDV créé à la fin (POST /followup/book), sinon « Contrôle conseillé dans X, sans rendez-vous » ; champ control + followup dans la consultation ; GET /api/consultations/mine/control-advice + carte patient « Réserver le contrôle ».
- Compte rendu : bandeau « Rempli automatiquement », étiquettes Repris / À compléter, constantes + examen dans « Examen clinique », dictée dans la rubrique choisie.
- Démo : horaires du médecin démo (créneaux au-delà de 28 jours).


## 2026-11-19 · Lot 5 sur 6 : Mon cabinet, points A, B, C, F faits (non publié)
- A : CabinetView.jsx en onglets (?s=profil|signature|horaires|encaissement|modeles|forfait|securite ; anciens tarifs→encaissement, equipe→forfait), bouton « Voir ma fiche publique » (?apercu=1, doctor/PublicPreview.jsx : bandeau bleu nuit, Retour, Modifier ma fiche, créneaux grisés, Échap/retour navigateur). /encaissement et ?v=forfait redirigés.
- B : profil restylé (carte complétion « Fiche complétée à N % », photo, grille, spécialités 3 max, langues, interrupteurs cabinet / vidéo Bientôt).
- C : signature (texte documents + « Enregistrer la signature »).
- F : modèles (N médicaments, utilisé N fois via POST /api/drugs/templates/{id}/used, Voir/Masquer, Renommer PATCH, Supprimer, phrase allergie).
- RESTE lot 5 : D Horaires (refonte complète), E Encaissement (refonte + 2FA au changement de numéro/RIB), G Forfait (bandeau, durée, cartes, paiement, FAQ), H Sécurité (restyle) ; « Modifier les médicaments » d'un modèle dans l'éditeur. Ces onglets affichent les écrans existants.

## 2026-11-19 · Lot 5, suite 2 : Forfait, Sécurité, édition des modèles (non publié)
- Forfait : doctor/PlanTab.jsx (bandeau essai / payé / expiré, durée 1-3-6-12 mois, prix par mois + total, 3 cartes avec « Formule de votre essai », 6 avantages max, panneau de paiement sous les cartes, comparatif replié, FAQ). Formule de l'essai supposée = CABINET.
- Sécurité : TwoFactorCard avec interrupteur et phrases demandées, carte Mot de passe (/auth/change-password), carte « Mon secrétariat » (TeamPage intégrée), appareils de confiance (SecuritySettings noMfa). Équipe retirée de Forfait.
- Modèles : « Modifier les médicaments » (éditeur MedBuilder, PATCH /api/drugs/templates/{id} avec items), « Enregistrer le modèle » / « Annuler ».
- RESTE lot 5 : D Horaires, E Encaissement.



## 2026-11-19 · Lot 5, suite 1 : corrections, Horaires, Encaissement (non publié)
- Corrections : aperçu fiche en grille (profil en repli si /doctors/{id} échoue), SignaturePad simplifié (1 titre, signature actuelle dans le cadre), PhotoUpload « Prendre une photo » (capture), en-tête Mon cabinet en colonne sur téléphone, éditeur de modèle (liste modifiable + « + Ajouter un médicament »), consigne mot de passe sous le champ, message secrétariat selon la formule (plan_label, plan_seats, upgrade_plan dans secretariat_state), toasts décalés sous l'en-tête (App.js offset 150 / mobile 196, global).
- Horaires : doctor/HoursTab.jsx (jusqu'à 4 plages, pas 30 min, erreurs bloquantes, copier le lundi, créneaux par jour, durée, carte bleu nuit, aperçu prochain lundi, fermetures avec motif privé closure_notes, barre « Modifications non enregistrées »). API : GET /api/schedules/{id}/closures?dates=, POST /api/schedules/{id}/closures/{date}/notify (patient_notify.closure_notice, sans contenu médical).
- Encaissement : doctor/PayTab.jsx (interrupteurs Espèces, Orange, MTN, Carte ; orange_on / mtn_on côté payout ; numéro marchand si activé ; RIB ; 2FA via assert_step_up si activée). Moyens de la consultation et de la Caisse : GET /api/billing/methods/{doctor_id} (moyens du médecin) ; /billing/cash vérifie les moyens du médecin.
- RESTE : lot 6.

## 2026-11-19 · Lot 6 sur 6 : Caisse, Statistiques, Messages (non publié)
- Caisse : components/CashBoard.jsx (3 chiffres, filtres Tous / À encaisser / Réglés, lignes Aujourd'hui / Hier, « Réglé, espèces », panneau = ConsultPay de la consultation, patient en consultation → étape 8). CashRegister : en-tête « Exporter » (journal xlsx du jour) + « Clôturer la caisse » si formule CLINIQUE (/v1/subscriptions/me) ; sous-onglets journal/clôtures seulement via ?c=.
- Statistiques : doctor/StatsView.jsx ; /appointments/stats renvoie consultations_by_day (closed), total_consultations, consultations_change_pct, missed, missed_pct, CARD.
- Messages : MessagesView réécrit (médecin : conversations directes, liste si plusieurs, sinon « Ajoutez un secrétariat… »), réponses rapides Patient suivant / Pause 10 min / J'ai du retard / Appelez-moi, statut en ligne (last_seen_at < 5 min). BackFromPlus (?from=plus) pour Stats et Messages.


## 2026-11-19 · Corrections finales, partie 1 (non publié)
- Caisse : /billing/cash plafonne le montant au reste dû du rendez-vous ; Encaissé (CashBoard) = payé des consultations du jour (+ paiements du jour sur la veille) ; données démo corrigées (facture 150 000 erronée supprimée, journal recalculé). ConsultPay : « Le montant reçu est inférieur… » + « Passer en paiement partiel », phrase « Seuls les moyens… » retirée. Caisse secrétariat : en-tête dans CashRegister (title + subtitle « Cabinet, Dr X »).
- Stats : bulle bornée (clamp, 160 px).
- Messages : POST /api/messages/ping (presence_at, usePresence dans Layout chaque minute) ; « en ligne » < 150 s sinon « vu à … » ; groupe et carte patient remis côté médecin (carte : nom + heure) ; « Ouvrir » ouvre la fiche, pas une consultation.
- Mon cabinet : espace sous la barre Horaires, signature démo propre (« M. Diallo »), libellé « Numéro d'inscription à l'Ordre » + aide (Mon cabinet, inscription, admin).
- Navigation : components/StaffBack.jsx (← Retour hors menu principal, history ou accueil).


## 2026-11-19 · Corrections finales, partie 2 (non publié)
- Accès dossier : case « Partager mon dossier médical avec Dr X » toujours proposée et cochée (consent_state.show = pas d'accès) ; accès ouvert 182 jours (record_shares.expires_at vérifié dans care_basis) ; ConsentNotice supprimé (aucun bandeau avec accord) ; AccessRequest sur une ligne (#FFF8E8 / #F2A516 / #5C4510), « Urgence » lien gris avec confirmation + motif journalisé.
- Étapes : « Passer cette étape » pour 2, 6, 7 (état skipped gris, checklist « Compte rendu passé »).
- Ordonnance : « Renouveler la dernière ordonnance » (dernière ordonnance de ce médecin, contrôle allergie via addMany) ; GET /api/drugs/top (8 plus prescrits) en pastilles.
- Contrôle : 3 onglets de jours à partir de la date conseillée, créneaux groupés Matin / Après-midi ; SMS de contrôle accentué ; cron quotidien send_control_reminders (3 jours avant, sans contenu médical).
- Lecture seule : « Envoyé au patient le … à … » si documents déposés à la fin. title_name ne met plus « Votre Médecin ».
- Fermeture : message avec les 3 créneaux libres les plus proches et lien ?slot= du premier. Forfait : bandeau ≤ 7 jours « Choisir ma formule » ; rappel cron aux paliers 7, 3, 1 jours.

## 2026-11-19 · Corrections finales, partie 3 : test complet (iteration_119)
- Corrigé : /appointments/doctor retire reason/motif/notes pour le secrétariat ; écran de fin « dans l'espace du patient », compte rendu compté seulement s'il est signé ; bulle Stats 90 jours (minWidth 5 px/jour) ; double « Retour » sur aide/conditions (StaffBack exclut ces pages) ; « Passer cette étape » au Contrôle efface le contrôle ; Caisse « Voir la consultation » (lecture seule) sur les consultations terminées.
- Restent : pas d'accès « Voir la consultation » depuis Documents ; brouillon d'ordonnance enregistré toutes les 10 s ; erreurs 429 non captées côté secrétariat ; e-mails réels envoyés aux comptes démo à la fin de consultation ; tests/test_accounts.py n'a pas de commande reset.



## 2026-11-19 · Corrections finales, partie 3 bis (non publié)
- Fermeture : routers/rebook.py (GET/POST /api/rebook/{token}, jeton par rendez-vous, 409 si pris), page /c/:token (pages/Rebook.jsx) ; closure_notice envoie ce lien.
- Toasts en bas à droite (offset 96) / au-dessus de la barre du bas (84), 4 s. Page « Ce médecin n'est pas disponible » + « ← Retour à l'annuaire ».
- Démo : mailer.deliver (@keneya.gn → status simulated) et sms.send_sms (téléphone d'un compte @keneya.gn → sms_log simulated) : « Envoi simulé (compte de démonstration) ».
- Fiche patient limitée : carte « Mes consultations avec ce patient » + ligne autres médecins « Demander un code ». Documents : « Voir la consultation » (appointment_id résolu côté serveur). Lecture seule : reçu « Voir », posologie posologyText + boîtes. qtyLabel : seulement les boîtes ; needHint dans l'éditeur.
- Fiabilité : brouillon enregistré à chaque changement d'étape, d'ordonnance, sortie de page ; profil Mon cabinet relancé + message « Réessayer » ; 429 rejoué automatiquement (api.js).
- Démo : constantes et note de test de Fatoumata Sylla supprimées (fields.vitals retiré).

## 2026-11-19 · Correction ordonnance perdue (Kadiatou Diallo)
- Cause : POST /api/v1/prescriptions refusé (422, champs null dans les lignes) ; la file hors ligne marquait l'ordonnance en échec sans prévenir, la consultation se terminait avec une référence d'ordonnance inexistante.
- Corrigé : signRx en ligne poste directement (erreur affichée, ordonnance non comptée si refusée), strip retire les null ; fenêtre « L'ordonnance n'est pas encore signée » (Signer et terminer / Terminer sans l'ordonnance) ; garde double clic (closing ref) ; autosave coupé pendant la fin + serveur ignore un brouillon d'une consultation DONE ; écran de fin avec allRx, « envoyée », « Aucune ordonnance pour cette consultation » ; rappel pay-no-rx étape 8 ; fiche : carte « Mes documents pour ce patient » ; Documents : titre « Compte rendu » ; encadré bleu retiré.
- Kadiatou : 2 consultations réelles du client (13 h 30 RDV 16 h 30, 13 h 50 sans RDV), chacune son compte rendu et son reçu ; l'ordonnance de la seconde n'a jamais atteint le serveur (irrécupérable). Une 3e consultation (14 h 09) créée par le client pendant les tests.




## 2026-11-25 · Corrections avant démonstration (non publié)
- Dictée : grand bloc retiré de Résumé et Contrôle ; FieldMic (micro dans les champs Allergie, Antécédents, Traitement de « Modifier le résumé »).
- Barre des étapes : une ligne (flex-nowrap, traits courts), étape à venir gris clair ; Encaissement coché seulement si visitée (seen.v8) et payée ; défilement jusqu'à l'étape en cours (nav relative).
- Allergies : clean_allergies (records.py) à l'écriture et à la lecture ; fix_none_allergies au démarrage (0 dossier dans l'aperçu ; Decom/Test2 sont en production, corrigés au prochain démarrage publié). Ligne grise « Aucune allergie connue » (fiche, À garder en tête), pastille grise « Aucune », étiquette de la liste = nom de l'allergie.
- Ordonnance PDF : nouvelle mise en page A5 Poppins (public/fonts), 1 page jusqu'à 8 médicaments (taille adaptée), BROUILLON en filigrane, pas de n° d'Ordre ; format par défaut a5.
- Aujourd'hui : date du jour en heure locale (localDay), retard > 15 min (« En retard, N min », Patient absent, Déplacer), « Prochain rendez-vous » si plus personne aujourd'hui, phrases et cartes reformulées, onglets (N) + « Tous », étiquette « Compte de démonstration », carte À signer cliquable (1 doc → ?doc=id, sinon ?f=todo).
- Documents : « Tous les documents / À finaliser (N) / Signés (N) » + liste déroulante Type.



## 2026-11-25 · Allergie limitée au dossier + consultation améliorée (non publié)
- A : frontend/public/verification supprimé ; étiquettes d'allergie retirées (Aujourd'hui, Patients) ; endpoint /documents/allergies supprimé ; secrétariat vérifié sans allergie (patients/mine, appointments/doctor, documents, nav, invoices ; records 403) ; « 0 » parasite et « Motif non renseigné » retirés.
- B : StepFooter = barre fixe (md:left-60, mobile au-dessus de la barre du bas) ; Panel avec titre/sous-titre/micro compact ; ConsultMarks (étapes 2-4) ; Constantes 3 colonnes + Autres mesures (perimetre_cranien, freq_resp ajoutés à VitalSigns) ; Motif/Anamnèse/Examen (form.exam fusionné dans note à l'envoi ; reports DraftIn.exam, anamnèse ← note) ; compte rendu repliable avec étiquettes + ReportPreview A5 + « Signer et continuer » (apiRef) ; Encaissement restylé + BeforeFinish.
- Nettoyage : rendez-vous démo de Fatoumata Sylla du 26/11 16 h 30 supprimé par erreur puis recréé ; un 2e rendez-vous futur de Fatoumata supprimé par erreur, non identifié.

## 2026-11-25 · Espace secrétariat (en cours, non publié)
- Fait : menu (Reçus au lieu de Documents, ordre demandé, groupes retirés) ; Accueil refait (SecretaryToday : 4 cartes, tableau + cartes mobiles, filtres, états communs apptState/StateChip, menu ··· Déplacer/Absent/Annuler, salle d'attente, messages internes reçus via last_in) ; Reçus : titre + phrase ; clinics/mine renvoie is_demo.
- Confidentialité vérifiée côté serveur pour le secrétariat : prescriptions/document, reports/patient, consultations/patient, records → 403 ; documents, appointments, patients, invoices, conversations sans contenu médical.
- Reste à faire : Caisse (point 3), Agenda (4), Patients et fiche administrative (5), Reçus groupés par jour (6), Sécurité (7).

- Suite (2026-11-25) : retouches Accueil (nom sur une ligne, « Aucun paiement en attente », toasts décalés quand un panneau est ouvert via body.panel-open) ; appointments/doctor renvoie in_consultation (brouillon de consultation ouvert, sans contenu) ; EncaisserPanel commun refait (Total/Partiel, blocage + « Passer en paiement partiel », raccourcis ronds, reste/monnaie, note, Annuler / Enregistrer et créer le reçu). Reste : page Caisse (tableau, totaux, export), Agenda, Patients + fiche administrative, Reçus groupés, Sécurité.
- Suite 2A (2026-11-25), point 1 fait : Accueil sans colonne Médecin si un seul médecin (ligne « Dr · cabinet » sous le titre), tableau table-fixed (70/160/170/130 px), colonne droite 300 px puis sous le tableau < 1280 px, salle d'attente blanche + trace POST /appointments/{id}/notify-doctor (notified_at, Relancer après 10 min), heures en GMT, rafraîchissement 15 s, toasts 24 px en bas à droite, note du paiement enregistrée (invoices.note) et imprimée « Référence : … », liste fermée SEC_FIELDS sur /appointments/doctor pour le secrétariat. Point 2 (page Caisse) non fait.



## 2026-11-25 · Secrétariat suite 2B : Agenda, Patients, Reçus, Sécurité (non publié)
- Agenda (components/staff/SecAgenda.jsx) : semaine lun-sam (dim si ouvert), Jour/Semaine, Matin/Après-midi, jours passés hachurés, ligne #E2762B, créneau libre → NewApptPanel, petit panneau rendez-vous (Marquer arrivé, Encaisser, Déplacer, Annuler avec confirmation), totaux de la période. schedules/week : extra (rendez-vous sans créneau), NO_SHOW/IN_PROGRESS et sec_view pour le secrétariat.
- NewApptPanel (staff/NewApptPanel.jsx) : recherche pendant la saisie, + Créer un patient (doublon bleu via /patients/lookup ou 409), date JJ/MM/AAAA, heures libres, type (SCHEDULED/FOLLOW_UP), admin_note. staff-book accepte admin_note + visit_type, renvoie sec_view.
- Patients (staff/SecPatients.jsx) : ds_code DS-0001 (counters), solde (balances), prochain rendez-vous (next_appts), counts des filtres, recherche nom/téléphone/identifiant ; AdminSheet (identity étendue : phone, ds_code, admin_note, balance_gnf ; PUT /patients/{id}/admin-note ; appointments/patient en sec_view).
- Reçus (staff/SecReceipts.jsx) groupés par jour, filtres par moyen, export CSV. Sécurité (staff/SecSecurity.jsx) dans le menu (tab=securite). billing/invoices accepte from_date/to_date.


## 2026-11-25 · Secrétariat suite 3 : Caisse et finitions (non publié)
- Caisse (staff/SecCash.jsx) : période (Aujourd'hui, Hier, Cette semaine, Ce mois, date), 3 chiffres, filtres, recherche, modes, tableau + Totaux, cartes mobiles, export caisse-AAAA-MM-JJ.csv (BOM, ;). /appointments/doctor accepte to_date.
- Patient sans rendez-vous (staff/WalkInPanel.jsx) en SidePanel : validation par champ, récapitulatif, doublon (nom complet si patient du cabinet), « Enregistrer l'arrivée » via /walkin/oral. Réponses walkin en sec_view.
- Erreurs : frError / FieldErr / ErrBox (SidePanel.jsx), toasts d'erreur bleus (body.sec-space), formatApiErrorDetail ne renvoie plus les messages 422 bruts.
- Doublon : patients.match_view (nom complet, ds_code, dernière visite si patient du cabinet, sinon masqué).
- close_past (appointments.py) : rendez-vous passés non pointés → NO_SHOW (ou COMPLETED si consultation), au démarrage et à chaque /appointments/doctor.
- Démo (aperçu seulement, script ponctuel) : tarifs 30 000 / 15 000 GNF, consultations de plus de 7 jours réglées avec reçu (demo_settle).


## 2026-11-26 · Fiche patient (médecin), Synthèse et finitions (non publié)
- Organisation de la Synthèse (PatientFile.jsx) : 2 colonnes égales (lg:grid-rows-[auto_1fr]). Gauche : Résumé médical + Dernières constantes (MedicalSummary), Rendez-vous (À venir / Passés, 4 lignes puis « Voir les N »). Droite : Prochain rendez-vous (trait bleu roi, « Déplacer » via RescheduleDialog, ou « Aucun rendez-vous à venir » + « Prendre rendez-vous »), Parcours de soins, Derniers documents (DocumentsPage compact : 5 plus récents, « Voir les N documents dans l'onglet Documents »). Téléphone : Prochain rendez-vous en premier.
- Onglets : nombre entre parenthèses en gris clair, sans barre de défilement. « Absent » devient « Non venu » (pointillés).
- Lien « Documents » d'un rendez-vous passé : ApptDocsPanel (DocumentsPage.jsx) dans SidePanel, liste Rx / CR / R avec « Voir », « Envoyer au patient » (SendToPatientButton), vide : « Aucun document pour cette consultation ».
- « Voir » (onglet Documents, Synthèse, panneau) : PdfPreview, aperçu PDF intégré (iframe blob) avec Télécharger et Fermer, plus de nouvel onglet.
- En-tête à 1024 px : nom tronqué, identité sur une ligne, boutons dessous alignés à droite. Téléphone : heure et type en entier, le type passe à la ligne si besoin.


## 2026-11-26 · Aperçu des documents (pdf.js) et « Préparer la démonstration » (non publié)
- PdfPreview (DocumentsPage.jsx) : PDF dessiné page par page avec pdfjs-dist 3.11.174 (legacy, worker copié dans public/pdf.worker.min.js), 900 px au plus, 92 % de hauteur, plein écran sur téléphone, « Chargement du document… », échec « Impossible d'afficher l'aperçu. » + « Télécharger le document ». L'ancienne iframe blob restait blanche.
- routers/demo_prep.py : GET /api/admin/demo/available, POST /api/admin/demo/prepare (admin + demo_enabled, aperçu seulement). Bouton dans AdminDashboard (tableau de bord). Données marquées demo_prep, recréées à chaque clic (2 terminées réglées avec ordonnance + CR + reçu, 1 terminée à régler avec CR à signer, 1 en salle d'attente, 3 à venir, Kadiatou demain 10 h). Patients ajoutés : demo.patient7 à 9.
- Rendez-vous passé arrivé sans consultation : « Arrivé, non consulté » (fiche patient, agenda secrétariat).
- Synthèse : disposition des rendez-vous par container query (.appt-card, 560 px). SidePanel fond blanc.



## 2026-11-29 · DocSoins Clinique, étape A1a (non publié)
- A1a n'existait pas dans ce fork : faite ici. Interrupteur global app_settings.clinic_mode_enabled (désactivé par défaut) ; coupé : /api/clinic/* en 404, /api/clinic/me = {enabled:false}, aucun changement visible.
- Matrice unique rôle x ressource : backend/clinic_permissions.py (rôles directeur, administratrice, secretaire, medecin, infirmier, laboratoire, pharmacie ; modules ; menus). Dépendance unique clinic_access(resource, action) + ClinicRepo (clinic_id injecté) dans backend/routers/clinic_mode.py.
- Collections nouvelles : clinic_tenants, clinic_members (rôles par clinique, plusieurs rôles), clinic_invites (72 h, jeton haché), clinic_audit (insertion seule, aucune route de modification). Aucune collection existante modifiée (la collection clinics des cabinets reste intacte).
- Admin : rubrique « DocSoins Clinique » (interrupteur, création de clinique avec fuseau, invitation du premier membre = directeur). Directeur : Équipe et droits, Options (modules + infos), Journal, Activité. Nouveau rôle de compte « clinic » pour le personnel sans compte (/clinique). Médecin/secrétaire membres : lien « Espace clinique » dans le menu latéral (seulement si interrupteur actif).
- Dossier médical en clinique : GET /api/clinic/patients/{id}/dossier = matrice puis accord patient existant (records.get_record / assert_care), journalisé.
- En-têtes des documents : _issuer_snapshot utilise le nom et l'adresse de la clinique active du médecin (mode actif seulement, nouveaux documents).
- Vérification : backend/tests/test_clinic_mode.py (19/19, nettoie ses données, remet l'interrupteur à désactivé).
- Suivant : A1b (visite, numéro de suivi AAMMJJ-NNN, onglet « Visites » du secrétariat visible seulement si le mode Clinique est actif).



## 2026-11-29 · Clinique : démo, vérifications A1a et étape A1b (non publié)
- Choix client : modules désactivés par défaut sauf rappels e-mail ; directeur = identité + statuts, jamais de contenu médical (peut aussi être medecin).
- Cliniques de démonstration (backend/clinic_demo.py, seed_all) : seulement si demo_enabled (DEMO_MODE + base locale + aperçu) ; sinon purge_demo_clinics à chaque démarrage. Kaloum (7 comptes, un par rôle + dr.diallo médecin) et Dakar (directeur + secrétaire). Compte admin.demo@keneya.gn (aperçu). E-mails ajoutés à DEMO_EMAILS.
- A1b (backend/routers/clinic_visits.py) : collection clinic_visits, 9 statuts, transitions et rôles par statut dans clinic_permissions.py, historique (heure, auteur, rôle) + journal ; numéro AAMMJJ-NNN via counters atomiques par clinique et jour (fuseau de la clinique) + index unique ; une visite active par patient, jour et clinique (index unique partiel) ; clés d'idempotence (index unique) ; rendez-vous du jour de l'agenda existant = visites « à venir » ; recherche nom / DS-ID / téléphone avant création ; ticket imprimable.
- Écran « Visites » (components/clinic/VisitsView.jsx, NewVisitDialog.jsx) : filtres + compteurs, Marquer arrivé, Ticket, Départ, Parti avant la fin, Sans rendez-vous, Labo seul. Lien « Visites » dans le menu de la secrétaire de cabinet si elle est membre. Directeur et médecin : lecture seule.
- Interrupteur laissé ACTIVÉ dans l'aperçu. Tests : tests/test_clinic_a1b.py 25/25, testing agent iteration_122 (clics OK).
- Reste (signalé) : connexion par formulaire bloquée par Turnstile en navigateur automatisé, libellés bruts des ressources dans « Accès refusé », confirmations (interrupteur, Parti avant la fin), texte de l'interrupteur, format d'heure « 01 h 25 », Labo seul possible module Laboratoire coupé.


## 2026-11-29 · Clinique étape C : consultation, prescription 3 colonnes, demandes de service (non publié)
- Catalogues par clinique (backend/clinic_catalogs.py, collection clinic_catalog, kind lab/panel/care/drug) : 81 examens (tubes, mots-clés, fréquents), 5 bilans, 18 soins, 20 médicaments (indicateur pénicilline). Pré-remplis à la création (admin et démo). Recherche sans accent : début du nom, début d'un mot, mot-clé, contenu ; fréquents d'abord à égalité.
- backend/routers/clinic_consult.py : salle d'attente médecin (tri par numéro), Démarrer (en_consultation), bandeau (identité, âge, DS-ID, assurance, numéro, motif, antécédents si accord complet, allergie, constantes avec auteur), consultation chiffrée (clinic_consults), constantes (clinic_vitals), Terminer / Attendre les services / patient suivant.
- Envoi : POST /clinic/visits/{id}/orders, clé d'idempotence (clinic_dispatches unique), une demande par service actif (clinic_requests, lignes et consignes chiffrées), module coupé = impression ; allergie pénicilline bloque (409 ALLERGY) sauf motif choisi parmi 3, journalisé. Statuts reçue à annulée, historique, versions (PUT lines), annulation seulement si reçue, commentaires + réponses rapides, page Échanges (non lus en tête, compteur), notifications sans contenu médical.
- Écrans : ConsultScreen.jsx, Prescribe.jsx, PrescribeColumns.jsx, CatalogSearch.jsx, ServiceReturns.jsx, ServiceQueue.jsx (labo, soins, pharmacie). Menus « Mes patients » et « Échanges avec les services ».
- Tests : tests/test_clinic_consult.py 21/21, tests/test_clinic_render.py 6/6, A1b 25/25.
- Reste : ordonnance signée au format DocSoins (n° de vérification) non générée en clinique, impression simple à en-tête clinique ; écran de modification des catalogues (étape D).


## 2026-11-29 · Clinique : ordonnance signée DocSoins (avant le prompt B)
- Réponses client : oui aux 3 points de l'étape C (modules Kaloum actifs, antécédents seulement avec accord, 3 motifs d'allergie).
- L'envoi en clinique crée une vraie ordonnance dans db.prescriptions (routers/prescriptions.create_clinic_prescription) : code ORD-, QR et code de vérification, signature électronique datée, en-tête médecin + spécialité + clinique, poids issu des constantes, matin/midi/soir/coucher, quantité (boîtes), « Renouvelable N fois » (0 par défaut), hors liste = « À préciser par la pharmacie ». Champs clinic_id, clinic_visit_id, sent.
- Page Documents (existante) : rôle « clinic » autorisé, menu Documents dans l'espace clinique (médecin), état « Signé et envoyé », boutons Voir et Voir la consultation (lien /clinique?v=mes_patients&visit=…). La demande pharmacie porte prescription_code.
- Tests : test_clinic_consult 27/27, test_clinic_render 17/17 (PDF lu avec PyMuPDF), A1b 25/25.
- Le texte du prompt B n'est pas arrivé : en attente.

## 2026-11-29 · Clinique A3 : espaces Laboratoire, Soins infirmiers, Pharmacie (non publié)
- Équipe : spécialité, signature PNG facultative (200 Ko), « Valide les résultats » (can_validate_lab) par membre ; l'ordonnance clinique utilise spécialité et signature du membre.
- backend/routers/clinic_services.py :
  - Labo : liste (urgences d'abord), fiche, tubes, renseignement clinique (saisi par le médecin), résultats (valeur, unité, référence, drapeau haut/bas), seuils critiques par clinique (potassium, glycémie, hémoglobine, modifiables par le responsable), alerte immédiate au médecin, validation avec visa et motif si critique, correction en version N+1, impression avec version, « Labo seul » saisi par le labo (/lab/external).
  - Soins : patients à préparer, constantes avec IMC et valeurs inhabituelles (visite passée à prepare, médecin prévenu), fiche de soins, prises visées, « non fait » avec motif obligatoire.
  - Pharmacie : onglets avec compteurs, allergies en évidence, Délivrer / En partie / Indisponible avec motif, précision hors liste, solde et progression, équivalent seulement après accord du médecin (option equivalent_without_approval), visa de fin, ordonnance DISPENSED ou PARTIAL, médecin et secrétariat prévenus.
  - Alertes du médecin : collection clinic_alerts, bandeau DoctorAlerts.
- « Labo seul » refusé (403) si le module Laboratoire est coupé.
- Écrans : LabSpace.jsx, NursingSpace.jsx, PharmacySpace.jsx, DoctorAlerts.jsx ; TeamView (spécialité, signature, validation labo).
- Tests : test_clinic_services 23/23, consult 27/27, A1b 25/25, rendu 17/17.



## 2026-11-29 · Clinique étape C : boucle de la visite + correctifs A3 (non publié)
- Réponses client A3 : seuils par défaut gardés, validation donnée par le directeur, labo activé à Dakar (aperçu seulement).
- Équivalent : la pharmacie propose (POST /clinic/pharmacy/requests/{id}/lines/{line}/propose). Le médecin prescripteur clique « Accepter l'équivalent » ou « Garder le produit prescrit » (consultation > Retours et page Échanges). Une acceptation crée une nouvelle version de la demande et de l'ordonnance (prescriptions.clinic_rx_new_version : l'ancienne passe CANCELLED + superseded_by). Journal et pharmacie prévenus.
- backend/routers/clinic_loop.py :
  - results_ready : visite passée à retour_medecin + alerte « Résultats prêts » (kind results).
  - /visits/{id}/results : versions des résultats.
  - Contrôle : db.appointments FOLLOW_UP avec clinic_id et clinic_visit_id, synchronisé dans les visites du jour, secrétariat prévenu.
  - Compte rendu de clinique : medical_reports avec clinic_visit_id, brouillon IA (report_ai.llm) ou prérempli, version à chaque modification, signature, nouvelle version. Impression et remise dans l'espace patient seulement après signature, jamais par SMS ni e-mail (hidden_from_patient).
  - Départ : open-items, left-early avec confirmation, clinic_followups « À suivre après départ ».
  - Facturation : ressource billing (secrétaire, administratrice), aucun montant.
  - Tableau de bord du directeur et de l'administratrice : /dashboard. Parcours de la visite : /visits/{id}/journey.
- Médecin : la salle d'attente a 3 sections. Une visite retour_medecin peut être reprise par un autre médecin, et c'est journalisé.
- Bloc qualité (ClinicUi : Skeleton, Empty, NetError, useLoad, useBusy, Confirm, ConfirmBtn ; lib/clinicPrint.js) appliqué aux écrans Labo, Soins, Pharmacie, Retours, Échanges, File de service, Alertes, Consultation, Salle d'attente, Visites. Focus visible, heures « 8 h 05 ».
- Écrans : VisitTabs.jsx (Résultats, Contrôle, Compte rendu), VisitLoop.jsx (Départ, Parcours, Facturation, Tableau de bord).
- Tests : test_clinic_loop 31/31, services 23/23, consult 27/27, A1b 25/25, rendu 17/17, build OK.
- Reste : bloc qualité non repris sur Prescribe/PrescribeColumns (A2) ; onglet Résultats affiché à la place de « Motif et examen » seulement au retour médecin.




## 2026-11-29 · Formule CLINIQUE reliée au mode Clinique (non publié)
- PLANS : indicateur clinic_access (seulement CLINIQUE). Affiché dans le comparatif PlanPage et modifiable dans l'écran admin des formules (PlanIn).
- Souscrire CLINIQUE (page Abonnement : nom, adresse, ville ; paiement Djomy ou activation manuelle admin) appelle activate(), qui exécute ensure_owner_clinic. Résultat : une clinic_tenants avec owner_user_id et cabinet_clinic_id (lien vers clinics, sans fusion), et le payeur devient directeur, administratrice et médecin. Rien à l'inscription : elle n'a pas de choix de formule.
- billing_state (clinic_mode.py) : démo ou pilote sans date = actif ; sinon fin = max(abonnement du payeur, fin du pilote) ; puis 7 jours de grâce ; ensuite lecture seule (toute méthode autre que GET refusée par clinic_access, rien n'est supprimé). Sans abonnement : 403 et /clinic/me renvoie clinic_access faux.
- Bannière dans l'espace Clinique 7 jours avant la fin, pendant la grâce et en lecture seule. Le lien « Espace clinique » s'affiche seulement si clinic_access est vrai.
- Pilote : PUT /admin/clinic-mode/clinics/{id}/billing (date de fin facultative), dans l'écran admin. Migration au démarrage : toute clinique existante sans statut passe en pilote. Les cliniques créées par l'admin naissent en pilote.
- Membres invités : chemins /api/clinic/, /api/documents et /api/prescriptions/ couverts par l'abonnement de la clinique (subscription_lock). Leurs fonctions personnelles restent liées à leur propre abonnement.
- Limite : 10 praticiens (practitioners de CLINIQUE), en comptant membres et invitations ; message clair (409).
- Tests : test_clinic_billing 13/13 ; clinique 25, 27, 23, 31, 17 ; build OK.


## 2026-11-29 · Accès à la formule Clinique sans paiement : essai et création par l'admin (non publié)
- « Activation sans paiement » retirée : route, réglage et bouton, à la demande du client.
- Essai en libre-service : POST /api/clinic/trial (médecin, un seul par compte grâce à users.clinic_trial_used). billing {mode trial, trial_until}. Durée réglée par l'admin dans app_settings.clinic_trial_days (60 jours par défaut), modifiable dans Admin > DocSoins Clinique. Bouton « Essayer 2 mois gratuitement » sur la carte Clinique, information clinic_trial dans /v1/subscriptions/me.
- billing_state prend en compte trial_until (bannière, 7 jours de grâce, lecture seule). Souscrire CLINIQUE reprend la clinique du payeur (ensure_owner_clinic) et la passe en abonnement.
- Admin > Créer une clinique : nom, adresse, ville, directeur (nom, e-mail), mode essai, pilote (date facultative) ou abonnement payant. Invitation envoyée au directeur et à l'administratrice. À l'acceptation, owner_user_id est fixé ; un directeur sans compte en crée un. Journal admin et journal de la clinique.
- Activer un forfait à la main en Clinique : nom et ville obligatoires si le médecin n'a pas encore de clinique, puis création.
- Valeurs des formules : la page Forfait lit les valeurs de l'admin (suppression de la valeur de repli 10). Écart 6/3 contre 10/10 non reproduit en aperçu.
- Tests : test_clinic_billing 21/21, a1b 25/25 (invitation du directeur mise à jour), loop 31/31 (journal filtré par date), consult 27/27, services 23/23, build OK.



## 2026-11-29 · Démo « Clinique Atlantique », parcours Mamadou (aperçu)
- backend/scripts/demo_atla.py : setup crée la clinique en pilote (labo, soins et pharmacie actifs) et 12 comptes ; purge les supprime. Tout porte la marque demo_tag DEMO-ATLA.
- auth.py : connexion sans captcha pour les comptes DEMO-ATLA, seulement si demo_enabled (aperçu). C'était le seul blocage du parcours.
- Parcours vérifié par API : accueil, constantes, envoi aux services, validation du labo par le responsable seulement (l'agent est refusé), soin non fait sans motif refusé, délivrance partielle et rupture, alerte « Résultats prêts », traitement ajusté, fin de visite, départ, tableau de bord de l'administratrice sans contenu médical.
- Constats sans correction :
  - Pas de notion de responsable (service_level est un champ informatif).
  - L'administratrice n'a pas accès à l'équipe.
  - Pas de quotas par rôle.
  - Pas d'assurance, de matricule ni de bon à l'arrivée.
  - Pas de photo du résultat papier.
  - Pas de suivi après un départ normal (« parti »).
  - Listes non modifiables.


## 2026-11-29 · Parcours « Mamadou » complété (3 points)
- Accueil : prise en charge facultative (assurance, n° assuré, matricule, bon oui/non + n°) dans la visite (`coverage`), dialogue « Marquer arrivé » et « Sans rendez-vous ». Secrétaire et administratrice voient le détail ; médecin et infirmier voient seulement « Assuré : oui/non ».
- Laboratoire : import (appareil photo, image/scan, PDF, 10 Mo max) chiffré AES-256-GCM (`encrypt_bytes`) dans le stockage objet, attaché à la demande ; l'import fait passer « À valider » ; remplaçable avant validation, historique conservé ; saisie des valeurs inchangée. Validation réservée au responsable. Médecin : document et valeurs dans l'onglet Résultats après validation.
- Départ : un départ normal avec analyse ouverte crée un suivi `resultat_attendu` : « Suivi des demandes » en haut de « Mes patients » (médecin), alerte « Résultat prêt », ligne « résultat attendu pour ce patient » dans Visites (secrétaire), carte « Résultats attendus après départ » avec « En retard » (> 1 h) dans Activité (administratrice).
- Vérifié par API sur DEMO-ATLA avec patients TEST_ supprimés ensuite. Le cas « En retard » n'est pas vérifié (il faut plus d'1 h).


## 2026-11-29 · Équipe, droits, places par service, invitations
- Niveau responsable/agent par membre (`level`, `service`, `function`), un seul responsable actif ou invité par service ; migration au démarrage (démo DEMO-ATLA : `service_level`). Le responsable du labo valide (`can_validate_lab` suit le niveau).
- Responsable : carte « Mon service » sur l'Accueil (équipe en lecture, activité du jour), `GET /api/clinic/my-service`. Il ne crée pas de comptes.
- Délégation directeur vers administratrice (`clinic.admin_delegation` : équipe, listes, parcours ; parcours activé par défaut), `PUT /api/clinic/team/delegation` (directeur seul). L'administratrice ne modifie/suspend jamais le directeur, ne crée pas de compte de direction, jamais de contenu médical.
- Listes modifiables (analyses, bilans, soins) : `/api/clinic/lists/{lab|panel|care}` (ressource `catalogs`) ; Options pour le directeur, Accueil pour l'administratrice déléguée. Retirer = désactiver (pas de suppression).
- Places par clinique (`clinic.seats`) : 3 par service, 1 administratrice, 1 directeur ; montées au nombre actuel à la première lecture. Remplace la limite « 10 médecins ». Invitation en attente = place prise. Service complet : 409 SEAT_FULL et « Demander une augmentation » (`clinic_seat_requests`), traitée dans Admin > Mode Clinique (accepter, modifier, refuser, clinique prévenue). Admin : nombres par service modifiables.
- Invitation : nom, e-mail, téléphone, service, fonction, niveau ; lien 7 jours ; renvoyer (nouveau lien) ou annuler. E-mail par Brevo (configuré, envoi réel ; adresses @keneya.gn simulées).
- Écran Équipe refait d'après la maquette (3 cartes, Direction, Services, Membres des services).
- Vérifié par API (DEMO-ATLA, données TEST_ supprimées). Écrans non cliqués.


## 2026-11-29 · Paiements en ligne désactivés, essai Clinique 2 mois
- Réglage admin « Paiements en ligne » (`subscription_payments_enabled`, éteint par défaut) dans Admin > Mode Clinique. Éteint : `/v1/subscriptions/plans` ne renvoie ni moyens ni mode test, `/renew` refusé (403), paiement en ligne des consultations coupé aussi.
- Onglet Forfait (PlanTab) et page Mon forfait (PlanPage) : plus de formulaire de paiement ; message « Le paiement en ligne n'est pas encore disponible… ». Carte Clinique : « Essayer 2 mois gratuitement », puis nom, adresse, ville et « Démarrer l'essai gratuit » (`POST /api/clinic/trial` existant, un essai par compte, compte directeur, ouverture de l'espace clinique).
- Cause du bouton absent : dr.diallo avait déjà consommé son essai (clinique « Clinique de test » créée par un test le 29/11 à 03 h 11) ; clinique de test supprimée et essai remis à disposition.
- Allumé : comportement de paiement précédent inchangé.


## 2026-11-29 · Connexion rapide des profils clinique (étape 1)
- `/api/config/demo` (server.py) ajoute Infirmier, Laboratoire, Pharmacie, Directeur, Administratrice (comptes DEMO-ATLA, mot de passe `ATLA_PASSWORD` de `demo.py`), seulement si DEMO_MODE actif et si le compte existe ; pastille par bouton, 2 par ligne sur mobile (Login.jsx).
- diallo.labo : fonction « Laborantin » (base et script).
- Message d'essai : « directeur », « activez la formule Clinique ».
- Garde DEMO-ATLA : `demo_atla.py` refuse sans DEMO_MODE ; clinique masquée hors aperçu (`_memberships`, `admin_state`). Purge : `cd /app/backend && python scripts/demo_atla.py purge`.



## 2026-11-29 · Étape 2 : secrétariat Atlantique identique au cabinet
- Connexion rapide : « Secrétariat Atlantique » (toure) et « Médecin Atlantique » (barry).
- `demo_atla.py` crée le cabinet `DEMO-ATLA-CABINET` « Clinique Atlantique » : barry = compte médecin (profil `doctors`, créneaux), toure = compte secrétaire du cabinet ; tous deux restent membres de la clinique. Purge étendue.
- SecretarySideNav : entrée « Visites » retirée (menu Cabinet seul). Écran Visites inchangé pour les autres profils.
- « Envoyer à l'infirmier » (salle d'attente d'Aujourd'hui, fiche patient) : `POST /api/clinic/visits/send-to-nurse` (rendez-vous ou dossier) : numéro de suivi, file infirmière, notification. Carte « Parcours clinique du jour » sous Aujourd'hui (ticket, départ, suivis après départ, résultats à remettre).
- Patient sans rendez-vous : sexe facultatif, adresse facultative, assurance / matricule / bon sous « Plus d'informations » (stockés sur la fiche patient, repris à l'envoi à l'infirmier).

## 2026-11-29 · Étape 3 : espace infirmier
- File « Patients à préparer » : seulement les visites envoyées par l'accueil (`sent_to_nurse_at`), statut arrivé, plus anciennes en premier ; heure d'envoi et attente.
- Constantes complètes (`VitalsCard.jsx`) : tension sys/dia, pouls, température, SpO2, glycémie capillaire, poids, taille, IMC automatique, motif d'arrivée (repris de la visite). Visa (agent, date, heure) en base. « Valider les constantes ».
- Seuils de la clinique (`clinic.vital_thresholds`, défauts adultes indicatifs « à valider par le médecin de la clinique ») : `GET/PUT /api/clinic/nursing/thresholds` (directeur ou administratrice) ; écrans Options (directeur) et Accueil (administratrice). Bas / Élevé en couleur, bandeau « Alerte ».
- Validation : statut « Préparé », notification médecin « Patient n° X prêt, constantes prises (valeur à vérifier) » ; secrétariat voit « Constantes prises ».
- Soins : « Fait » notifie aussi le médecin ; « Non fait » exige un motif et crée l'alerte (existant).
- Plus tard : messagerie, vaccination, surveillance horaire, grossesse, accouchement, transmissions.


## 2026-11-29 · Refonte de l'espace infirmier (présentation)
- Compte clinique « infirmier » seul : `NurseShell.jsx` remplace la mise en page générique (ClinicSpace). Menu : Salle de soins (pastille à préparer + soins), Patients, Messages (notifications existantes, pastille), Équipe (responsable seulement ; serveur : `/api/clinic/my-service` 403 pour un agent).
- Carte clinique : `clinic_tenants.district` (« Nongo Tady, Ratoma » pour DEMO-ATLA). Barre du haut : recherche, En ligne / Hors ligne, cloche, nom et fonction · niveau.
- `GET /api/clinic/nursing/room` : une ligne par patient (à préparer + soins à faire), sexe, âge, médecin, heure, motif, allergies ; compteurs ; activité en phrases simples ; aucun montant.
- Équipe : membres, actions du jour par membre, places utilisées / autorisées.


## 2026-11-29 · Espace infirmier clinique : Salle de soins, Messages, Équipe, Gérer les accès
- Fichiers : NurseShell.jsx, NurseRoom.jsx, NurseMessages.jsx, NurseTeam.jsx, NurseKit.jsx (nouveaux ou réécrits) ; clinic_services.py (routes /nursing/room, /history, /visits/{id}/start, /messages, /messages/{id}/read, /team, /team/{mid}/tabs ; _need sur les routes infirmières) ; clinic_mode.py (/me renvoie nurse_tabs).
- Une ligne par soin, journal lisible (4 libellés), accès délégués par agent (clinic_members.nurse_tabs, tracés), Équipe 403 pour un agent.
- Compteurs à 0 le 29/11 : les soins faits ou non réalisés concernaient des patients de test supprimés ; le journal en garde la trace (« Patient retiré »).


## 2026-11-29 · Infirmier : afficher seulement ce qui a des données
- Règle commune `components/common/ShowWhenUseful.jsx` (isUseful, Useful, usefulTabs, usePagedList, ShowMore), indépendante de l'infirmier.
- Salle de soins, Messages, Équipe : compteurs, filtres et blocs vides non rendus ; journaux paginés côté serveur (8 par page + total) : /nursing/activity, /nursing/team/journal.
- Les actions sur des visites supprimées (sans nom de patient) ne sont plus listées dans les journaux infirmiers.


## 2026-11-29 · Infirmier : correctifs Équipe, déconnexion, compteurs
- Cause du plantage Équipe : `j.items.length` évalué au premier rendu (items null) dans NurseTeam.jsx ; corrigé.
- AppErrorBoundary : erreur d'affichage distinguée de l'erreur réseau, consignée en console et via POST /api/client-errors (journal backend).
- Déconnexion en bas du menu et dans le menu du nom (logout existant), confirmation si constantes en cours.
- Compteurs : toujours 4, centrés, gris à 0.



## 2026-11-29 · Médecin en mode clinique : partie A (adaptée) et partie B
- Mode clinique = médecin membre actif d'une clinique (`useDoctorClinic`). Menu : Aujourd'hui, Agenda, Patients, Statistiques, Documents, Messages, Mon profil, Sécurité, CLINIQUE (Suivi des demandes, Échanges avec les services). Caisse et Espace clinique retirés (mobile : Caisse → Suivi). Médecin hors clinique inchangé.
- Aujourd'hui : tuiles `GET /api/clinic/doctor/today` (salle d'attente, vus, résultats, demandes en cours, actes, sans montant) ; bannière annuaire masquée ; salle d'attente = file clinique (sans « Arrivé » si infirmerie active, sans doublon) ; « Démarrer » ouvre `/medecin?v=clinic-consult&visit=…`.
- Consultation clinique existante améliorée : en-tête fixe (allergie, motif, antécédents, constantes de l'infirmier, hors normes en rouge), actions en haut, Retours affiché seulement s'il y a un retour, Terminer avec confirmation si demandes en cours, écran de fin.
- Prescriptions : fréquentes avec tube, résumé des tubes, « déjà faite le … : refaire ? » (`recent_labs`), raison d'urgence obligatoire, blocs vides réduits à « + Ajouter », alerte allergie rouge, barre du bas fixe avec pastilles, suivi des demandes, onglets sous 1024 px. `GET /api/clinic/doctor/requests`. `_req_out` renvoie doses et délivrance.


## 2026-11-29 · Médecin clinique : corrections
- Aucun montant pour le médecin de clinique (`is_clinic_doctor`) : /doctors/me sans tarif (PATCH garde le tarif existant), /appointments/stats sans recettes ; Mon profil sans Encaissement, Forfait, tarif ni bannière annuaire ; Statistiques sans Recettes ni moyens de paiement.
- Retour médecin seulement quand TOUS les services ont fini (`back_if_done` après soins/pharmacie, `results_ready` vérifie tous les services).
- « Constantes non prises » + POST /api/clinic/visits/{vid}/back-to-nurse (infirmier notifié) ; correction de constante par le médecin tracée (ancienne valeur, qui, quand, audit « Constante corrigée »).
- « Sans RDV » en mode clinique : renvoie vers l'accueil. Échanges vides : une ligne. Suivi des demandes paginé 8 + Afficher plus.

## 2026-11-29 : correctif urgent /medecin (barry, clinique)
- Cause 1 : DoctorDashboard.jsx, ancien bloc « stats-old » lisant stats.revenue_by_method.CASH (absent pour médecin clinique) : bloc supprimé.
- Cause 2 : StatsView.jsx ByMethod lisait s.revenue_by_method[m] avant que le mode clinique soit connu : garde ajoutée, tuile Recettes masquée si absente.
- Vérifié dans Chromium : barry (10 pages + consultation) et médecin Cabinet test (montants présents).


## 2026-11-29 : refonte visuelle consultation clinique (style Cabinet)
- ConsultScreen réécrit : StepTabs/StepFooter du Cabinet (props steps/left/badges/children, défauts inchangés), en-tête initiales + allergie + « Enregistré à », carte « Repères » (ClinicMarks.jsx : tuiles constantes, correction tracée, allergies, dernière visite, créatinine, demandes/retours).
- Motif/Anamnèse/Examen sérialisés dans motif_exam (une rubrique par ligne). Étape « Retours des services » seulement si un service a répondu, ouverte d'office en retour médecin.
- Prescriptions : carte titre, 3 blocs même hauteur, liste d'analyses unique (CatalogSearch suggest=false), suivi sous la page, barre bas offset nav mobile.
- Compte rendu en rubriques repliables, [À compléter] en placeholder, actions dans la barre du bas.
- Mode clinique : Patients/Agenda ouvrent le dossier (ClinicFileGate.jsx) avec « Démarrer la consultation » si visite en cours, sinon message accueil. Paiements et reçus masqués au médecin de clinique. Documents « de la clinique ».
- Suivi des demandes : filtres service / en cours (paramètres service, open_only).


## 2026-11-29 : Laboratoire clinique, écran 1 « Analyses » + partie B
- Écran 1 (LabSpace.jsx) : 4 compteurs (En attente, En cours, À valider, Rendus aujourd'hui), filtres Tout / À saisir / À valider / Rendus, urgences en tête, DS-ID, 8 lignes + « Afficher plus » (GET /clinic/lab/requests?filter&offset&limit).
- Écran 2 (LabSheet.jsx) : en-tête patient, N° d'examen, onglets par fiche, table Résultat/Unité/Référence/Indicateur, ajout d'analyse, commentaire, brouillon, envoi à validation, validation directe (responsable, serveur), non réalisée avec motif (POST /lab/requests/{rid}/not-done), correction = version « Corrigé ».
- N° d'examen AAAAMM/0001 : compteur atomique clinic_counters (exam_number dans clinic_consult.py).
- Références Atlantique dans clinic_catalog (params/sheet, ensure_lab_refs au démarrage, jamais remplacées). Hémogramme BC-10 : paramètres sans références (tranches âge/sexe non fournies).
- Reste partie A : menu Analyses · Patients · Messages · Équipe, Messages, Équipe/Gérer les accès, Patients en lecture.


## 2026-11-29 : Laboratoire clinique, coque, menu, hémogramme
- LabShell.jsx (coque infirmière réutilisée : Side/Top exportés de NurseShell, NurseMessages et NurseTeam paramétrés) : Analyses · Patients · Messages · Équipe (responsable, contrôle serveur _head_lab), pastilles, carte « Nongo Tady, Ratoma ».
- Backend clinic_services.py : /lab/me, /lab/messages (+read), /lab/team, /lab/team/journal, /lab/team/{mid}/tabs (lab_tabs, tracé), /lab/patients (lecture, sans diagnostic/antécédents/ordonnance). Notifications « Demande urgente » et « Résultat à valider ».
- Hémogramme BC-10 : refs par tranche (nn, enfant, homme, femme) dans clinic_catalog.params[].refs ; colonne choisie selon âge/sexe (LabSheet.ageGroup).
- Filtre « Rendus aujourd'hui » aligné au compteur ; filtre « Non réalisées » séparé. Échanges : « N° d'examen ».
- Retour médecin rejoué (labo + pharmacie) : OK.


## 2026-11-29 : Pharmacie clinique, écran 1 « Ordonnances » + partie B
- PharmacySpace.jsx : 4 compteurs (À délivrer, Délivrée en partie, Non délivrée à signaler, Délivrées aujourd'hui), filtres, DS-ID, 8 lignes + « Afficher plus » (GET /clinic/pharmacy/requests?tab&offset&limit). Ancienne coque conservée.
- PharmaSheet.jsx : ordonnance signée = PDF A4 existant (buildPrescriptionPDF) rendu en images couleur via pdfjs, impression du même PDF ; table Délivré en boîtes, Substituer / Non délivré avec motif, allergie (409 ALLERGY + motif), expirée (409 EXPIRED + confirmation), double délivrance (seen_at), quantité ≤ prescrit. GET /clinic/pharmacy/requests/{rid} (ordonnance sans notes ni diagnostic).
- Clôture : partielle tant qu'une ligne « En partie », puis Compléter → delivree ; tout non délivré → non_faite. Médecin alerté pour substitution / non-délivrance (motif visible dans Retours des services).
- Reste : coque, menu Ordonnances · Patients · Messages · Équipe, Messages, Équipe, Patients (envoi suivant).


## 2026-11-29 — Pharmacie clinique : corrections + coque
- Ordonnance signée : chargement, contrôle « page non vide », « Ordonnance indisponible » + « Réessayer », délai 20 s (PharmaSheet.jsx).
- Délivrance pleine largeur : ordonnance 36 % à gauche (≥1280 px), au-dessus sinon ; lignes en grille / cartes sur mobile ; boutons sous la ligne ; barre Confirmer fixe sur mobile.
- État unique serveur (`state`, `missing`) : todo / partial / missing (« Délivrée · n non délivré ») / none / delivered ; compteurs cliquables, filtre `signal`.
- Délivrance d'une ligne : écriture conditionnelle (anti double délivrance simultanée).
- Coque PharmaShell : Ordonnances · Patients · Messages · Équipe (responsable) · Aide et raccourcis · Déconnexion. Routes /api/clinic/pharmacy/{me,messages,patients,team,team/journal,team/{mid}/tabs}.
- Reste : stock et prix (non demandés).
- 2026-11-29 : Ticket patient imprimable (PharmaTicket.jsx) : format 80 mm, médicaments remis / substitués / non remis, quantité, reste à retirer, posologie ; aucun prix ni diagnostic.



## 2026-11-29 — Profil Directeur (clinique)
- DirectorShell (compte « directeur » seul) : Tableau de bord · Coordination · Patients · Messages · Équipe et droits · Options · Aide et raccourcis · Déconnexion.
- Routes /api/clinic/direction/* (clinic_direction.py) : me, dashboard, coordination, patients, messages (+read), visits/{vid}/suivi, team, team/invite (send ou lien), invites/{id}/resend|link, DELETE invites/{id}, team/{mid}/lead|suspend|reactivate|remove (retrait doux, statut REMOVED), team/journal. 403 pour tout rôle hors direction ; administratrice selon délégation existante (journeys / team).
- Droits de l'administratrice : 3 interrupteurs sur la délégation existante (PUT /api/clinic/team/delegation), directeur seul.
- Caisse : reportée (tarifs + Encaisser au secrétariat + Caisse directeur en lecture seule). Aucun montant.
- NurseMessages : correctif de débordement horizontal (min-w-0 sur l'aperçu).
- 2026-11-29 : Équipe et droits — « Annuler l'invitation » (confirmation d'une ligne, place libérée, journal), invitations expirées affichées « Invitation expirée » (non comptées), « expire dans n jours » ; PUT /api/clinic/direction/delegation journalise « a activé / a retiré … » par interrupteur ; message de confirmation posé sur le champ de recherche, 4 s.
- 2026-11-30 : Coque administratrice (Mme Sylla) = DirectorShell filtré : Messages toujours ; Suivre les parcours → Tableau de bord/Coordination/Patients (sans carte Administratrice) ; Gérer l'équipe → Équipe et droits (sans interrupteurs, pas de « Gérer » sur la direction ni sur soi) ; Gérer les listes → Options (éditeur de listes). Menu relu à chaque changement de page et toutes les 30 s ; « Un droit a changé. » si page retirée. Journal en phrases à son nom. Invitation directeur/administratrice : 403. NurseMessages : correctif débordement (grid minmax).
- 2026-11-30 : Messages partagés : aperçu sur 2 lignes (line-clamp), min-w-0 partout, texte complet au détail ; rendez-vous de contrôle notifié au secrétariat seulement (plus à l'administratrice) ; carte Équipes : service complet en gris foncé « · Complet ». Résumé du soir au directeur : non fait (à faire).
- 2026-11-30 : Médecin clinique : GET /api/clinic/doctor/today renvoie aussi appts (état tiré de la visite clinique : attendu/infirmier/pret/vu/termine), walkins, nurse, expected ; bloc « Rendez-vous du jour », en-tête unifié, salle d'attente de l'Agenda (« Appeler » seulement si prêt), couleurs Agenda selon la visite clinique. Cabinet inchangé. Restent : « pris par » pour booked_by=clinic, 2 RDV même patient/jour = 1 visite, grille Semaine 760 px à 390/768.
- 2026-11-30 (suite) : clinique — menu Agenda sans Marquer arrivé/Démarrer (403 serveur PATCH ARRIVED médecin clinique et /clinic/visits/{id}/start sur a_venir ou arrivé non préparé) ; file DoctorQueue sans les visites liées à un RDV ; 2e RDV même jour « Regroupé avec… » + 409 same_day et confirmation (StaffBookingDialog, NewApptPanel) ; « pris par le médecin (suivi) » (booked_by=clinic) ; Agenda ≤1023 px vue Jour seule ; état « À l'accueil » (arrivé non envoyé à l'infirmier). Restent : arrivée /caisse non reportée sur la visite clinique.
- 2026-11-30 (parcours accueil) : /caisse et Agenda secrétariat en clinique → « Marquer arrivé » = POST /clinic/visits/{id}/arrive (le RDV passe aussi ARRIVED), « Envoyer à l'infirmier » (send-to-nurse visit_id) ; PATCH ARRIVED refusé (403) pour un médecin de clinique ; /clinique Visites : bouton Envoyer à l'infirmier ; 7 états partagés (lib/clinicStates.js) ; compteurs médecin = patients ; « Sans RDV » médecin retiré en clinique. Restent : /caisse à 768 px (tableau), filtres sec-filters, chips sur 2 lignes, légendes, ancien arrived_at.
- 2026-11-30 (accueil direct) : POST /clinic/visits/{id}/to-doctor (prepare + direct_to_doctor, journal, 409 si chez l'infirmier) ; « + Patient sans rendez-vous » clinique (NewVisitDialog : médecin en boutons + « Le premier libre », motif, Envoyer à l'infirmier / au médecin / Garder à l'accueil, 409 has_appt → « Marquer arrivé son rendez-vous ») dans /caisse et Visites ; étiquettes « Sans infirmier » / « Sans rendez-vous » ; fiche médecin « Pas de constantes prises… » ; recherche par nom inclut les patients des RDV des médecins de la clinique. Restent : boutons d'envoi sur 3 lignes dans /caisse, fenêtre 390 pas tout à fait plein écran, carte Parcours sans boutons pour RDV à l'accueil, rappel « Pas de constantes » absent des repères après l'étape 1.
- 2026-12-01 : Médecin clinique aligné sur la production : carte « Votre journée » (onglets À recevoir / En salle d'attente / Terminés / Tous, actions Démarrer la consultation / Reprendre / Lire les résultats / Voir), « Sans RDV » (message seul), carte « Patient suivant », état « attendu » renommé « confirme » (Confirmé) partout, sous-titre patients/prêts/infirmier/accueil, menu clinique avec « Mon activité » / « Mon cabinet », barre du bas sans Caisse, tuiles centrées. Restent : fiche patient d'un RDV terminé (Déplacer, Prochain rendez-vous), Retour des services seulement après « Attendre les services ».
- 2026-12-01 (parcours cohérent) : envoi aux services → services_en_cours (« En attente des services ») ; retour labo/soins → alertes médecin ; Votre journée inclut les sans-RDV dans tous les états ; secrétariat : sans-RDV dans Rendez-vous du jour/salle d'attente/tuiles ; infirmier : sent_at corrigé, préparation hors « Réalisés » ; labo : avertissement analyses sans résultat ; fuseau clinique (fmtTime/hhmmClinic) ; title_name serveur (visites, demandes, salle de soins) ; « de la clinique » ; RDV COMPLETED à la fin de visite ; fiche terminée sans « doit d'abord… ». Restent : noms tronqués (cartes /caisse < 1280 px), title_name direction/labo/en-tête consult, sans-RDV absents de /patients/mine, « Retour médecin » chez kane/sylla, facturation sans-RDV, heure navigateur dans TodayView (retard).
- 2026-12-01 (retours des services) : soin non réalisé = service terminé (non_faite/faite, plus « partielle ») ; alerte partielle (_services_summary, tuile + À traiter « Premiers retours ») ; « Retour des services » / « En attente des services » partout (VISIT_LABELS, direction) ; pharmacie onglet « Non délivrées » + texte de confirmation selon quantités ; heure clinique pour « Enregistré à » ; soins sans heure = « dès que possible » ; title_name labo/pharmacie/direction/consultation ; « Ma clinique » ; rôle écrit une fois ; sans-RDV dans /patients/mine ; fin de consultation sans RDV « Retour à l'accueil pour le départ ». Restent : DoctorQueue en double au retour, date d'en-tête à l'heure du navigateur, « Mes consultations », téléphone « – », explication caisse 0 GNF.
- 2026-12-02 (date, doublons, noms) : clinicDate() (Africa/Conakry, « Mercredi 2 décembre 2026, 0 h 22 ») pour médecin, labo, directeur/administratrice et secrétariat ; DoctorQueue retiré de « Aujourd'hui » clinique ; noms « Prénom Nom » sur toutes les réponses /clinic* (api.js fixNames) ; « Non réalisé » (REQUEST_LABELS) ; labo sans « · responsable » ; « Mes consultations » inclut les visites clinique terminées ; téléphone de la visite ou « Non renseigné » ; Caisse : « Aucun acte facturé » (visites clinique terminées) ; secrétariat : « Parti avant la fin » tant que non terminé, « Départ » ensuite ; file/journée du médecin gardent les visites actives d'avant minuit. Restent : carte « Patient suivant » (doublon à l'état prêt), tuile Salle d'attente ≠ onglet à l'état retour, débordement fiche patient 768 px (Téléphone), texte activité infirmier et recherche patient en minuscules, « Soin non fait » dans facturation, frise directeur « Préparé par l'infirmier » pour envoi direct, motif accueil dans Mes consultations, visite TEST_E 261201-008 non supprimée.
- 2026-12-02 (passage de minuit) : day_q (jour + veille non partie) pour secrétariat (/clinic/visits), médecin (doctor/today, seen/acts du jour seulement), directeur (_board), dashboard, salle infirmier ; étiquette « Hier » triée en tête (Parcours clinique, tableau et salle d'attente secrétariat, Votre journée, directeur, Caisse) ; Caisse Aujourd'hui = impayés d'hier + clinique à vérifier d'hier ; waitingOf() commun tuile/onglet ; carte « Patient suivant » retirée ; dayRows : un patient une fois par bloc ; noms (activité infirmier, recherche sans RDV) ; « Soin non réalisé » en facturation ; visite TEST_E 261201-008 supprimée. Restent : badge « Hier » facturation et files infirmier/labo/pharmacie, title_name billing/dashboard, tuiles directeur hors demandes d'hier, nom tronqué 390 px secrétariat, sec-kpi-waiting ≠ médecin à l'état retour.
- 2026-12-02 (fiche patient) : list_mine = une ligne par visite clinique commencée (date de visite, motif extrait de « Motif : », status_label, kind) + consultations cabinet datées par finished_at, dédoublonnées par appointment_id ; Ouvrir → /medecin?v=clinic-consult ; my_patients last_visit = RDV COMPLETED + visites clinique commencées ; TABS « Tous » en premier ; sec-filters flex-wrap ; identité fiche grid-cols-2/sm:4/md:flex-wrap ; données : 5 RDV ARRIVED passés DS-0046/DS-0051 → NO_SHOW, RDV de la visite terminée 23c71d3d remis COMPLETED, visites 59d98a58/3a38d678 → parti_avant_la_fin. Restent : Ouvrir = écran éditable, « Dernière visite » absente des cartes mobiles, libellé Terminé/Terminée.
- 2026-12-02 (audit A+B) : docs orphelins supprimés (3 ORD, 1 CR) ; remove_visit (archivage si document) ; ConsultGone + lecture seule ClinicConsultReadOnly + « Nouvelle version » (versions dans clinic_consults) ; retard : depuis HH h MM (durée), étape Médecin depuis direct_at/started_at ; Dernière visite sur carte mobile ; « Motif non précisé » ; pharmacie libellés/date/« Ancienne » ; labo date, pluriels tubes, Tout sans rendus anciens ; infirmier sans lignes de visites disparues ; directeur argent du jour (_money), seatsTxt, « Cette vue ne montre aucun contenu médical » ; secrétariat attente moyenne du jour + « À clôturer » (> 4 h) ; journal équipe ×n, délégation avant → après (route /team/delegation) ; avatars ini sans « Dr » + avColor ; barre Compte rendu (retour à la ligne) et pied affiché sans compte rendu. Restent : B7 avant → après sur /direction/delegation, backTo history, tabs.tout labo, attente moyenne en h/min. À faire ensuite : lot C (C1 options, C2 tout lu, C3 nettoyage, C4 script DEMO-ATLA J/J-1 lancé par l'agent seulement).
- 2026-12-02 (lot C + retouches) : ListsEditor recherche + groupes repliables + confirmation Retirer ; cloche « Tout marquer comme lu » (ouvrir ne marque plus tout lu) ; scripts backend/scripts/clean_test_visits.py (remove_visit, --dry) et seed_demo_day.py (DEMO-ATLA P1-P3 : Minuit J-1 terminée, Retard prepare 1 h 15, Départ terminée ; médecin barry) ; dur() « 9 h 04 » ; journal équipe phrase + heure à droite, délégation au même format depuis /team/delegation ; barre Compte rendu ≤ 4 boutons + menu « Plus » (MoreActions, ancré à droite sur mobile) ; Retour au dossier → fiche patient (pid) ; dates des transmissions/messages infirmier (dayHm). Restent : anciennes lignes « a modifié les droits » du journal, dates brutes du panneau de la cloche, durées « N min » côté Cabinet, compteur « Terminés aujourd'hui » directeur.
- 2026-12-03 (compteurs, démo, départ) : compteurs du jour sans visites d'hier (secrétariat liveToday, résumé médecin) ; directeur « Terminés aujourd'hui » inclut termine ; étape « Départ » (remplace Caisse), jamais Retard ; patients ?suivi/patients : étape aussi pour visites d'hier non parties ; idLine = âge ; seed DEMO-ATLA : demo_key en base, DS-xxxx, date de naissance, motif « Consultation de démonstration » ; secrétariat « Départ à faire » / « Parti à H h MM » ; journal : anciennes lignes réécrites à l'affichage ; cloche relWhen ; Cabinet fmtDur. Restent : libellé « Consultation terminée (Caisse) » et « Préparé par l'infirmier » dans la fiche de suivi, filtre « Terminés (2) » et pied médecin avec la veille, heure du journal avec zéro initial, espace insécable dans les durées.
















- Reste : l'administratrice garde l'ancienne coque ; FRONTEND_URL des liens d'invitation = domaine de l'aperçu « sante-guinee ».

