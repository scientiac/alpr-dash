from django.contrib import admin

from .models import Camera, Job, ModelProfile, Record, WatchEntry

admin.site.register(ModelProfile, list_display=("name", "plate_detector", "ocr", "vehicle_detector", "is_default"))
admin.site.register(Camera, list_display=("name", "url", "enabled", "profile"))
admin.site.register(Job, list_display=("id", "kind", "name", "status", "progress", "created"), list_filter=("status", "kind"))
admin.site.register(Record, list_display=("time", "plate", "vehicle_type", "status", "source"),
                    list_filter=("status", "vehicle_type"), search_fields=("plate",))
admin.site.register(WatchEntry, list_display=("plate", "kind", "note"))
