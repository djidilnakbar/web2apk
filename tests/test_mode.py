import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from web2apk import admin, telegram


class ModeTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.calls = []

        def api(method, data=None, **_):
            self.calls.append((method, data))
            return {"message_id": 50}

        def upload(method, field, path, mime, fields, chat, filename=None):
            self.calls.append((method, {"chat_id": chat, "image": path.name}))
            return {"message_id": 50, "photo": [{"file_id": "F-" + path.name}]}

        for patch in (mock.patch.object(admin, "FILE", Path(folder.name) / "users.json"),
                      mock.patch.object(admin, "users", lambda: ["2"]),
                      mock.patch.object(admin, "expired", lambda uid: False),
                      mock.patch.object(admin, "is_blocked", lambda uid: uid == "3"),
                      mock.patch.object(admin, "expiry", lambda: {}),
                      mock.patch.object(telegram, "api", api),
                      mock.patch.object(telegram, "upload", upload),
                      mock.patch.object(telegram, "OWNER", "1"),
                      mock.patch.object(telegram, "TOKEN", "9:token"),
                      mock.patch.object(telegram, "LINK", "https://x", create=True),
                      mock.patch.dict(telegram.PHOTO_ID, clear=True),
                      mock.patch.dict(telegram.SHOWN, clear=True)):
            patch.start()
            self.addCleanup(patch.stop)

    def choose(self, mode):
        telegram.Service().set(mode)

    def test_panel_shows_and_applies_status(self):
        with mock.patch.object(admin, "SERVICE", telegram.Service()), mock.patch.object(admin, "users", dict):
            sent = []
            panel = admin.Panel()
            panel.headers = {"Content-Length": "12"}
            panel.rfile = io.BytesIO(b"state=closed")
            panel.reply = lambda *a, **k: sent.append(k)
            panel.panel_post("/mode")
            self.assertEqual(telegram.mode(), "closed")
            self.assertEqual(sent, [{"code": 303, "to": "./?tab=account&ok=mode"}])
            html = admin.panel_view(tab="account")
            self.assertIn(b'<details class="card svc">', html)
            self.assertNotIn(b'action="mode"', admin.panel_view())
            self.assertIn(b'action="mode"', html)
            self.assertIn(b'value="closed" data-ask="Tutup layanan?" checked', html)

    def test_unknown_status_is_ignored(self):
        telegram.Service().set("rusak")
        self.assertEqual(telegram.mode(), "open")

    def test_access_and_banner_per_status(self):
        for state in ("maintenance", "closed"):
            self.choose(state)
            self.assertTrue(telegram.permitted("1"))
            self.assertFalse(telegram.permitted("2"))
            self.assertEqual(telegram.denied_image("2").name, f"{state}.png")
            self.assertTrue(telegram.denied_image("2").is_file())
            self.assertEqual(telegram.denied_image("3").name, "blocked.png")
            self.assertIn(telegram.PAUSED[state], telegram.denied_text("2"))
        self.assertIn(b"Layanan<br>Ditutup", telegram.denied_page())
        self.choose("open")
        self.assertTrue(telegram.permitted("2"))

    def test_existing_menu_follows_status(self):
        telegram.remember("9:2", 50)
        for state, image in (("maintenance", "maintenance.png"), ("closed", "closed.png"), ("open", "banner.jpg")):
            self.choose(state)
            self.calls.clear()
            telegram.sync_access()
            method, data = self.calls[-1]
            self.assertEqual((method, data["image"]), ("editMessageMedia", image))
            self.calls.clear()
            telegram.sync_access()  # sudah sesuai: tidak diubah lagi
            self.assertEqual(self.calls, [])

    def test_welcome_has_no_status_controls(self):
        self.choose("closed")
        buttons = [row[0]["text"] for row in telegram.markup("1")["inline_keyboard"]]
        self.assertNotIn("Status Layanan", buttons)
        self.assertNotIn("Layanan:", telegram.welcome_text("1"))
