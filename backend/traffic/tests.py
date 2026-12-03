import io
import shutil
import tempfile
import zipfile
from pathlib import Path
from unittest import mock

from django.conf import settings
import cv2
import numpy as np
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings

from accounts.models import User
from anpr.text import clean, key

from .models import InstalledModel, Job, ModelProfile, Record
from .search import score

MEDIA = tempfile.mkdtemp()
CACHE = tempfile.mkdtemp()


@override_settings(DEV_LOGIN=True, ADMIN_EMAILS={"admin@example.com"}, MEDIA_ROOT=MEDIA, MODEL_CACHE_DIR=Path(CACHE))
class ApiTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)
        shutil.rmtree(CACHE, ignore_errors=True)

    def sign_in(self, email):
        self.client.get("/api/auth/config")
        token = self.client.cookies["csrftoken"].value
        r = self.client.post("/api/auth/dev", {"email": email}, content_type="application/json",
                             HTTP_X_CSRFTOKEN=token)
        self.token = self.client.cookies["csrftoken"].value     # rotated on sign-in
        return r

    def call(self, method, url, data=None):
        return getattr(self.client, method)(url, data, content_type="application/json", HTTP_X_CSRFTOKEN=self.token)

    def test_admin_from_env_is_approved(self):
        me = self.sign_in("admin@example.com").json()
        self.assertTrue(me["is_admin"])
        self.assertEqual(me["status"], "active")
        self.assertEqual(self.client.get("/api/records").status_code, 200)

    def test_new_user_waits_for_approval(self):
        self.assertEqual(self.sign_in("someone@example.com").json()["status"], "pending")
        self.assertEqual(self.client.get("/api/records").status_code, 401)
        self.assertEqual(self.client.get("/api/users").status_code, 401)
        u = User.objects.get(email="someone@example.com")
        self.client.logout()
        self.sign_in("admin@example.com")
        self.assertEqual(self.call("patch", f"/api/users/{u.id}", {"status": "active"}).status_code, 200)
        self.client.logout()
        self.sign_in("someone@example.com")
        self.assertEqual(self.client.get("/api/records").status_code, 200)
        self.assertEqual(self.client.get("/api/users").status_code, 401)      # not an admin

    def test_members_manage_only_their_own_jobs(self):
        self.sign_in("admin@example.com")
        admins = Job.objects.create(name="a.mp4", source="", created_by=User.objects.get(email="admin@example.com"))
        u = User.objects.create(username="m@example.com", email="m@example.com", status="active")
        mine = Job.objects.create(name="m.mp4", source="", created_by=u)
        self.client.logout()
        self.sign_in("m@example.com")
        self.assertEqual(self.call("post", f"/api/jobs/{admins.id}/cancel").status_code, 403)
        self.assertEqual(self.call("post", f"/api/jobs/{mine.id}/cancel").status_code, 200)
        self.call("post", "/api/watchlist", {"plate": "AB123", "kind": "block"})
        self.assertEqual(self.call("delete", "/api/watchlist/1").status_code, 401)    # members add, admins remove
        self.assertEqual(self.call("post", "/api/cameras", {"name": "c", "url": "0"}).status_code, 401)

    def test_testset_streams_need_the_option(self):
        self.sign_in("admin@example.com")
        self.assertEqual(self.call("post", "/api/cameras", {"name": "t", "url": "testset://nepali"}).status_code, 400)
        self.assertEqual(self.call("patch", "/api/settings", {"allow_testset": True}).json(), {"allow_testset": True})
        self.assertEqual(self.call("post", "/api/cameras", {"name": "t", "url": "testset://nepali"}).status_code, 200)

    def test_uploaded_models_live_in_db_and_storage(self):
        self.sign_in("admin@example.com")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("ocr-x/model.yaml", "name: X\nkind: ocr\nadapter: fast_plate_ocr\n"
                                           "files: {model: ocr.onnx, plate_config: plate_config.yaml}\n")
            z.writestr("ocr-x/ocr.onnx", b"x")
            z.writestr("ocr-x/plate_config.yaml", "alphabet: AB_\n")
        with mock.patch("traffic.api.registry.load"):             # skip running the dummy model
            r = self.client.post("/api/models", {"file": SimpleUploadedFile("m.zip", buf.getvalue()), "slug": "ocr-x"},
                                 HTTP_X_CSRFTOKEN=self.token)
        self.assertEqual(r.status_code, 200, r.content)
        m = InstalledModel.objects.get(slug="ocr-x")
        self.assertTrue(default_storage.exists(m.package))       # the package is in file storage
        self.assertTrue((Path(CACHE) / "ocr-x" / "model.yaml").is_file())   # and unpacked for use
        listed = {x["slug"]: x for x in self.client.get("/api/models").json()}
        self.assertEqual(listed["ocr-x"]["source"], "uploaded")
        shutil.rmtree(Path(CACHE) / "ocr-x")                    # another machine: unpacked again on demand
        self.assertIn("ocr-x", {x["slug"] for x in self.client.get("/api/models").json()})
        self.assertEqual(self.call("delete", "/api/models/ocr-x").status_code, 200)
        self.assertFalse(default_storage.exists(m.package))
        self.assertFalse((Path(CACHE) / "ocr-x").exists())
        self.assertEqual(self.call("delete", "/api/models/plate-yolov9t-512").status_code, 400)   # built-in

    def test_corrections_keep_the_original(self):
        self.sign_in("admin@example.com")
        rec = Record.objects.create(source="a.mp4", plate="KR1", status="review", vehicle_type="truck", colour="yellow")
        body = {"plate": "KR 123", "vehicle_type": "Jeep", "colour": "White", "make": "Mahindra", "direction": "in"}
        r = self.call("patch", f"/api/records/{rec.id}", body).json()
        self.assertEqual((r["plate"], r["vehicle_type"], r["colour"], r["make"], r["direction"]),
                         ("KR123", "jeep", "white", "Mahindra", "in"))
        self.assertEqual(r["original"]["vehicle_type"], "truck")
        self.assertIsNotNone(r["reviewed_at"])
        self.call("patch", f"/api/records/{rec.id}", {"colour": "silver"})
        self.assertEqual(Record.objects.get(id=rec.id).original["colour"], "yellow")   # first values kept
        self.assertEqual(self.client.get("/api/records?reviewed=yes").json()["total"], 1)

    def test_closest_plates(self):
        self.sign_in("admin@example.com")
        for p in ("KR992ES", "KR992ES", "KR439HA", "XY12345"):
            Record.objects.create(source="a.mp4", plate=p, plate_key=key(p), status="recognized")
        found = self.client.get("/api/records/similar?q=KR99ES").json()
        self.assertEqual(found[0]["record"]["plate"], "KR992ES")
        self.assertEqual(found[0]["count"], 2)
        self.assertNotIn("XY12345", [f["record"]["plate"] for f in found])
        self.assertGreater(score(key("KR992E5"), key("KR992ES")), 0.99)   # look-alike characters count as equal

    def test_training_export(self):
        self.sign_in("admin@example.com")
        ok, car = cv2.imencode(".jpg", np.zeros((100, 200, 3), np.uint8))
        ok, plate = cv2.imencode(".jpg", np.zeros((20, 60, 3), np.uint8))
        vi = default_storage.save("vehicles/t.jpg", ContentFile(car.tobytes()))
        pi = default_storage.save("plates/t.jpg", ContentFile(plate.tobytes()))
        rec = Record.objects.create(source="a.mp4", plate="बा२४प३३२६", plate_key=key("बा२४प३३२६"), status="review",
                                    vehicle_type="motorcycle", plate_image=pi, vehicle_image=vi, plate_box=[50, 40, 110, 60])
        self.assertEqual(self.client.get("/api/records/export-training.zip").status_code, 404)   # nothing checked yet
        self.call("patch", f"/api/records/{rec.id}", {"status": "recognized"})
        r = self.client.get("/api/records/export-training.zip")
        z = zipfile.ZipFile(io.BytesIO(b"".join(r.streaming_content)))
        names = z.namelist()
        csvs = z.read("ocr/train.csv").decode() + z.read("ocr/val.csv").decode()
        self.assertIn("बा२४प३३२६", csvs)
        label = next(n for n in names if n.startswith("detector/labels/"))
        self.assertEqual(z.read(label).decode().split()[:3], ["0", "0.400000", "0.500000"])
        self.assertIn("motorcycle", z.read("vehicles/labels.csv").decode())
        self.assertIn("ocr/plate_config.yaml", names)

    def test_csrf_required(self):
        self.client = Client(enforce_csrf_checks=True)
        self.sign_in("admin@example.com")
        rec = Record.objects.create(source="a.mp4", plate="X1", status="review")
        self.assertEqual(self.client.patch(f"/api/records/{rec.id}", {}, content_type="application/json").status_code, 403)
        self.assertEqual(self.call("patch", f"/api/records/{rec.id}", {}).status_code, 200)

    def test_upload_rejects_bad_files(self):
        self.sign_in("admin@example.com")
        bad = SimpleUploadedFile("notes.txt", b"hello")
        self.assertEqual(self.client.post("/api/uploads", {"file": bad}, HTTP_X_CSRFTOKEN=self.token).status_code, 415)
        broken = SimpleUploadedFile("clip.mp4", b"\0" * 2000)
        self.assertEqual(self.client.post("/api/uploads", {"file": broken}, HTTP_X_CSRFTOKEN=self.token).status_code, 422)
        self.assertEqual(Job.objects.get().status, "failed")

    def test_upload_queues_a_real_video(self):
        self.sign_in("admin@example.com")
        video = settings.TESTSET_DIR / "agh_src13_hrc0.avi"
        with open(video, "rb") as fh:
            r = self.client.post("/api/uploads", {"file": fh}, HTTP_X_CSRFTOKEN=self.token)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["status"], "queued")

    def test_review_filter_and_watchlist(self):
        self.sign_in("admin@example.com")
        rec = Record.objects.create(source="a.mp4", plate="KR1O2", plate_key=key("KR1O2"), status="review",
                                    vehicle_type="car")
        self.call("post", "/api/watchlist", {"plate": "kr 102", "kind": "block"})
        data = self.client.get("/api/records?status=review").json()
        self.assertEqual(data["total"], 1)
        self.assertEqual(data["records"][0]["watch"], "block")             # O and 0 match
        r = self.call("patch", f"/api/records/{rec.id}", {"plate": "KR102", "status": "recognized"}).json()
        self.assertEqual((r["plate"], r["status"], r["reviewed_by"]), ("KR102", "recognized", "admin@example.com"))
        self.assertIn("KR102", self.client.get("/api/records/export.csv").getvalue().decode())

    def test_profile_needs_installed_models(self):
        self.sign_in("admin@example.com")
        p = ModelProfile.objects.get(is_default=True)
        body = {"name": "Bad", "plate_detector": p.plate_detector, "ocr": "missing-ocr",
                "vehicle_detector": p.vehicle_detector}
        self.assertEqual(self.call("post", "/api/profiles", body).status_code, 400)


class TextTests(TestCase):
    def test_unicode_plates(self):
        self.assertEqual(clean("बा २ च ४५"), "बा२च४५")           # vowel sign kept, spaces removed
        self.assertEqual(key("बा २ च ४५"), "बा2च45")              # any digit matches 0-9
        self.assertEqual(key("kr-1o2"), key("KR102"))
