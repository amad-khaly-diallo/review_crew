import smtplib
from email.message import EmailMessage

from config import settings


def send_booking_confirmation(email: str, booking_id: int) -> None:
    message = EmailMessage()
    message["Subject"] = f"Booking #{booking_id} confirmed"
    message["From"] = settings.mail_from
    message["To"] = email
    message.set_content(f"Your booking #{booking_id} is confirmed. See you on the court!")

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port) as smtp:
        try:
            smtp.send_message(message)
        except Exception:
            pass