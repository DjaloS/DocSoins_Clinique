"""Familles thérapeutiques du référentiel médicaments (rattachement par DCI), utilisées pour l'alerte allergie."""
import re
import unicodedata

# clé: (libellé, racines DCI membres, termes d'allergie reconnus)
FAMILIES = {
    "penicillines": ("pénicillines", ["amoxicilline", "ampicilline", "benzylpenicilline", "phenoxymethylpenicilline", "penicilline", "oxacilline",
                                      "cloxacilline", "dicloxacilline", "flucloxacilline", "piperacilline", "ticarcilline", "pivmecillinam", "mecillinam",
                                      "benzathine", "extencilline", "temocilline", "bacampicilline"], ["penicilline", "penicillines", "peni", "betalactamine"]),
    "cephalosporines": ("céphalosporines", ["cef", "ceph"], ["cephalosporine", "cephalosporines"]),
    "sulfamides": ("sulfamides", ["sulfamethoxazole", "cotrimoxazole", "sulfadiazine", "sulfadoxine", "sulfasalazine", "sulfaguanidine"], ["sulfamide", "sulfamides", "sulfa"]),
    "macrolides": ("macrolides", ["azithromycine", "clarithromycine", "erythromycine", "spiramycine", "roxithromycine", "josamycine"], ["macrolide", "macrolides"]),
    "quinolones": ("quinolones", ["ciprofloxacine", "ofloxacine", "levofloxacine", "norfloxacine", "moxifloxacine", "loméfloxacine", "acide nalidixique"], ["quinolone", "quinolones", "fluoroquinolone", "fluoroquinolones"]),
    "ains": ("anti-inflammatoires non stéroïdiens", ["ibuprofene", "ketoprofene", "diclofenac", "naproxene", "acide acetylsalicylique", "aspirine",
                                                    "piroxicam", "meloxicam", "celecoxib", "indometacine", "acide niflumique", "acide mefenamique", "flurbiprofene",
                                                    "etoricoxib", "nimesulide", "aceclofenac"], ["ains", "anti inflammatoire", "anti inflammatoires", "aspirine", "salicyle", "salicyles"]),
    "opioides": ("opioïdes", ["codeine", "tramadol", "morphine", "oxycodone", "fentanyl", "dihydrocodeine", "pethidine", "buprenorphine"], ["opioide", "opioides", "opiace", "opiaces", "morphinique"]),
    "tetracyclines": ("tétracyclines", ["doxycycline", "tetracycline", "minocycline", "lymecycline"], ["tetracycline", "tetracyclines", "cycline", "cyclines"]),
    "aminosides": ("aminosides", ["gentamicine", "amikacine", "tobramycine", "streptomycine", "neomycine"], ["aminoside", "aminosides"]),
}


def norm(s: str) -> str:
    s = unicodedata.normalize("NFD", (s or "").lower())
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in s if unicodedata.category(c) != "Mn")).strip()


def family_of(dci: str) -> str | None:
    t = norm(dci)
    words = t.split()
    for key, (_, members, _) in FAMILIES.items():
        for m in members:
            nm = norm(m)
            if (nm in ("cef", "ceph") and any(w.startswith(nm) for w in words)) or (nm not in ("cef", "ceph") and nm in t):
                return key
    return None


def families_out() -> list[dict]:
    return [{"key": k, "label": v[0], "members": [norm(m) for m in v[1]], "allergy_terms": [norm(a) for a in v[2]]} for k, v in FAMILIES.items()]
