from django.contrib import admin
from django.urls import path
from ninja import NinjaAPI

from accounts.api import auth, users
from traffic.api import router

api = NinjaAPI(title="Number Plate Recognition API", version="1.0",
               docs_url="/docs", urls_namespace="api")
api.add_router("/auth", auth)
api.add_router("/users", users)
api.add_router("", router)


@api.get("/health", auth=None, tags=["system"])
def health(request):
    return {"ok": True}


urlpatterns = [path("api/", api.urls), path("django-admin/", admin.site.urls)]
