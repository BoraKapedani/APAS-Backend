import smtplib
from email.message import EmailMessage

from app.core.config import settings


def send_activation_email(recipient: str, full_name: str, activation_url: str) -> None:
    """Send an account activation link. Never log tokens or message contents."""
    message = EmailMessage()
    message["Subject"] = "Activate your APAS account"
    message["From"] = settings.SMTP_FROM_EMAIL
    message["To"] = recipient
    message.set_content(
        f"Hello {full_name},\n\n"
        "Your APAS account has been created. Use the secure link below to activate it "
        f"and choose your password. The link expires in {settings.ACCOUNT_ACTIVATION_EXPIRE_HOURS} hours "
        "and can only be used once.\n\n"
        f"{activation_url}\n\n"
        "If you did not expect this invitation, please contact your institution's administrator.\n"
    )
    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=20) as smtp:
        smtp.ehlo()
        if settings.SMTP_USE_STARTTLS:
            smtp.starttls()
            smtp.ehlo()
        smtp.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
        smtp.send_message(message)
