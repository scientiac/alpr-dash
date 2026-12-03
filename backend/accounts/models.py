from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """Signed in with Google. New users wait until an admin approves them;
    emails in ADMIN_EMAILS are admins (is_staff) and approved automatically."""

    PENDING, ACTIVE, DISABLED = "pending", "active", "disabled"
    email = models.EmailField(unique=True)
    status = models.CharField(max_length=10, default=PENDING,
                              choices=[(PENDING, "Pending"), (ACTIVE, "Active"), (DISABLED, "Disabled")])
    picture = models.URLField(blank=True, max_length=500)
    google_sub = models.CharField(max_length=64, blank=True, db_index=True)

    @property
    def approved(self):
        return self.is_active and self.status == self.ACTIVE

    @property
    def owner(self):
        """Admin set by the deployment (ADMIN_EMAILS); cannot be changed in the app."""
        from django.conf import settings
        return self.email.lower() in settings.ADMIN_EMAILS

    def public(self):
        return {"owner": self.owner, "id": self.id, "email": self.email, "name": self.get_full_name() or self.email,
                "picture": self.picture, "status": self.status, "is_admin": self.is_staff,
                "joined": self.date_joined, "last_login": self.last_login}
