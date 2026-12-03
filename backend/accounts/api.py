from django.conf import settings
from django.contrib.auth import login, logout
from django.middleware.csrf import get_token
from ninja import Router, Schema
from ninja.errors import HttpError
from ninja.security import SessionAuth
from ninja.utils import check_csrf

from . import google
from .models import User


class Approved(SessionAuth):
    """Signed in and approved by an admin."""

    def authenticate(self, request, key):
        u = request.user
        return u if u.is_authenticated and u.approved else None


class AdminOnly(SessionAuth):
    def authenticate(self, request, key):
        u = request.user
        return u if u.is_authenticated and u.approved and u.is_staff else None


approved, admin_only = Approved(), AdminOnly()
auth = Router(tags=["auth"])
users = Router(tags=["users"], auth=admin_only)


def _csrf(request):
    if check_csrf(request):
        raise HttpError(403, "CSRF check failed; reload the page")


def _sign_in(request, email, name="", picture="", sub=""):
    _csrf(request)
    email = email.lower()
    user, created = User.objects.get_or_create(email=email, defaults={"username": email})
    if name:
        user.first_name, _, user.last_name = name.partition(" ")
    user.picture, user.google_sub = picture or user.picture, sub or user.google_sub
    if email in settings.ADMIN_EMAILS:             # admins come from the deployment
        user.is_staff, user.status = True, User.ACTIVE
    user.save()
    if user.status == User.DISABLED:
        raise HttpError(403, "This account is disabled")
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    return user.public()


@auth.get("/config", auth=None)
def config(request):
    get_token(request)                              # sets the CSRF cookie
    return {"google_client_id": settings.GOOGLE_CLIENT_ID, "dev_login": settings.DEV_LOGIN}


class GoogleIn(Schema):
    credential: str


@auth.post("/google", auth=None)
def google_sign_in(request, data: GoogleIn):
    try:
        c = google.verify(data.credential)
    except Exception as e:
        raise HttpError(401, f"Google sign-in failed: {e}")
    return _sign_in(request, c["email"], c.get("name", ""), c.get("picture", ""), c["sub"])


class DevIn(Schema):
    email: str


@auth.post("/dev", auth=None)
def dev_sign_in(request, data: DevIn):
    """Local development only (DEBUG=1 and DEV_LOGIN=1): sign in without Google."""
    if not settings.DEV_LOGIN:
        raise HttpError(404, "Not found")
    return _sign_in(request, data.email, data.email.split("@")[0])


@auth.get("/me", auth=None)
def me(request):
    if not request.user.is_authenticated:
        raise HttpError(401, "Not signed in")
    return request.user.public()


@auth.post("/logout", auth=None)
def sign_out(request):
    _csrf(request)
    logout(request)
    return {"ok": True}


@users.get("")
def list_users(request):
    return [u.public() for u in User.objects.order_by("status", "-date_joined")]


class UserIn(Schema):
    status: str | None = None
    is_admin: bool | None = None


@users.patch("/{uid}")
def change_user(request, uid: int, data: UserIn):
    u = User.objects.filter(id=uid).first()
    if not u:
        raise HttpError(404, "User not found")
    if u == request.user and (data.status not in (None, User.ACTIVE) or data.is_admin is False):
        raise HttpError(400, "You cannot remove your own access")
    if u.owner and (data.status not in (None, User.ACTIVE) or data.is_admin is False):
        raise HttpError(400, "This owner account is set during installation and cannot be changed here")
    if data.status:
        if data.status not in (User.PENDING, User.ACTIVE, User.DISABLED):
            raise HttpError(400, "Unknown status")
        u.status = data.status
    if data.is_admin is not None:
        u.is_staff = data.is_admin
    u.save()
    return u.public()
