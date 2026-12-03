import shutil
import tempfile
from pathlib import Path

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings

from accounts.models import User
from anpr.text import clean, key

from .models import Job, ModelProfile, Record

MEDIA = tempfile.mkdtemp()


@override_settings(DEV_LOGIN=True, ADMIN_EMAILS={"admin@example.com"}, MEDIA_ROOT=MEDIA)
class ApiTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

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
