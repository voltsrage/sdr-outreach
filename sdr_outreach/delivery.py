"""Email delivery: protocol and SendGrid implementation."""

from typing import Optional, Protocol

import sendgrid
from sendgrid.helpers.mail import Content, Email, Mail, To

from sdr_outreach import config


class EmailClient(Protocol):
    """Protocol for sending email; implement to plug in any provider."""

    def send(
        self,
        to: str,
        subject: str,
        body: str,
        html_body: Optional[str] = None,
    ) -> bool:
        """Send an email to the given address; return True on success."""
        ...


class SendGridEmailClient:
    """
    Send email via SendGrid.

    Uses SENDGRID_API_KEY and SENDER_EMAIL from config (or constructor).
    Returns success/failure; does not raise.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        sender_email: Optional[str] = None,
    ) -> None:
        self.api_key = api_key or config.SENDGRID_API_KEY
        self.sender_email = sender_email or config.SENDER_EMAIL

    def send(
        self,
        to: str,
        subject: str,
        body: str,
        html_body: Optional[str] = None,
    ) -> bool:
        """
        Send the email via SendGrid; return True if sent (e.g. 202), else False.

        Catches errors and returns False so callers get a result, not traceback.
        """
        if not self.api_key or not self.sender_email:
            return False
        try:
            sg = sendgrid.SendGridAPIClient(api_key=self.api_key)
            from_email = Email(self.sender_email)
            to_email = To(to)
            content = (
                Content("text/html", html_body)
                if html_body
                else Content("text/plain", body)
            )
            mail = Mail(from_email, to_email, subject, content).get()
            response = sg.client.mail.send.post(request_body=mail)
            return response.status_code in (200, 202)
        except (OSError, ValueError, KeyError, TypeError):
            return False
