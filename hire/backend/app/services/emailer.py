"""Email delivery. SMTP when configured; otherwise logged to the dev outbox (and kept in memory for tests)."""
import logging
import smtplib
import threading
from email.message import EmailMessage

from ..config import get_settings

settings = get_settings()
log = logging.getLogger("hirespark.email")
OUTBOX: list[dict] = []  # dev/test inspection


def _send_smtp(msg: EmailMessage) -> None:
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as s:
            s.starttls()
            if settings.smtp_user:
                s.login(settings.smtp_user, settings.smtp_password or "")
            s.send_message(msg)
    except Exception as exc:  # never break a request because mail failed
        log.warning("email to %s failed: %s", msg["To"], exc)


def send_email(to: str, subject: str, body: str) -> None:
    OUTBOX.append({"to": to, "subject": subject, "body": body})
    del OUTBOX[:-200]
    if not settings.smtp_host:
        log.info("[dev outbox] to=%s subject=%s", to, subject)
        return
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = settings.email_from, to, subject
    msg.set_content(body)
    threading.Thread(target=_send_smtp, args=(msg,), daemon=True).start()
