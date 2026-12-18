import smtplib
import ssl
from email.message import EmailMessage

from .config import settings


def send_verification_code(recipient: str, code: str) -> None:
    if not settings.email_smtp_host:
        if settings.demo_mode:
            return
        raise RuntimeError("Email SMTP is not configured.")

    message = EmailMessage()
    message["Subject"] = "Verify your Trusted Hand email"
    message["From"] = settings.email_from
    message["To"] = recipient
    message.set_content(
        f"Your Trusted Hand email verification code is {code}. "
        "It expires in 10 minutes. If you did not request this, ignore this email."
    )

    with smtplib.SMTP(settings.email_smtp_host, settings.email_smtp_port, timeout=10) as smtp:
        if settings.email_smtp_starttls:
            smtp.starttls(context=ssl.create_default_context())
        if settings.email_smtp_username:
            smtp.login(settings.email_smtp_username, settings.email_smtp_password or "")
        smtp.send_message(message)
