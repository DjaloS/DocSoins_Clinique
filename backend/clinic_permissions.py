import re as _re


def title_name(n: str | None) -> str:
    """Même écriture du nom partout (« Test Test1 »), comme titleName côté interface."""
    words = (n or "").strip().split()
    return " ".join(w if w.lower().rstrip(".") == "dr" else _re.sub(r"(^|[-'’])(\w)", lambda m: m.group(1) + m.group(2).upper(), w.lower()) for w in words)



"""DocSoins Clinique : matrice unique rôle x ressource, modules et menus. Toutes les routes clinique passent par authorize()."""

ROLES = ("directeur", "administratrice", "secretaire", "medecin", "infirmier", "laboratoire", "pharmacie")
ROLE_LABELS = {"directeur": "Directeur", "administratrice": "Administratrice", "secretaire": "Secrétaire", "medecin": "Médecin",
               "infirmier": "Infirmier", "laboratoire": "Laboratoire", "pharmacie": "Pharmacie"}

# Contenu médical : jamais accessible au directeur, à l'administratrice ni à la secrétaire.
MEDICAL_RESOURCES = {"medical_record", "vitals", "care_tasks", "lab_requests", "lab_clinical_info", "lab_results",
                     "prescription", "allergies", "reports"}

ADMIN_DATA = {"identity": "rw", "insurance": "rw", "appointments": "rw", "tracking": "rw", "statuses": "rw", "billing": "rw"}

# r = lecture, w = écriture. Ce qui n'est pas listé est refusé.
MATRIX = {
    "directeur": {"activity": "r", "team": "rw", "options": "rw", "audit": "r", "identity": "r", "tracking": "r", "statuses": "r", "catalogs": "rw"},
    "administratrice": dict(ADMIN_DATA),
    "secretaire": dict(ADMIN_DATA),
    "medecin": {"identity": "r", "appointments": "r", "tracking": "r", "statuses": "rw", "medical_record": "rw", "vitals": "r",
                "prescription": "rw", "allergies": "r", "reports": "rw", "lab_requests": "rw", "lab_clinical_info": "rw",
                "lab_results": "r", "teleconsultation": "rw", "service_requests": "rw", "threads": "rw"},
    "infirmier": {"identity": "r", "tracking": "r", "statuses": "rw", "vitals": "rw", "care_tasks": "rw"},
    "laboratoire": {"identity": "r", "tracking": "r", "lab_requests": "rw", "lab_clinical_info": "r", "lab_results": "rw"},
    "pharmacie": {"identity": "r", "tracking": "r", "prescription": "r", "allergies": "r", "dispensing": "rw"},
}

# Délégation du directeur à l'administratrice (jamais de contenu médical).
DELEGATIONS = {"team": ("Gérer l'équipe", {"team": "rw"}), "lists": ("Gérer les listes", {"catalogs": "rw"}),
               "journeys": ("Suivre les parcours", {"activity": "r"})}
DEFAULT_DELEGATION = {"team": False, "lists": False, "journeys": True}


def delegated(roles: list[str], clinic: dict) -> dict:
    """Droits ajoutés à l'administratrice par le directeur (ressource -> actions)."""
    if "administratrice" not in roles:
        return {}
    d = {**DEFAULT_DELEGATION, **(clinic.get("admin_delegation") or {})}
    out = {}
    for k, (_, grants) in DELEGATIONS.items():
        if d.get(k):
            for res, act in grants.items():
                out[res] = out.get(res, "") + act
    return out


# Places par service (stockées par clinique, modifiables par l'admin DocSoins seulement).
SERVICES_TEAM = {  # clé : libellé, sous-titre, rôle, fonctions
    "secretariat": ("Secrétariat", "Accueil", "secretaire", ["Secrétaire"]),
    "infirmerie": ("Infirmerie", "Soins", "infirmier", ["Infirmier", "Sage-femme", "Aide-soignant"]),
    "medecins": ("Médecins", "Médical", "medecin", ["Médecin"]),
    "laboratoire": ("Laboratoire", "Analyses", "laboratoire", ["Responsable du laboratoire", "Laborantin"]),
    "pharmacie": ("Pharmacie", "Délivrance", "pharmacie", ["Pharmacien", "Aide-pharmacie"]),
}
SEAT_KEYS = (*SERVICES_TEAM, "administratrice", "directeur")
SEAT_LABELS = {**{k: v[0] for k, v in SERVICES_TEAM.items()}, "administratrice": "Administratrice", "directeur": "Directeur"}
DEFAULT_SEATS = {**{k: 3 for k in SERVICES_TEAM}, "administratrice": 1, "directeur": 1}
ROLE_SEAT = {**{v[2]: k for k, v in SERVICES_TEAM.items()}, "administratrice": "administratrice", "directeur": "directeur"}


def seats_of_roles(roles: list[str]) -> set[str]:
    return {ROLE_SEAT[r] for r in roles if r in ROLE_SEAT}


def service_of(m: dict) -> str | None:
    if m.get("service") in SERVICES_TEAM:
        return m["service"]
    return next((k for k, v in SERVICES_TEAM.items() if v[2] in (m.get("roles") or [])), None)


# Un rôle dont le module est coupé n'a plus aucun droit dans cette clinique.
ROLE_MODULE = {"infirmier": "nursing", "laboratoire": "lab", "pharmacie": "pharmacy"}
RESOURCE_MODULE = {"lab_requests": "lab", "lab_clinical_info": "lab", "lab_results": "lab", "care_tasks": "nursing",
                   "dispensing": "pharmacy", "teleconsultation": "teleconsultation"}

MODULES = [  # clé, libellé, valeur par défaut, verrouillé (non modifiable pour l'instant)
    ("lab", "Laboratoire interne", False, False),
    ("nursing", "Soins infirmiers", False, False),
    ("pharmacy", "Pharmacie interne", False, False),
    ("waiting_screen", "Écran de salle d'attente", False, False),
    ("hospitalization", "Hospitalisation (prévue plus tard)", False, True),
    ("teleconsultation", "Téléconsultation", False, False),
    ("email_reminders", "Rappels par e-mail", True, False),
    ("sms", "Rappels par SMS", False, True),
    ("whatsapp", "Rappels par WhatsApp", False, True),
]
MODULE_DEFAULTS = {k: d for k, _, d, _ in MODULES}
LOCKED_MODULES = {k for k, _, _, locked in MODULES if locked}

# Menus : clé, libellé, ressource exigée, action, module exigé.
MENUS = [
    ("accueil", "Accueil", None, None, None),
    ("visites", "Visites", "tracking", "r", None),
    ("mes_patients", "Mes patients", "service_requests", "w", None),
    ("echanges", "Échanges avec les services", "threads", "r", None),
    ("documents", "Documents", "prescription", "w", None),
    ("laboratoire", "Laboratoire", "lab_results", "r", "lab"),
    ("soins", "Soins infirmiers", "care_tasks", "r", "nursing"),
    ("pharmacie", "Pharmacie", "dispensing", "r", "pharmacy"),
    ("salle", "Écran de salle d'attente", "tracking", "r", "waiting_screen"),
    ("teleconsultation", "Téléconsultation", "teleconsultation", "r", "teleconsultation"),
    ("facturation", "Récapitulatif de facturation", "billing", "r", None),
    ("activite", "Activité", "activity", "r", None),
    ("equipe", "Équipe et droits", "team", "w", None),
    ("options", "Options", "options", "w", None),
    ("journal", "Journal", "audit", "r", None),
]

DENIED = "Accès refusé : votre rôle dans cette clinique ne permet pas cette action."
DENIED_MEDICAL = "Accès refusé : le contenu médical est réservé aux soignants concernés de la clinique."
DENIED_MODULE = "Ce module n'est pas activé pour votre clinique."


def modules_of(clinic: dict) -> dict:
    m = {**MODULE_DEFAULTS, **(clinic.get("modules") or {})}
    for k in LOCKED_MODULES:
        m[k] = False
    return m


def active_roles(roles: list[str], modules: dict) -> list[str]:
    return [r for r in roles if r in MATRIX and modules.get(ROLE_MODULE.get(r), True) is not False]


def can(roles: list[str], modules: dict, resource: str, action: str, extra: dict | None = None) -> bool:
    mod = RESOURCE_MODULE.get(resource)
    if mod and not modules.get(mod):
        return False
    if resource not in MEDICAL_RESOURCES and action in (extra or {}).get(resource, ""):
        return True
    return any(action in MATRIX[r].get(resource, "") for r in active_roles(roles, modules))


def denial(roles: list[str], modules: dict, resource: str, action: str, extra: dict | None = None) -> str | None:
    """None si autorisé, sinon le message de refus (403)."""
    if can(roles, modules, resource, action, extra):
        return None
    mod = RESOURCE_MODULE.get(resource)
    if mod and not modules.get(mod):
        return DENIED_MODULE
    return DENIED_MEDICAL if resource in MEDICAL_RESOURCES else DENIED


def menus_for(roles: list[str], modules: dict, extra: dict | None = None) -> list[dict]:
    out = []
    for key, label, res, act, mod in MENUS:
        if mod and not modules.get(mod):
            continue
        if res and not can(roles, modules, res, act, extra):
            continue
        out.append({"key": key, "label": label})
    return out


# Visites : statuts et transitions autorisées (contrôlées par le serveur).
VISIT_STATUSES = ("a_venir", "arrive", "prepare", "en_consultation", "services_en_cours", "retour_medecin", "termine", "parti", "parti_avant_la_fin")
VISIT_LABELS = {"a_venir": "À venir", "arrive": "Arrivé", "prepare": "Préparé", "en_consultation": "En consultation",
                "services_en_cours": "En attente des services", "retour_medecin": "Retour des services", "termine": "Terminé",
                "parti": "Parti", "parti_avant_la_fin": "Parti avant la fin"}
CLOSED_STATUSES = {"termine", "parti", "parti_avant_la_fin"}
TRANSITIONS = {
    "a_venir": {"arrive"},
    "arrive": {"prepare", "en_consultation", "services_en_cours", "parti_avant_la_fin"},
    "prepare": {"en_consultation", "parti_avant_la_fin"},
    "en_consultation": {"services_en_cours", "termine", "parti_avant_la_fin"},
    "services_en_cours": {"retour_medecin", "termine", "parti_avant_la_fin"},
    "retour_medecin": {"en_consultation", "termine", "parti_avant_la_fin"},
    "termine": {"parti"},
    "parti": set(),
    "parti_avant_la_fin": set(),
}
ACCUEIL = {"secretaire", "administratrice"}
SOIGNANTS = {"medecin", "infirmier", "laboratoire", "pharmacie"}
# Qui peut poser chaque statut.
STATUS_ROLES = {"arrive": ACCUEIL, "prepare": {"infirmier", "medecin"}, "en_consultation": {"medecin"},
                "services_en_cours": SOIGNANTS | ACCUEIL, "retour_medecin": SOIGNANTS, "termine": {"medecin"} | ACCUEIL,
                "parti": ACCUEIL, "parti_avant_la_fin": ACCUEIL | SOIGNANTS}


def transition_denial(roles: list[str], modules: dict, current: str, target: str) -> str | None:
    if target not in TRANSITIONS.get(current, set()):
        return f"Passage impossible : « {VISIT_LABELS.get(current, current)} » vers « {VISIT_LABELS.get(target, target)} »."
    if not set(active_roles(roles, modules)) & STATUS_ROLES[target]:
        return DENIED
    return None


# Demandes de service (labo, soins, pharmacie) : ressource de chaque service et module exigé.
SERVICES = {"labo": ("lab_requests", "lab", "le laboratoire"), "soins": ("care_tasks", "nursing", "les infirmiers"),
            "pharmacie": ("dispensing", "pharmacy", "la pharmacie")}
REQUEST_LABELS = {"recue": "Reçue", "en_cours": "En cours", "a_valider": "À valider", "prete": "Prête", "faite": "Faite",
                  "non_faite": "Non réalisé", "delivree": "Délivrée", "partielle": "Partielle", "annulee": "Annulée"}
REQUEST_TRANSITIONS = {
    "recue": {"en_cours", "non_faite"},
    "en_cours": {"a_valider", "prete", "faite", "partielle", "non_faite", "delivree"},
    "a_valider": {"prete", "en_cours"},
    "prete": {"faite", "delivree"},
    "partielle": {"en_cours", "faite", "delivree"},
}
