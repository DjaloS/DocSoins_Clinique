"""Service de notification unifié : délègue à mailer.deliver (application + e-mail)."""
from mailer import deliver


async def notify_user(user: dict, body: str, *, subject: str, tpl: str | None = None, variables: list[str] | None = None,
                      kind: str = "info", link: str | None = None, relance: bool = False) -> dict:
    status = await deliver(user, kind, subject, [body], link=link, relance=relance)
    return {"channel": "EMAIL", "phone": status, "email": status == "sent"}
