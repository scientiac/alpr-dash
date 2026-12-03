from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


@admin.register(User)
class Admin(UserAdmin):
    list_display = ("email", "first_name", "last_name", "status", "is_staff", "last_login")
    list_filter = ("status", "is_staff")
    fieldsets = UserAdmin.fieldsets + (("Access", {"fields": ("status", "picture", "google_sub")}),)
