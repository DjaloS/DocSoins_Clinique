"""Assistant IA de compte rendu : modèles, données minimales envoyées au modèle, génération en brouillon."""
import json
import os
import re
import uuid

from dotenv import load_dotenv

load_dotenv()

MODEL = ("anthropic", "claude-sonnet-5-5")
TODO = "[À compléter]"
LABELS = {"compte_rendu": "Compte rendu de consultation", "resume_patient": "Résumé pour le patient",
          "lettre_orientation": "Lettre d'orientation", "certificat": "Certificat médical", "rapport_suivi": "Rapport de suivi"}
SECTIONS = {
    "compte_rendu": ["Motif", "Anamnèse", "Examen clinique", "Diagnostic retenu", "Conduite à tenir", "Traitement", "Prochain rendez-vous"],
    "resume_patient": ["Pourquoi vous êtes venu", "Ce que le médecin a trouvé", "Votre traitement", "Ce que vous devez faire", "Prochain rendez-vous"],
    "lettre_orientation": ["Destinataire", "Motif de l'orientation", "Histoire de la maladie", "Examen clinique", "Diagnostic retenu",
                           "Traitement en cours", "Question posée au confrère"],
    "certificat": ["Objet du certificat", "Constatations", "Conclusion"],
    "rapport_suivi": ["Contexte", "Évolution", "Examen clinique", "Diagnostic retenu", "Traitement", "Suite à donner"],
}
SPECIALTY_EXTRA = {"pédiatr": {"compte_rendu": ["Poids et croissance"]},
                   "gynécolog": {"compte_rendu": ["Grossesse / terme"]}}

SYSTEM = (
    "Tu es un assistant de rédaction pour un médecin en Guinée. Tu rédiges en français un BROUILLON que le médecin relira.\n"
    "Règles absolues :\n"
    f"1. Utilise UNIQUEMENT les informations fournies. Si une information manque pour une section, écris exactement « {TODO} ».\n"
    "2. N'invente jamais un diagnostic, un examen, un résultat, une constante, un antécédent ni un traitement.\n"
    "3. Ne propose, ne conseille et n'ajoute jamais aucun médicament, dose ou traitement : tu recopies seulement ceux écrits "
    "dans les notes du médecin ou dans l'ordonnance fournie.\n"
    "4. Le diagnostic retenu est celui écrit par le médecin ; sinon « " + TODO + " ».\n"
    "5. N'ajoute aucun conseil médical qui ne figure pas dans les notes.\n"
    "6. Style professionnel et concis ; pour le résumé patient, phrases courtes et mots simples.\n"
    "Réponds uniquement par un JSON : {\"sections\": [{\"title\": \"...\", \"content\": \"...\"}]} avec exactement les titres demandés, dans l'ordre."
)


def sections_for(kind: str, specialty: str | None, custom: dict | None) -> list[str]:
    if custom and custom.get("sections"):
        return custom["sections"]
    extra = next((v.get(kind, []) for k, v in SPECIALTY_EXTRA.items() if k in (specialty or "").lower()), [])
    return SECTIONS[kind] + extra


def scrub(text: str, name: str | None, phone: str | None) -> str:
    """Retire nom et téléphone du patient avant tout envoi au modèle."""
    out = text or ""
    for part in [p for p in re.split(r"\s+", name or "") if len(p) >= 3]:
        out = re.sub(rf"\b{re.escape(part)}\b", "[patient]", out, flags=re.I)
    digits = re.sub(r"\D", "", phone or "")[-8:]
    if digits:
        out = re.sub(r"\D*".join(digits), "[tél]", out)
    return re.sub(r"\+?\d[\d .-]{7,}\d", "[tél]", out)


async def llm(system: str, prompt: str) -> str:
    from emergentintegrations.llm.chat import LlmChat, UserMessage, TextDelta, StreamDone
    chat = LlmChat(api_key=os.environ["EMERGENT_LLM_KEY"], session_id=f"guidoc-{uuid.uuid4()}", system_message=system).with_model(*MODEL)
    out = []
    async for ev in chat.stream_message(UserMessage(text=prompt)):
        if isinstance(ev, TextDelta):
            out.append(ev.content)
        elif isinstance(ev, StreamDone):
            break
    return "".join(out)


def parse_json(raw: str) -> dict:
    m = re.search(r"\{.*\}", raw or "", re.S)
    return json.loads(m.group(0)) if m else {}


def normalize(titles: list[str], data: dict) -> list[dict]:
    got = {(s.get("title") or "").strip().lower(): (s.get("content") or "").strip() for s in data.get("sections", []) if isinstance(s, dict)}
    return [{"title": t, "content": got.get(t.lower()) or TODO} for t in titles]


async def draft(kind: str, titles: list[str], context: str, instructions: str = "") -> list[dict]:
    prompt = (f"Document : {LABELS[kind]}.\nSections demandées : {json.dumps(titles, ensure_ascii=False)}\n"
              + (f"Consignes du médecin pour ce modèle : {instructions}\n" if instructions else "")
              + f"\nDonnées de la consultation :\n{context}")
    return normalize(titles, parse_json(await llm(SYSTEM, prompt)))


FOLLOWUP_SYSTEM = ("Tu lis des notes de consultation. Repère seulement une mention explicite de délai de revoir le patient "
                   "(ex. « revoir à 72 h », « contrôle dans 1 mois »). N'invente rien. Réponds uniquement par un JSON "
                   "{\"days\": nombre de jours ou null, \"quote\": \"extrait exact\" ou null}.")


async def followup(notes: str) -> dict:
    data = parse_json(await llm(FOLLOWUP_SYSTEM, notes))
    days = data.get("days")
    ok = isinstance(days, (int, float)) and 0 < days <= 400 and data.get("quote") and str(data["quote"]).lower() in notes.lower()
    return {"days": int(days), "quote": data["quote"]} if ok else {"days": None, "quote": None}
