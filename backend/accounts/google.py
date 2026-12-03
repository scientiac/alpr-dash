"""Verify a Google Sign-In ID token (the `credential` from Google Identity Services)."""

import jwt
from django.conf import settings

_jwks = jwt.PyJWKClient("https://www.googleapis.com/oauth2/v3/certs", cache_keys=True, lifespan=3600)


def verify(credential: str) -> dict:
    """The token's claims if it is a valid, verified-email token for our client ID."""
    if not settings.GOOGLE_CLIENT_ID:
        raise ValueError("Google sign-in is not configured (GOOGLE_CLIENT_ID)")
    key = _jwks.get_signing_key_from_jwt(credential)
    claims = jwt.decode(credential, key.key, algorithms=["RS256"], audience=settings.GOOGLE_CLIENT_ID,
                        issuer=["accounts.google.com", "https://accounts.google.com"], leeway=30)
    if not claims.get("email_verified"):
        raise ValueError("Google account email is not verified")
    return claims
