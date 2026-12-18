
import os
import smtplib

from dotenv import load_dotenv
from email.message import EmailMessage

load_dotenv()


def send_verification_email(
    recipient_email: str,
    verification_code: str
):
    host = os.getenv("EMAIL_SMTP_HOST")
    port = int(os.getenv("EMAIL_SMTP_PORT", "587"))
    username = os.getenv("EMAIL_SMTP_USERNAME")
    password = os.getenv("EMAIL_SMTP_PASSWORD")
    sender = os.getenv("EMAIL_FROM")
    use_starttls = (
        os.getenv("EMAIL_SMTP_STARTTLS", "true").lower()
        == "true"
    )

    if not all([host, username, password, sender]):
        raise RuntimeError("SMTP settings are incomplete")

    message = EmailMessage()
    message["Subject"] = "Verify your TRUSTED HAND email"
    message["From"] = sender
    message["To"] = recipient_email

    message.set_content(f"""
Hello,

Thank you for registering with TRUSTED HAND.

Your email verification code is:

{verification_code}

This code expires in 10 minutes.

If you did not request this code, please ignore this email.

Regards,
TRUSTED HAND Team
Building Financial Trust, One Loan at a Time.
""")

    try:
        with smtplib.SMTP(host, port, timeout=20) as server:
            server.ehlo()

            if use_starttls:
                server.starttls()
                server.ehlo()

            server.login(username, password)
            server.send_message(message)

    except Exception as error:
        # Do not log SMTP passwords or verification codes.
        raise RuntimeError("Unable to send verification email") from error
