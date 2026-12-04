"""Génère les 4 documents (Word/PowerPoint + PDF) à partir des captures de shots/. Usage : python build.py"""
import os, subprocess
from PIL import Image, ImageDraw, ImageFont
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from pptx import Presentation
from pptx.util import Inches, Pt as PPt
from pptx.dml.color import RGBColor as PRGB
from pptx.enum.shapes import MSO_SHAPE

R = "/app/docs-source"; SH = f"{R}/shots"; OUT = f"{R}/out/docs"; TMP = f"{R}/out/img"
os.makedirs(OUT, exist_ok=True); os.makedirs(TMP, exist_ok=True)
NAVY, BLUE, YEL, GREY = (11, 58, 92), (31, 95, 209), (242, 165, 22), (91, 107, 122)
M = (0.167, 0, 1, 1)
NOESSAI = (0.167, 0.12, 1, 1)


def logo(path, dark):
    f = ImageFont.truetype(f"{R}/fonts/Poppins-Bold.ttf", 120)
    im = Image.new("RGBA", (620, 180), (0, 0, 0, 0)); d = ImageDraw.Draw(im); wa = d.textlength("Doc", font=f)
    d.text((10, 10), "Doc", font=f, fill=(255, 255, 255) if dark else NAVY)
    d.text((10 + wa - 3, 10), "Soins", font=f, fill=(127, 166, 240) if dark else BLUE)
    im.crop(im.getbbox()).save(path)


logo(f"{TMP}/logo_dark.png", True); logo(f"{TMP}/logo_light.png", False)


def img(name, crop=None):
    im = Image.open(f"{SH}/{name}.png").convert("RGB")
    if crop:
        w, h = im.size; im = im.crop((int(crop[0] * w), int(crop[1] * h), int(crop[2] * w), int(crop[3] * h)))
    p = f"{TMP}/{name}_{'c' if crop else 'f'}.jpg"; im.save(p, quality=88)
    return p, im.size


CONSENT = ("Accord d'accès au dossier", [("sec_walkin_oral", None)], [
    "À la réservation en ligne, si le patient a déjà un dossier sur DocSoins et que vous n'y avez pas accès, une case lui demande son accord. Elle est cochée par défaut.",
    "S'il avait retiré l'accès, la case est décochée. Sans dossier, ou si vous avez déjà accès, il n'y a pas de case.",
    "Au cabinet, le secrétariat ou le médecin coche « Le patient a donné son accord oral ». Le nom, la date et l'heure sont enregistrés. Le code par e-mail reste possible.",
    "L'accès s'ouvre le jour du rendez-vous et reste valable tant que vous suivez le patient. Il n'est pas ouvert si le rendez-vous est annulé avant.",
    "Le bandeau jaune indique « Accès complet : accord donné lors de la prise de rendez-vous ». Sans accord, l'accès reste limité.",
    "Le patient voit chaque ouverture dans son historique, reçoit un e-mail et peut retirer l'accès à tout moment."])
CANCEL = ("Annulation d'un rendez-vous", [("sec_cancel_dialog", None), ("sec_today_after", M)], [
    "Le patient peut annuler à tout moment avant l'heure, depuis son espace ou le lien de l'e-mail de confirmation.",
    "Le médecin ou le secrétariat clique sur « Annuler » et choisit le motif : médecin absent, urgence, cabinet fermé ou autre.",
    "Le créneau est libéré tout de suite. L'autre partie est prévenue par e-mail. Quand le cabinet annule, le patient reçoit « Choisir un autre créneau ».",
    "Le rendez-vous reste visible, barré, avec le badge « Annulé » et son motif. Il ne compte pas dans la caisse.",
    "La fiche du patient indique, pour information, ses annulations tardives (moins de 2 h avant) et ses absences."])
DOCTOR = [
    ("Se connecter", [("login", None), ("m_login", None)], ["Ouvrez docsoins.com et cliquez sur « Connexion ».", "Saisissez votre e-mail et votre mot de passe.",
        "Cochez « Vérifiez que vous êtes humain », puis « Se connecter ».", "Si un code de vérification est demandé (double authentification), saisissez-le.",
        "Mot de passe oublié : cliquez sur « Mot de passe oublié ? » et suivez le lien reçu par e-mail."]),
    ("L'accueil « Aujourd'hui »", [("doc_today", M), ("m_doc_today", None)], ["Après connexion, vous arrivez sur « Aujourd'hui ».",
        "En haut : rendez-vous du jour, salle d'attente, encaissé et ordonnances à signer.", "« Patient suivant » : cliquez sur « Commencer la consultation » quand il est arrivé.",
        "La liste montre l'heure, le patient et l'état : Confirmé, Arrivé, Terminé, Annulé avec son motif."]),
    ("Agenda et rendez-vous", [("doc_agenda", M)], ["Cliquez sur « Agenda ».", "« Salle d'attente » liste les patients arrivés.",
        "« Rendez-vous à venir » : déplacer, annuler avec un motif, ou envoyer un rappel.", "« Rendez-vous passés » : ouvrir le dossier, modifier la consultation, envoyer les documents."]),
    CONSENT,
    ("Le dossier patient", [("c_dossier", M)], ["Ouvrez un rendez-vous ou cherchez le patient dans « Patients ».", "La carte du haut indique le nom, l'âge, le poids et les allergies.",
        "La consultation se fait en 8 étapes : Résumé, Constantes, Motif et notes, Diagnostic, Ordonnance, Contrôle, Compte rendu, Encaissement."]),
    ("La consultation", [("c_vitals", M), ("c_notes", M)], ["Constantes : tension, pouls, température, saturation, poids, taille. L'IMC est calculé seul.",
        "Motif et notes : écrivez le motif et vos notes.", "Diagnostic : écrivez le diagnostic retenu.", "Le brouillon est enregistré automatiquement, même sans réseau."]),
    ("L'ordonnance", [("v_rx_line", (0.2, 0.27, 0.7, 0.98)), ("c_rx_lines", M)], ["Tapez les premières lettres du médicament et choisissez-le.",
        "Choisissez les prises par jour, le moment et la durée.", "La quantité à délivrer est calculée (boîtes, flacons selon la forme). Vérifiez-la.",
        "Cliquez sur « Ajouter à l'ordonnance », puis « Valider et signer l'ordonnance ».", "Votre signature et votre n° d'Ordre doivent être enregistrés dans « Mon cabinet »."]),
    ("La dictée", [("dictation", M)], ["Le bouton « Dicter » est sous le motif, les notes et chaque ligne d'ordonnance.", "Autorisez le micro la première fois, puis parlez.",
        "Cliquez sur « Arrêter », relisez et corrigez. La dictée demande Internet."]),
    ("Le compte rendu", [("r_report_ok", M)], ["Le compte rendu est préparé à partir du motif, des notes, du diagnostic et de l'ordonnance.",
        "Complétez les zones en jaune « [À compléter] ».", "Cliquez sur « Je valide ce document ». Il reçoit un numéro CR et un code de vérification.",
        "« Modifier (nouvelle version) » pour corriger, « Imprimer / PDF » pour télécharger."]),
    ("L'encaissement", [("c_cash", M)], ["Étape 8 : le montant est déjà rempli.", "Saisissez le montant reçu : la monnaie à rendre s'affiche.",
        "Cliquez sur « Valider l'encaissement espèces », puis « Terminer la consultation »."]),
    ("Consultation terminée et version 2", [("edit_banner", M), ("versions", None)], ["Une consultation finie porte « Terminé à » avec l'heure.",
        "« Modifier la consultation » : un bandeau indique le passage à la version suivante.", "Terminez, choisissez la raison et confirmez.",
        "« Historique des versions » montre chaque version, sa date et sa raison."]),
    ("Envoi au patient", [("send_dialog", None), ("send_history", None)], ["Cliquez sur « Voir / Envoyer » ou « Envoyer au patient ».",
        "Cochez l'ordonnance, le compte rendu, le reçu. Seule la dernière version signée part.", "Canal : Espace patient, e-mail. WhatsApp et SMS restent grisés tant qu'ils ne sont pas activés.",
        "Le patient reçoit un lien sécurisé valable 7 jours, sans information médicale.", "L'historique des envois indique la date, le canal et l'ouverture par le patient."]),
    CANCEL,
    ("Caisse et clôture", [("doc_caisse", M), ("sec_close_confirm", None)], ["Cliquez sur « Caisse » : encaissé, attentes et total du jour.",
        "« Voir le reçu » ouvre le reçu d'un patient.", "« Journal de caisse » : saisissez les espèces comptées, puis « Clôturer la caisse » et « Confirmer la clôture ».",
        "Un paiement reçu après la clôture compte le lendemain. « Exporter » : PDF ou Excel."]),
    ("Messagerie", [("doc_messages", M)], ["Cliquez sur « Messages ».", "Utilisez les messages rapides : « Patient suivant », « Le patient est arrivé »…",
        "Aucune information médicale dans la messagerie."]),
    ("Mon cabinet", [("doc_cabinet", M), ("doc_cabinet_low", M)], ["Profil : photo, spécialités, n° d'Ordre, téléphone, ville et quartier, adresse, langues, présentation.",
        "Signature : dessinez ou importez-la.", "Horaires : jours, heures, durée des consultations.", "Tarifs : tarif de consultation et moyens de paiement.",
        "La fiche apparaît dans l'annuaire quand elle est complète et validée."]),
    ("Paiement de l'abonnement", [("doc_forfait", NOESSAI), ("pay_dialog", (0.3, 0.25, 0.7, 0.75))], ["« Mon cabinet », puis « Mon forfait ».",
        "Choisissez la formule et la durée, puis Orange Money ou MTN MoMo.", "Vérifiez le numéro +224 et le récapitulatif, puis « Payer » et validez sur votre téléphone."]),
    ("Installer DocSoins sur votre téléphone", [("m_ios_install", None)], ["Android : ouvrez docsoins.com dans Chrome, touchez « Installer l'application ».",
        "iPhone : ouvrez docsoins.com dans Safari, touchez « Partager », puis « Sur l'écran d'accueil ».", "Dans WhatsApp ou Facebook, ouvrez d'abord le lien dans Chrome ou Safari."]),
    ("Qui voit quoi (confidentialité)", [("sec_patients", M)], ["Le médecin voit le dossier complet des patients qu'il suit, avec leur accord.",
        "Le secrétariat voit les rendez-vous, l'identité, le téléphone, les paiements et les reçus, jamais le contenu médical.",
        "Le patient voit son dossier et gère les accès dans « Qui peut voir mon dossier ».", "Les données de santé sont chiffrées. Chaque ouverture de dossier est enregistrée."]),
]
FAQ = [("Je n'ai pas de réseau.", "Continuez : tout est enregistré sur l'appareil et envoyé au retour du réseau."),
       ("Je ne peux pas signer l'ordonnance.", "Ajoutez votre signature et votre n° d'Ordre dans « Mon cabinet »."),
       ("Ma fiche n'apparaît pas dans l'annuaire.", "Le bandeau de « Mon cabinet » liste ce qui manque."),
       ("Le patient a refusé l'accès à son dossier.", "Vous voyez son identité, le motif, ses allergies et ce que vous écrivez. Il peut donner son accord plus tard."),
       ("Je dois annuler mes consultations d'un jour.", "Annulez chaque rendez-vous avec le motif « Médecin absent ». Chaque patient reçoit un e-mail pour choisir un autre créneau.")]
SECRETARY = [
    ("Accueil du secrétariat", [("sec_today", M), ("m_sec_today", None)], ["Quatre indicateurs : rendez-vous, salle d'attente, encaissé, à encaisser.",
        "En dessous : salle d'attente, rendez-vous du jour, dernier message."]),
    ("Prise de rendez-vous", [("sec_booking", None)], ["Cliquez sur « Nouveau rendez-vous ».", "Cherchez le patient par son téléphone, ou créez-le.",
        "Choisissez le jour, le créneau et le motif.", "Si la case d'accord oral apparaît, cochez-la seulement si le patient a dit oui."]),
    ("Patient sans rendez-vous et accord oral", [("sec_walkin_oral", None)], ["Cliquez sur « Patient sans rendez-vous » et saisissez le téléphone.",
        "Patient connu : envoyez le code, ou cochez « Le patient a donné son accord oral » s'il est d'accord.", "Votre nom, la date et l'heure sont enregistrés."]),
    ("Arrivée et salle d'attente", [("sec_waiting", M)], ["Cliquez sur « Marquer arrivé ».", "Le patient passe dans la salle d'attente.", "« Prévenir le médecin » envoie un message."]),
    ("Encaissement et monnaie à rendre", [("sec_encaisser", None), ("sec_receipt", None)], ["Cliquez sur « Encaisser ».", "Touchez le montant reçu ou saisissez-le : la monnaie à rendre s'affiche.",
        "Cliquez sur « Confirmer et imprimer le reçu ». Le reçu s'affiche : imprimez-le ou envoyez-le."]),
    CANCEL,
    ("Caisse et clôture", [("sec_caisse", M), ("sec_close_confirm", None)], ["« Caisse » : paiements du jour, « Voir le reçu ».",
        "« Journal de caisse » : comptez les espèces, saisissez le montant, « Clôturer la caisse », « Confirmer la clôture »."]),
    ("Messagerie", [("sec_messages", M)], ["Écrivez au médecin ou utilisez un message rapide.", "Aucune information médicale dans les messages."]),
    ("Ce que le secrétariat ne voit pas", [("sec_patients", M)], ["Vous voyez l'identité, le téléphone, les rendez-vous, les paiements et les reçus.",
        "Vous ne voyez ni les notes, ni les diagnostics, ni les ordonnances, ni les comptes rendus.", "L'accord oral ouvre le dossier au médecin, jamais au secrétariat."]),
]


def build_docx():
    doc = Document(); st = doc.styles["Normal"]; st.font.name = "Poppins"; st.font.size = Pt(10.5)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "Poppins")
    s = doc.sections[0]; s.left_margin = s.right_margin = Cm(2); s.top_margin = Cm(2.8); s.bottom_margin = Cm(1.8); s.header_distance = Cm(1)
    s.header.paragraphs[0].add_run().add_picture(f"{TMP}/logo_light.png", height=Cm(0.7))
    fp = s.footer.paragraphs[0]; fp.text = "DocSoins · Guide médecin"; fp.runs[0].font.size = Pt(8)

    def h(t, size, color=NAVY, bold=True, after=6):
        p = doc.add_paragraph(); r = p.add_run(t); r.bold = bold; r.font.size = Pt(size); r.font.color.rgb = RGBColor(*color); p.paragraph_format.space_after = Pt(after)
    h("Guide médecin", 30, after=4); h("Mode d'emploi pas à pas de l'espace médecin", 14, BLUE, False, 18); h("Sommaire", 14)
    for i, (t, _, _) in enumerate(DOCTOR, 1):
        doc.add_paragraph(f"{i}. {t}")
    doc.add_paragraph(f"{len(DOCTOR) + 1}. Questions fréquentes")
    r = doc.add_paragraph().add_run("Les captures utilisent des patients fictifs."); r.italic = True; r.font.size = Pt(9)
    for i, (t, caps, steps) in enumerate(DOCTOR, 1):
        doc.add_page_break(); h(f"{i}. {t}", 18)
        for name, crop in caps:
            p, (w, hh) = img(name, crop)
            para = doc.add_paragraph(); para.alignment = WD_ALIGN_PARAGRAPH.CENTER
            para.add_run().add_picture(p, width=Cm(5) if w < hh else (Cm(15) if len(caps) == 1 else Cm(11.5)))
        for k, x in enumerate(steps, 1):
            p = doc.add_paragraph(); r = p.add_run(f"{k}.  "); r.bold = True; r.font.color.rgb = RGBColor(*BLUE); p.add_run(x); p.paragraph_format.space_after = Pt(3)
    doc.add_page_break(); h(f"{len(DOCTOR) + 1}. Questions fréquentes", 18)
    for q, a in FAQ:
        r = doc.add_paragraph().add_run(q); r.bold = True; r.font.color.rgb = RGBColor(*NAVY); doc.add_paragraph(a)
    doc.save(f"{OUT}/DocSoins_Guide_Medecin.docx")


W, H = Inches(13.333), Inches(7.5)


def rect(s, x, y, w, h, c):
    sh = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, x, y, w, h); sh.fill.solid(); sh.fill.fore_color.rgb = PRGB(*c); sh.line.fill.background()


def text(s, x, y, w, h, t, size=18, color=NAVY, bold=False):
    tf = s.shapes.add_textbox(x, y, w, h).text_frame; tf.word_wrap = True
    for i, line in enumerate(t if isinstance(t, list) else [t]):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph(); r = p.add_run(); r.text = line
        r.font.size = PPt(size); r.font.bold = bold; r.font.color.rgb = PRGB(*color); r.font.name = "Poppins"; p.space_after = PPt(6)


def base(prs, title, dark=False):
    s = prs.slides.add_slide(prs.slide_layouts[6]); rect(s, 0, 0, W, H, NAVY if dark else (247, 249, 252)); rect(s, 0, 0, W, Inches(0.08), YEL)
    s.shapes.add_picture(f"{TMP}/logo_{'dark' if dark else 'light'}.png", Inches(0.5), Inches(0.35), height=Inches(0.4))
    if title:
        text(s, Inches(0.5), Inches(0.9), Inches(12.3), Inches(0.9), title, 30, (255, 255, 255) if dark else NAVY, True)
    return s


def pic(s, name, crop, x, y, mw, mh):
    p, (w, h) = img(name, crop); r = min(mw / w, mh / h); s.shapes.add_picture(p, x + (mw - int(w * r)) // 2, y, int(w * r), int(h * r))


def task(prs, n, t, caps, steps):
    s = base(prs, f"{n}. {t}")
    if len(caps) == 1:
        pic(s, *caps[0], Inches(0.5), Inches(1.9), Inches(8.1), Inches(5.2))
    else:
        w2, h2 = Image.open(f"{SH}/{caps[1][0]}.png").size
        if w2 < h2:
            pic(s, *caps[0], Inches(0.5), Inches(1.9), Inches(6.2), Inches(5.2)); pic(s, *caps[1], Inches(6.85), Inches(1.9), Inches(1.75), Inches(5.2))
        else:
            pic(s, *caps[0], Inches(0.5), Inches(1.9), Inches(8.1), Inches(2.5)); pic(s, *caps[1], Inches(0.5), Inches(4.55), Inches(8.1), Inches(2.5))
    rect(s, Inches(8.85), Inches(1.9), Inches(4.0), Inches(5.2), (255, 255, 255)); rect(s, Inches(8.85), Inches(1.9), Inches(0.08), Inches(5.2), BLUE)
    text(s, Inches(9.1), Inches(2.0), Inches(3.6), Inches(5.0), [f"{k}. {x}" for k, x in enumerate(steps[:6], 1)], 12)


def new():
    p = Presentation(); p.slide_width, p.slide_height = W, H; return p


def training(fname, title, sub, items):
    prs = new(); s = base(prs, None, True)
    text(s, Inches(0.8), Inches(2.4), Inches(11), Inches(1.2), title, 44, (255, 255, 255), True)
    text(s, Inches(0.8), Inches(3.6), Inches(11), Inches(1), sub, 20, (214, 226, 245))
    text(s, Inches(0.8), Inches(6.5), Inches(11), Inches(0.5), "Captures réelles de l'application, avec des patients fictifs.", 12, (214, 226, 245))
    for i, it in enumerate(items, 1):
        task(prs, i, *it)
    prs.save(f"{OUT}/{fname}")


def sales():
    prs = new(); s = base(prs, None, True)
    text(s, Inches(0.8), Inches(2.0), Inches(11.5), Inches(1.5), "Votre cabinet, simplement organisé", 40, (255, 255, 255), True)
    text(s, Inches(0.8), Inches(4.0), Inches(11), Inches(1.2), ["Rendez-vous en ligne, dossier patient, ordonnances signées et caisse, au même endroit.", "Pour les médecins en Guinée."], 20, (214, 226, 245))
    s = base(prs, "Ce que vous vivez aujourd'hui")
    for i, (a, b) in enumerate([("Salle d'attente pleine", "Les patients attendent sans savoir quand ils passeront."), ("Agenda papier", "Rendez-vous oubliés, doublons, appels toute la journée."),
                                ("Ordonnances illisibles", "Quantités imprécises, pas de copie pour le patient."), ("Caisse difficile à suivre", "Monnaie à rendre, écarts en fin de journée.")]):
        x, y = Inches(0.5 + (i % 2) * 6.25), Inches(2.0 + (i // 2) * 2.5)
        rect(s, x, y, Inches(6.0), Inches(2.2), (255, 255, 255)); rect(s, x, y, Inches(0.1), Inches(2.2), YEL)
        text(s, x + Inches(0.35), y + Inches(0.3), Inches(5.4), Inches(0.6), a, 20, NAVY, True); text(s, x + Inches(0.35), y + Inches(1.0), Inches(5.4), Inches(1.1), b, 15, GREY)
    s = base(prs, "Ce que DocSoins vous apporte")
    text(s, Inches(0.7), Inches(2.0), Inches(12), Inches(5), [f"•  {g}" for g in ["Vos patients vous trouvent dans l'annuaire et réservent en ligne.",
        "Une consultation guidée en 8 étapes, du résumé à l'encaissement.", "Des ordonnances signées, avec la quantité à délivrer, envoyées au patient.",
        "Une caisse claire : monnaie à rendre, reçus, clôture, export PDF et Excel.", "Annulations simples : créneau libéré, patient prévenu.", "Fonctionne avec un réseau faible."]], 20)
    for t, n, c in [("Votre journée en un coup d'œil", "doc_today", M), ("Une ordonnance claire et signée", "v_rx_line", (0.2, 0.27, 0.7, 0.98)),
                    ("Envoi sécurisé au patient", "send_dialog", None), ("La caisse et la clôture", "doc_caisse", M)]:
        s = base(prs, t); pic(s, n, c, Inches(0.8), Inches(1.9), Inches(11.7), Inches(5.3))
    s = base(prs, "Aussi sur téléphone")
    for k, n in enumerate(["m_doc_today", "m_doc_caisse", "m_sec_today", "m_ios_install"]):
        pic(s, n, None, Inches(0.7 + k * 3.1), Inches(1.9), Inches(2.8), Inches(5.3))
    s = base(prs, "Vos données sont protégées")
    text(s, Inches(0.7), Inches(2.0), Inches(12), Inches(5), [f"•  {g}" for g in ["Données de santé chiffrées. Double authentification pour les médecins.",
        "Le dossier complet s'ouvre seulement avec l'accord du patient : à la réservation, à l'accueil ou par code.", "Le secrétariat ne voit aucun contenu médical.",
        "Chaque ouverture de dossier est enregistrée et visible par le patient.", "Documents envoyés par lien sécurisé valable 7 jours.", "Chaque ordonnance porte un code de vérification."]], 19)
    s = base(prs, "Les formules")
    for i, (n, p, d) in enumerate([("Praticien Indépendant", "100 000 GNF", "Pour un praticien seul. Secrétariat en option : 50 000 GNF."),
                                   ("Cabinet & Spécialiste", "250 000 GNF", "Pour un cabinet avec secrétariat (2 comptes inclus)."),
                                   ("Clinique & Centre Médical", "600 000 GNF", "Jusqu'à 10 praticiens, 10 comptes secrétariat.")]):
        x = Inches(0.5 + i * 4.15); rect(s, x, Inches(2.0), Inches(3.95), Inches(4.4), (255, 255, 255)); rect(s, x, Inches(2.0), Inches(3.95), Inches(0.1), BLUE if i == 1 else NAVY)
        text(s, x + Inches(0.3), Inches(2.3), Inches(3.4), Inches(0.8), n, 18, NAVY, True); text(s, x + Inches(0.3), Inches(3.1), Inches(3.4), Inches(0.8), [p, "par mois"], 26, BLUE, True)
        text(s, x + Inches(0.3), Inches(4.5), Inches(3.4), Inches(1.8), d, 13, GREY)
    text(s, Inches(0.5), Inches(6.6), Inches(12.3), Inches(0.6), "7 jours d'essai. Paiement par Orange Money ou MTN MoMo.", 13, NAVY)
    s = base(prs, "Comment s'inscrire", True)
    text(s, Inches(0.8), Inches(2.0), Inches(11.5), Inches(4.5), [f"{k}.  {x}" for k, x in enumerate(["Sur docsoins.com, cliquez sur « Inscription professionnelle ».",
        "Renseignez nom, spécialité, n° d'Ordre, ville, quartier et adresse.", "Votre compte est vérifié. Vous recevez un e-mail de bienvenue.",
        "Complétez « Mon cabinet » : photo, téléphone, tarif, horaires, signature.", "Votre fiche apparaît dans l'annuaire."], 1)], 20, (255, 255, 255))
    text(s, Inches(0.8), Inches(6.4), Inches(11.5), Inches(0.6), "docsoins.com", 24, YEL, True)
    prs.save(f"{OUT}/DocSoins_Presentation_Commerciale.pptx")


build_docx(); sales()
training("DocSoins_Formation_Medecins.pptx", "Formation médecins", "Une journée de travail, étape par étape", DOCTOR)
training("DocSoins_Formation_Secretariat.pptx", "Formation secrétariat", "Accueil, rendez-vous, annulation, caisse et messagerie", SECRETARY)
for f in os.listdir(OUT):
    if f.endswith(".pptx"):
        subprocess.run(["soffice", "--headless", "--convert-to", "pdf", "--outdir", OUT, f"{OUT}/{f}"], capture_output=True, timeout=200)
import dxpdf  # noqa: E402
dxpdf.convert_file(f"{OUT}/DocSoins_Guide_Medecin.docx", f"{OUT}/DocSoins_Guide_Medecin.pdf")
print(sorted(os.listdir(OUT)))
