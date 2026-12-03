from django.apps import AppConfig


class TrafficConfig(AppConfig):
    name = "traffic"

    def ready(self):
        from django.db.models.signals import post_migrate
        from .services import ensure_default_profile
        post_migrate.connect(ensure_default_profile, sender=self)
