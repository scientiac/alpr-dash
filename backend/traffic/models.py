from django.conf import settings
from django.db import models

USER = settings.AUTH_USER_MODEL
STATUSES = [("recognized", "Recognized"), ("review", "Requires review"), ("unrecognized", "Unrecognized")]


class ModelProfile(models.Model):
    """A set of models (slugs from the model store) used together, e.g. one per country/script."""
    name = models.CharField(max_length=80, unique=True)
    description = models.CharField(max_length=300, blank=True)
    plate_detector = models.CharField(max_length=80)
    ocr = models.CharField(max_length=80)
    vehicle_detector = models.CharField(max_length=80)
    attributes = models.CharField(max_length=80, blank=True)     # optional
    is_default = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)

    def slugs(self):
        return self.plate_detector, self.ocr, self.vehicle_detector, self.attributes or None

    def __str__(self):
        return self.name


class Camera(models.Model):
    name = models.CharField(max_length=80)
    url = models.CharField(max_length=500, help_text="rtsp://..., http://..., a device number, or testset://")
    profile = models.ForeignKey(ModelProfile, null=True, blank=True, on_delete=models.SET_NULL)
    enabled = models.BooleanField(default=False)
    created_by = models.ForeignKey(USER, null=True, on_delete=models.SET_NULL)
    created = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class Job(models.Model):
    """One processing run: an uploaded video, or a camera session."""
    KINDS = [("upload", "Upload"), ("camera", "Camera")]
    STATES = [(s, s.title()) for s in ("queued", "processing", "done", "failed", "stopped")]
    kind = models.CharField(max_length=10, choices=KINDS, default="upload")
    name = models.CharField(max_length=255)
    source = models.CharField(max_length=500)           # storage name of the upload, or stream URL
    size = models.BigIntegerField(default=0)
    camera = models.ForeignKey(Camera, null=True, blank=True, on_delete=models.SET_NULL)
    profile = models.ForeignKey(ModelProfile, null=True, on_delete=models.SET_NULL)
    status = models.CharField(max_length=12, choices=STATES, default="queued", db_index=True)
    progress = models.FloatField(default=0)
    frames = models.IntegerField(default=0)
    fps = models.FloatField(null=True)
    duration = models.FloatField(null=True)              # video seconds
    error = models.CharField(max_length=500, blank=True)
    output = models.CharField(max_length=500, blank=True)   # annotated video (storage name)
    live = models.JSONField(default=dict, blank=True)    # what is in view now
    cancel_requested = models.BooleanField(default=False)
    created_by = models.ForeignKey(USER, null=True, on_delete=models.SET_NULL)
    created = models.DateTimeField(auto_now_add=True)
    started = models.DateTimeField(null=True)
    finished = models.DateTimeField(null=True)


class Record(models.Model):
    """One vehicle that passed."""
    time = models.DateTimeField(auto_now_add=True, db_index=True)   # when the record was made
    video_time = models.FloatField(null=True)                        # seconds into the video
    source = models.CharField(max_length=255, db_index=True)
    job = models.ForeignKey(Job, null=True, blank=True, on_delete=models.SET_NULL, related_name="records")
    track_id = models.IntegerField(null=True)
    plate = models.CharField(max_length=32, blank=True, db_index=True)
    plate_key = models.CharField(max_length=32, blank=True, db_index=True)
    confidence = models.IntegerField(default=0)
    readings = models.IntegerField(default=0)
    status = models.CharField(max_length=12, choices=STATUSES, db_index=True)
    reviewed_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    original = models.JSONField(null=True, blank=True)       # the models' values before the first correction
    plate_box = models.JSONField(null=True, blank=True)      # plate [x1, y1, x2, y2] in vehicle_image pixels
    direction = models.CharField(max_length=3, blank=True)
    vehicle_type = models.CharField(max_length=20, blank=True, db_index=True)
    colour = models.CharField(max_length=20, blank=True)
    make = models.CharField(max_length=40, blank=True)
    profile = models.CharField(max_length=80, blank=True)    # model profile that made it
    plate_image = models.CharField(max_length=255, blank=True)
    vehicle_image = models.CharField(max_length=255, blank=True)

    class Meta:
        indexes = [models.Index(fields=["-time", "-id"])]


class WatchEntry(models.Model):
    KINDS = [("allow", "Whitelist"), ("block", "Blacklist")]
    plate = models.CharField(max_length=32)
    plate_key = models.CharField(max_length=32, unique=True)
    kind = models.CharField(max_length=5, choices=KINDS)
    note = models.CharField(max_length=200, blank=True)
    created_by = models.ForeignKey(USER, null=True, on_delete=models.SET_NULL)
    created = models.DateTimeField(auto_now_add=True)


class Setting(models.Model):
    """System-wide options changed by admins in the dashboard (key -> JSON value)."""
    key = models.CharField(max_length=50, primary_key=True)
    value = models.JSONField(default=None, null=True)

    @classmethod
    def get(cls, key, default=None):
        row = cls.objects.filter(key=key).first()
        return default if row is None else row.value

    @classmethod
    def put(cls, key, value):
        cls.objects.update_or_create(key=key, defaults={"value": value})


class InstalledModel(models.Model):
    """A model uploaded on the Models page. The package (zip) is kept in file
    storage (local or S3) and unpacked into each machine's model cache when used."""
    slug = models.SlugField(max_length=80, unique=True)
    kind = models.CharField(max_length=30)
    adapter = models.CharField(max_length=30)
    name = models.CharField(max_length=200)
    manifest = models.JSONField()
    package = models.CharField(max_length=255)         # storage name of the zip
    sha256 = models.CharField(max_length=64)
    size = models.BigIntegerField(default=0)
    uploaded_by = models.ForeignKey(USER, null=True, on_delete=models.SET_NULL)
    uploaded = models.DateTimeField(auto_now_add=True)
