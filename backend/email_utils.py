"""E-mail de réinitialisation de mot de passe (Brevo, expéditeur docsoins.com)."""
import os


async def send_password_reset_email(to_email: str, token: str) -> bool:
    from mailer import deliver
    base = os.environ["FRONTEND_URL"].rstrip("/")
    lines = ["Nous avons reçu une demande de réinitialisation de votre mot de passe DocSoins.",
             "Ce lien expire dans 1 heure et ne sert qu'une seule fois.",
             "Si vous n'êtes pas à l'origine de cette demande, ignorez cet e-mail.",
             "Nous ne vous demanderons jamais votre mot de passe par e-mail."]
    return await deliver(None, "password_reset", "Réinitialisation de votre mot de passe", lines,
                         link=f"{base}/reset-password?token={token}", link_label="Réinitialiser mon mot de passe",
                         email=to_email, in_app=False) == "sent"
