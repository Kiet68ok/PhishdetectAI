import logging

logger = logging.getLogger("phishdetect.email")


def send_verification_email(to_email: str, token: str) -> None:
    """Stub sender. Replace with real SMTP/SES/SendGrid call.

    Kept as a single function so swapping in a real provider later
    does not require touching any calling code.
    """
    # Local/demo exposes its activation action in the registration response.
    # Never place an account activation credential in application logs.
    logger.info("Verification delivery is not configured; use the local/demo activation action.")
