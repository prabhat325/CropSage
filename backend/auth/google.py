
from google.oauth2 import id_token
from google.auth.transport import requests

from backend.config import settings


def verify_google_token(token: str) -> dict:
    """
    Verify the Google ID token and return the verified user's details.
    """

    if not settings.GOOGLE_CLIENT_ID:
        raise ValueError("Google Client ID is not configured")

    if not token:
        raise ValueError("Google ID token is missing")

    try:
        user_info = id_token.verify_oauth2_token(
            token,
            requests.Request(),
            settings.GOOGLE_CLIENT_ID
        )

        if user_info.get("iss") not in [
            "accounts.google.com",
            "https://accounts.google.com"
        ]:
            raise ValueError("Invalid token issuer")

        if not user_info.get("email_verified"):
            raise ValueError("Google email is not verified")

        return {
            "google_id": user_info["sub"],
            "email": user_info["email"],
            "full_name": user_info.get("name"),
            "profile_picture": user_info.get("picture")
        }

    except ValueError:
        raise

    except Exception as error:
        raise ValueError("Invalid or expired Google token") from error
