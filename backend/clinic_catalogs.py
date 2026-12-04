"""Catalogues initiaux d'une clinique (analyses, bilans, soins, médicaments). Copiés par clinique (clinic_id) à la création."""
import re
import unicodedata
import uuid

from database import db

TUBES = {"violet": "EDTA (bouchon violet)", "jaune": "Sec (bouchon jaune)", "bleu": "Citrate (bouchon bleu)",
         "gris": "Fluorure (bouchon gris)", "flacon": "Flacon stérile", "pot": "Pot à urines", "selles": "Pot à selles", "lame": "Lame / goutte épaisse"}

_L = [  # nom, famille, tube, mots-clés
    ("Numération formule sanguine (NFS)", "Hématologie", "violet", "nfs hemogramme globules anemie"),
    ("Vitesse de sédimentation (VS)", "Hématologie", "violet", "vs inflammation"),
    ("Groupe sanguin et rhésus", "Hématologie", "violet", "groupe rhesus transfusion"),
    ("Taux de réticulocytes", "Hématologie", "violet", "reticulocytes anemie"),
    ("Électrophorèse de l'hémoglobine", "Hématologie", "violet", "drepanocytose hemoglobine"),
    ("Test d'Emmel", "Hématologie", "violet", "drepanocytose falciformation"),
    ("Taux de prothrombine (TP, INR)", "Hématologie", "bleu", "tp inr coagulation avk"),
    ("Temps de céphaline activée (TCA)", "Hématologie", "bleu", "tca coagulation"),
    ("Fibrinogène", "Hématologie", "bleu", "coagulation"),
    ("D-dimères", "Hématologie", "bleu", "embolie thrombose"),
    ("Glycémie à jeun", "Biochimie", "gris", "glucose sucre diabete glycemie"),
    ("Glycémie postprandiale", "Biochimie", "gris", "glucose sucre diabete"),
    ("Hémoglobine glyquée (HbA1c)", "Biochimie", "violet", "hba1c diabete glycemie"),
    ("Hyperglycémie provoquée orale (HGPO)", "Biochimie", "gris", "diabete grossesse glucose"),
    ("Créatinine", "Biochimie", "jaune", "rein renal clairance"),
    ("Urée", "Biochimie", "jaune", "rein renal azote"),
    ("Ionogramme sanguin (Na, K, Cl)", "Biochimie", "jaune", "sodium potassium electrolytes"),
    ("Calcémie", "Biochimie", "jaune", "calcium"),
    ("Magnésémie", "Biochimie", "jaune", "magnesium"),
    ("Phosphorémie", "Biochimie", "jaune", "phosphore"),
    ("Acide urique", "Biochimie", "jaune", "goutte uricemie"),
    ("Transaminases (ASAT, ALAT)", "Biochimie", "jaune", "foie hepatique asat alat sgot sgpt"),
    ("Gamma GT", "Biochimie", "jaune", "foie hepatique ggt alcool"),
    ("Phosphatases alcalines", "Biochimie", "jaune", "foie os pal"),
    ("Bilirubine totale et conjuguée", "Biochimie", "jaune", "foie ictere jaunisse"),
    ("Protéines totales", "Biochimie", "jaune", "proteines"),
    ("Albumine", "Biochimie", "jaune", "nutrition foie"),
    ("Cholestérol total", "Biochimie", "jaune", "lipides cholesterol"),
    ("HDL et LDL cholestérol", "Biochimie", "jaune", "lipides cholesterol"),
    ("Triglycérides", "Biochimie", "jaune", "lipides"),
    ("Bilan lipidique complet", "Biochimie", "jaune", "cholesterol triglycerides"),
    ("CRP (protéine C réactive)", "Biochimie", "jaune", "crp inflammation infection"),
    ("Ferritine", "Biochimie", "jaune", "fer anemie"),
    ("Fer sérique", "Biochimie", "jaune", "fer anemie"),
    ("Lipase", "Biochimie", "jaune", "pancreas pancreatite"),
    ("Amylase", "Biochimie", "jaune", "pancreas"),
    ("Troponine", "Biochimie", "jaune", "coeur infarctus cardiaque"),
    ("CPK", "Biochimie", "jaune", "muscle cpk"),
    ("LDH", "Biochimie", "jaune", "ldh hemolyse"),
    ("TSH", "Hormonologie", "jaune", "thyroide tsh"),
    ("T4 libre", "Hormonologie", "jaune", "thyroide"),
    ("T3 libre", "Hormonologie", "jaune", "thyroide"),
    ("Bêta HCG", "Hormonologie", "jaune", "grossesse hcg test"),
    ("Prolactine", "Hormonologie", "jaune", "hormone"),
    ("FSH et LH", "Hormonologie", "jaune", "fertilite hormone"),
    ("Œstradiol", "Hormonologie", "jaune", "oestradiol hormone"),
    ("Progestérone", "Hormonologie", "jaune", "hormone"),
    ("Testostérone", "Hormonologie", "jaune", "hormone"),
    ("Cortisol", "Hormonologie", "jaune", "surrenale"),
    ("PSA total", "Hormonologie", "jaune", "prostate psa"),
    ("Sérologie VIH", "Sérologie", "jaune", "vih sida hiv"),
    ("Antigène HBs", "Sérologie", "jaune", "hepatite b hbs"),
    ("Anticorps anti-HCV", "Sérologie", "jaune", "hepatite c"),
    ("Sérologie syphilis (TPHA, VDRL)", "Sérologie", "jaune", "syphilis tpha vdrl bw"),
    ("Sérologie toxoplasmose", "Sérologie", "jaune", "toxoplasmose grossesse"),
    ("Sérologie rubéole", "Sérologie", "jaune", "rubeole grossesse"),
    ("Widal et Félix", "Sérologie", "jaune", "typhoide fievre widal"),
    ("ASLO", "Sérologie", "jaune", "streptocoque angine"),
    ("Facteur rhumatoïde", "Sérologie", "jaune", "rhumatisme polyarthrite"),
    ("Sérologie dengue", "Sérologie", "jaune", "dengue fievre"),
    ("Goutte épaisse", "Parasitologie", "lame", "paludisme palu plasmodium ge"),
    ("TDR paludisme", "Parasitologie", "violet", "paludisme palu test rapide"),
    ("Frottis sanguin", "Parasitologie", "lame", "paludisme palu"),
    ("Examen parasitologique des selles (KAOP)", "Parasitologie", "selles", "selles parasites vers amibes kaop"),
    ("Recherche de filaires", "Parasitologie", "violet", "filariose"),
    ("Recherche de schistosomes urinaires", "Parasitologie", "pot", "bilharziose"),
    ("Hémoculture", "Bactériologie", "flacon", "septicemie fievre bacteries"),
    ("ECBU", "Bactériologie", "pot", "urines infection cystite ecbu"),
    ("Coproculture", "Bactériologie", "selles", "diarrhee selles bacteries"),
    ("Prélèvement vaginal", "Bactériologie", "flacon", "pv vaginite pertes"),
    ("Prélèvement de gorge", "Bactériologie", "flacon", "angine gorge"),
    ("Recherche de BK (crachats)", "Bactériologie", "flacon", "tuberculose bk crachat"),
    ("GeneXpert tuberculose", "Bactériologie", "flacon", "tuberculose genexpert"),
    ("Bandelette urinaire", "Urines", "pot", "urines bu"),
    ("Protéinurie des 24 h", "Urines", "pot", "proteines rein grossesse"),
    ("Glycosurie", "Urines", "pot", "sucre urines diabete"),
    ("Microalbuminurie", "Urines", "pot", "rein diabete"),
    ("Test de grossesse urinaire", "Urines", "pot", "grossesse hcg"),
    ("Spermogramme", "Autres", "flacon", "fertilite sperme"),
    ("Ponction lombaire (LCR)", "Autres", "flacon", "meningite lcr"),
]
FREQUENT = ["Numération formule sanguine (NFS)", "Glycémie à jeun", "Goutte épaisse", "TDR paludisme", "Créatinine", "CRP (protéine C réactive)",
            "Transaminases (ASAT, ALAT)", "ECBU", "Widal et Félix", "Bêta HCG"]
PANELS = [
    ("Bilan rénal", ["Créatinine", "Urée", "Ionogramme sanguin (Na, K, Cl)", "Acide urique"]),
    ("Bilan hépatique", ["Transaminases (ASAT, ALAT)", "Gamma GT", "Phosphatases alcalines", "Bilirubine totale et conjuguée"]),
    ("Bilan diabète", ["Glycémie à jeun", "Hémoglobine glyquée (HbA1c)", "Créatinine", "Microalbuminurie"]),
    ("Bilan fièvre (paludisme)", ["Goutte épaisse", "TDR paludisme", "Numération formule sanguine (NFS)", "CRP (protéine C réactive)", "Widal et Félix"]),
    ("Bilan prénatal", ["Groupe sanguin et rhésus", "Numération formule sanguine (NFS)", "Sérologie VIH", "Antigène HBs",
                        "Sérologie syphilis (TPHA, VDRL)", "Sérologie toxoplasmose", "Sérologie rubéole", "Glycémie à jeun"]),
]
_C = [  # nom, produit, dose, voie, durée, horaires, mots-clés
    ("Injection intraveineuse", "", "", "IV", "1 jour", ["10:00"], "iv injection veine"),
    ("Injection intramusculaire", "", "", "IM", "1 jour", ["10:00"], "im injection fesse"),
    ("Injection sous-cutanée", "", "", "SC", "1 jour", ["10:00"], "sc injection"),
    ("Perfusion", "Sérum salé 0,9 %", "500 ml", "IV", "1 jour", ["10:00"], "perfusion soluté serum"),
    ("Perfusion de quinine", "Quinine", "", "IV", "3 jours", ["08:00", "16:00", "00:00"], "paludisme grave palu"),
    ("Artésunate injectable", "Artésunate", "2,4 mg/kg", "IV", "3 jours", ["08:00", "20:00"], "paludisme grave palu"),
    ("Nébulisation", "Salbutamol", "2,5 mg", "Inhalée", "1 jour", ["10:00", "16:00", "22:00"], "asthme aerosol nebulisation"),
    ("Oxygénothérapie", "Oxygène", "2 l/min", "Nasale", "1 jour", ["10:00"], "oxygene respiration"),
    ("Pansement simple", "", "", "Locale", "1 jour", ["10:00"], "plaie pansement"),
    ("Pansement de plaie infectée", "Povidone iodée", "", "Locale", "5 jours", ["10:00"], "plaie infection pansement"),
    ("Sutures (points)", "", "", "Locale", "1 jour", ["10:00"], "plaie suture points"),
    ("Ablation de fils", "", "", "Locale", "1 jour", ["10:00"], "fils suture"),
    ("Pose de sonde urinaire", "", "", "Urinaire", "1 jour", ["10:00"], "sonde urines"),
    ("Pose de voie veineuse", "", "", "IV", "1 jour", ["10:00"], "catheter veine"),
    ("Lavage d'oreille", "Eau tiède", "", "Auriculaire", "1 jour", ["10:00"], "oreille bouchon"),
    ("Prise de constantes", "", "", "", "1 jour", ["08:00", "14:00", "20:00"], "tension temperature constantes"),
    ("Glycémie capillaire", "", "", "Capillaire", "1 jour", ["07:00", "12:00", "19:00"], "diabete dextro glycemie"),
    ("Vaccination", "", "", "IM", "1 jour", ["10:00"], "vaccin"),
]
_D = [  # nom, forme, posologie, durée, quantité, mots-clés, pénicilline
    ("Paracétamol 1 g", "comprimé", "1 comprimé 3 fois par jour", "5 jours", "1 boîte", "fievre douleur antalgique", False),
    ("Paracétamol 500 mg", "comprimé", "1 à 2 comprimés 3 fois par jour", "5 jours", "1 boîte", "fievre douleur antalgique", False),
    ("Ibuprofène 400 mg", "comprimé", "1 comprimé 3 fois par jour", "5 jours", "1 boîte", "douleur anti-inflammatoire fievre", False),
    ("Amoxicilline 500 mg", "gélule", "2 gélules 3 fois par jour", "7 jours", "2 boîtes", "antibiotique infection angine", True),
    ("Amoxicilline et acide clavulanique 1 g", "comprimé", "1 comprimé 2 fois par jour", "7 jours", "1 boîte", "antibiotique augmentin infection", True),
    ("Pénicilline V (Oracilline)", "comprimé", "1 comprimé 3 fois par jour", "10 jours", "1 boîte", "antibiotique angine", True),
    ("Benzathine benzylpénicilline (Extencilline)", "injectable", "1 injection", "1 jour", "1 flacon", "antibiotique syphilis", True),
    ("Azithromycine 500 mg", "comprimé", "1 comprimé par jour", "3 jours", "1 boîte", "antibiotique infection", False),
    ("Ciprofloxacine 500 mg", "comprimé", "1 comprimé 2 fois par jour", "7 jours", "1 boîte", "antibiotique urines typhoide", False),
    ("Métronidazole 500 mg", "comprimé", "1 comprimé 3 fois par jour", "7 jours", "1 boîte", "antibiotique amibes diarrhee", False),
    ("Cotrimoxazole 960 mg", "comprimé", "1 comprimé 2 fois par jour", "5 jours", "1 boîte", "antibiotique bactrim", False),
    ("Artéméther et luméfantrine (Coartem)", "comprimé", "4 comprimés 2 fois par jour", "3 jours", "1 boîte", "paludisme palu antipaludique", False),
    ("Artésunate et amodiaquine", "comprimé", "2 comprimés par jour", "3 jours", "1 boîte", "paludisme palu antipaludique", False),
    ("Quinine 300 mg", "comprimé", "1 comprimé 3 fois par jour", "7 jours", "1 boîte", "paludisme palu", False),
    ("Oméprazole 20 mg", "gélule", "1 gélule par jour", "14 jours", "1 boîte", "estomac ulcere brulures", False),
    ("Sels de réhydratation orale (SRO)", "sachet", "1 sachet après chaque selle", "3 jours", "5 sachets", "diarrhee deshydratation", False),
    ("Fer et acide folique", "comprimé", "1 comprimé par jour", "30 jours", "1 boîte", "anemie grossesse fer", False),
    ("Salbutamol spray", "aérosol", "2 bouffées si gêne", "30 jours", "1 flacon", "asthme respiration", False),
    ("Amlodipine 5 mg", "comprimé", "1 comprimé par jour", "30 jours", "1 boîte", "tension hypertension", False),
    ("Metformine 500 mg", "comprimé", "1 comprimé 2 fois par jour", "30 jours", "1 boîte", "diabete glycemie", False),
]


def norm(s: str | None) -> str:
    s = unicodedata.normalize("NFKD", (s or "").replace("œ", "oe").replace("Œ", "Oe")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", s).strip()


def rank(item: dict, q: str) -> int | None:
    """0 début du nom, 1 début d'un mot, 2 mot-clé, 3 contenu ; None si absent."""
    n, k = norm(item["name"]), norm(item.get("keywords"))
    if n.startswith(q):
        return 0
    if re.search(r"(^|[\s(,'-])" + re.escape(q), n):
        return 1
    if any(w.startswith(q) for w in k.split()):
        return 2
    if q in n or q in k:
        return 3
    return None


def search(items: list[dict], q: str, limit: int = 12) -> list[dict]:
    q = norm(q)
    out = [(r, i) for i in items if (r := rank(i, q)) is not None]
    out.sort(key=lambda x: (x[0], not x[1].get("frequent"), len(x[1]["name"])))
    res = []
    for r, i in out[:limit]:
        n = norm(i["name"])
        pos = n.find(q) if r != 2 else -1
        res.append({**i, "rank": r, "match": [pos, pos + len(q)] if pos >= 0 else None})
    return res


async def ensure_catalogs(clinic_id: str) -> None:
    """Pré-remplissage une seule fois par clinique (tables modifiables à l'étape D)."""
    if await db.clinic_catalog.find_one({"clinic_id": clinic_id}, {"_id": 1}):
        return
    docs = [{"kind": "lab", "name": n, "family": f, "tube": t, "tube_label": TUBES[t], "keywords": k, "frequent": n in FREQUENT} for n, f, t, k in _L]
    docs += [{"kind": "panel", "name": n, "exams": e, "keywords": ""} for n, e in PANELS]
    docs += [{"kind": "care", "name": n, "product": p, "dose": d, "route": v, "duration": du, "times": h, "keywords": k} for n, p, d, v, du, h, k in _C]
    docs += [{"kind": "drug", "name": n, "form": f, "posology": p, "duration": du, "quantity": q, "keywords": k, "penicillin": pen}
             for n, f, p, du, q, k, pen in _D]
    await db.clinic_catalog.insert_many([{**d, "id": str(uuid.uuid4()), "clinic_id": clinic_id, "active": True} for d in docs])



# Fiche du laboratoire de la Clinique Atlantique : onglet (fiche) et paramètres (nom, unité, référence basse, haute).
_MG = "mg/dl"
ATLANTIQUE_SHEETS = {
    "TSH": ("TSH", [("TSH", "µUI/ml", "0,27", "4,20")]),
    "Glycémie à jeun": ("Biochimie", [("Glycémie à jeun", "g/L", "0,75", "1,20")]),
    "Transaminases (ASAT, ALAT)": ("Biochimie", [("GOT (ASAT)", "U/L", "", "50"), ("GPT (ALAT)", "U/L", "", "50")]),
    "Magnésémie": ("Biochimie", [("Magnésium", _MG, "1,60", "2,30")]),
    "Calcémie": ("Biochimie", [("Calcium", _MG, "8,60", "10,50")]),
    "Urée": ("Biochimie", [("Urée", _MG, "15", "45")]),
    "Créatinine": ("Biochimie", [("Créatinine", _MG, "0,5", "1,3")]),
    "Acide urique": ("Biochimie", [("Acide urique", _MG, "2,40", "7,70")]),
    "Ionogramme sanguin (Na, K, Cl)": ("Biochimie", [("Sodium", "mmol/L", "136", "150"), ("Potassium", "mmol/L", "3,4", "5,3"), ("Chlore", "mmol/L", "95", "115")]),
    "Cholestérol total": ("Biochimie", [("Cholestérol total", _MG, "99,79", "185,31")]),
    "HDL et LDL cholestérol": ("Biochimie", [("HDL cholestérol", _MG, "28", "76,30"), ("LDL cholestérol", _MG, "23,90", "150")]),
    "Triglycérides": ("Biochimie", [("Triglycérides", _MG, "35", "160")]),
    "Bilirubine totale et conjuguée": ("Biochimie", [("Bilirubine totale", "µmol/l", "", "18,81"), ("Bilirubine directe", "µmol/l", "", "4,27")]),
    # Mindray BC-10 : référence choisie selon l'âge et le sexe (nouveau-né 0-28 j, enfant 28 j-13 ans, homme et femme 14 ans et plus).
    "Numération formule sanguine (NFS)": ("Hémogramme", [(n, u, "", "", r) for n, u, r in (
        ("Leucocytes", "10³/L", (("4", "20"), ("4", "12"), ("4", "10"), ("4", "10"))),
        ("Lymphocytes (nombre)", "10³/L", (("0,4", "12"), ("0,8", "7,0"), ("0,8", "4,0"), ("0,8", "4,0"))),
        ("Monocytes (nombre)", "10³/L", (("0,1", "2,5"), ("0,1", "1,5"), ("0,1", "1,5"), ("0,1", "1,5"))),
        ("Granulocytes (nombre)", "10³/L", (("1,6", "16,0"), ("2,0", "8,0"), ("2,0", "7,0"), ("2,0", "7,0"))),
        ("Lymphocytes", "%", (("20", "40"),) * 4),
        ("Monocytes", "%", (("1", "10"),) * 4),
        ("Granulocytes", "%", (("50", "75"), ("50", "70"), ("50", "70"), ("50", "70"))),
        ("Hématies", "10¹²/L", (("3,5", "7,0"), ("3,5", "5,2"), ("4,5", "5,5"), ("3,5", "5,0"))),
        ("Hémoglobine", "g/dl", (("14", "20"), ("12", "16"), ("12", "16"), ("11", "15"))),
        ("Hématocrite", "%", (("38", "68"), ("35", "49"), ("40", "52"), ("37", "46"))),
        ("VGM", "fl", (("95", "125"), ("80", "100"), ("80", "95"), ("80", "95"))),
        ("TCMH", "pg", (("30", "42"), ("27", "34"), ("27", "34"), ("27", "34"))),
        ("CCMH", "g/dl", (("30", "34"), ("31", "36"), ("32", "36"), ("32", "36"))),
        ("Plaquettes", "10³/mm³", (("100", "300"),) * 4))]),
}
AGE_GROUPS = ("nn", "enfant", "homme", "femme")


def _param(x: tuple) -> dict:
    d = {"name": x[0], "unit": x[1], "ref_low": x[2], "ref_high": x[3]}
    if len(x) > 4:
        d["refs"] = {g: list(r) for g, r in zip(AGE_GROUPS, x[4])}
    return d


async def ensure_lab_refs(clinic_id: str) -> list[str]:
    """Ajoute fiche et références au catalogue, sans remplacer des valeurs saisies. Seules des références vides se complètent. Renvoie les écarts."""
    diffs = []
    for name, (sheet, params) in ATLANTIQUE_SHEETS.items():
        want = [_param(x) for x in params]
        doc = await db.clinic_catalog.find_one({"clinic_id": clinic_id, "kind": "lab", "name": name}, {"_id": 0, "name": 1, "params": 1, "sheet": 1})
        if not doc:
            continue
        empty = doc.get("params") is not None and all(not x.get("ref_low") and not x.get("ref_high") and not x.get("refs") for x in doc["params"])
        if doc.get("params") is None or (empty and doc["params"] != want):
            await db.clinic_catalog.update_one({"clinic_id": clinic_id, "kind": "lab", "name": name}, {"$set": {"sheet": doc.get("sheet") or sheet, "params": want}})
        elif doc["params"] != want:
            diffs.append(name)
    return diffs