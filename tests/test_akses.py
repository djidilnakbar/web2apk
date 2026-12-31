import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from web2apk import admin, akses, botadmin, telegram


class AksesTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.calls = []

        def api(method, data=None, **_):
            self.calls.append((method, data))
            return {"message_id": 7}

        for patch in (mock.patch.object(admin, "FILE", Path(folder.name) / "users.json"),
                      mock.patch.object(admin, "SETTINGS", mock.Mock(owner=lambda: "11111")),
                      mock.patch.object(telegram, "OWNER", "11111"),
                      mock.patch.object(telegram, "TOKEN", "9:token"),
                      mock.patch.object(telegram, "api", api),
                      mock.patch.object(akses, "NOTIFY", None)):
            patch.start()
            self.addCleanup(patch.stop)

    def press(self, uid="22222"):
        telegram.handle({"callback_query": {"id": "q", "data": "req", "message": {"chat": {"type": "private"}},
                                            "from": {"id": int(uid), "first_name": "<Budi>", "username": "budi"}}})

    def test_request_goes_to_web_panel_only(self):
        self.press()
        self.press()
        sent = [d for m, d in self.calls if m == "sendMessage"]
        self.assertEqual(len(sent), 1)  # satu notifikasi, meski tombol ditekan dua kali
        self.assertEqual(sent[0]["chat_id"], "11111")
        self.assertIn("&lt;Budi&gt;", sent[0]["text"])
        self.assertEqual(list(akses.pending()), ["22222"])
        page = admin.panel_view()
        self.assertIn(b"Permintaan akses (1)", page)
        self.assertIn(b'class="badge">1<', page)
        self.assertNotIn("Permintaan", str(botadmin.home()))

    def test_approve_once_only(self):
        self.press()
        self.assertTrue(akses.approve("22222", 86400))
        until = admin.expiry()["22222"]
        self.assertFalse(akses.approve("22222", 0))
        self.assertEqual(admin.expiry()["22222"], until)

    def test_reject_then_cooldown(self):
        self.press()
        akses.deny("22222")
        self.assertEqual(akses.submit("22222", "Budi"), "rejected")

    def test_blocked_and_owner_cannot_request(self):
        admin.set_blocked("33333", "x")
        self.assertEqual(akses.submit("33333", "x"), "denied")
        self.assertEqual(akses.submit("11111", "x"), "denied")
        self.assertEqual(len(telegram.denied_keyboard("33333")["inline_keyboard"]), 1)

    def web(self, body):
        panel, sent = admin.Panel(), []
        panel.headers = {"Content-Length": str(len(body))}
        panel.rfile = io.BytesIO(body)
        panel.reply = lambda body=b"", code=200, **k: sent.append({"code": code})
        panel.panel_post("/approve")
        return sent[0]

    def test_web_panel_approve_and_deny(self):
        akses.submit("22222", "<Budi>")
        page = admin.panel_view(tab="req")
        self.assertIn(b"&lt;Budi&gt;", page)
        self.assertNotIn(b"<Budi>", page)
        self.assertEqual(self.web(b"id=22222&do=approve&unit=minggu&amount=0")["code"], 400)
        self.assertEqual(self.web(b"id=22222&do=approve&unit=minggu&amount=2")["code"], 303)
        self.assertFalse(admin.expired("22222"))
        self.assertEqual(self.web(b"id=22222&do=approve&unit=permanen")["code"], 409)
        akses.submit("33333", "Ani")
        self.web(b"id=33333&do=deny")
        self.assertEqual(akses.state("33333"), "rejected")
        self.assertNotIn("33333", admin.users())
