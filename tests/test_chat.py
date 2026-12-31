import tempfile
import unittest
from pathlib import Path
from unittest import mock

from web2apk import admin, telegram

TOKEN = "123456789:" + "a" * 35


class ChatTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder, self.calls = Path(folder.name), []

        def api(method, data=None, **_):
            self.calls.append((method, data))
            return {"message_id": len(self.calls)}

        for patch in (mock.patch.object(admin, "FILE", self.folder / "users.json"),
                      mock.patch.object(admin, "users", lambda: ["2", "4"]),
                      mock.patch.object(admin, "expired", lambda uid: False),
                      mock.patch.object(admin, "is_blocked", lambda uid: False),
                      mock.patch.object(admin, "expiry", lambda: {}),
                      mock.patch.object(telegram, "api", api),
                      mock.patch.object(telegram, "OWNER", "1"),
                      mock.patch.object(telegram, "TOKEN", TOKEN),
                      mock.patch.object(telegram, "LINK", "https://studio.example", create=True),
                      mock.patch.object(telegram, "background", lambda func, *a: func(*a))):
            patch.start()
            self.addCleanup(patch.stop)

    def test_start_cleans_old_chat(self):
        with mock.patch.object(telegram, "SETTLE", 0):
            telegram.keep_one("2", {"message_id": 701}, 700)
        batches = [d["message_ids"] for m, d in self.calls if m == "deleteMessages"]
        ids = {i for batch in batches for i in batch}
        self.assertTrue(all(len(batch) <= 100 for batch in batches))
        self.assertTrue({699, 500, 300} <= ids)
        self.assertFalse({700, 701} & ids)

    def test_cleanup_continues_past_undeletable_batch(self):
        done = []
        def api(method, data=None, **_):
            done.append(data["message_ids"])
            if len(done) == 2:
                raise telegram.urllib.error.HTTPError("u", 400, "lama", {}, None)
        with mock.patch.object(telegram, "api", api), mock.patch.object(telegram, "SETTLE", 0):
            telegram.sweep("2", 5000, set())
        self.assertEqual(len(done), 30)

    def test_old_ai_button_shows_menu(self):
        shown = []
        with mock.patch.object(telegram, "launch", lambda *a: shown.append(a)):
            telegram.handle({"callback_query": {"id": "q", "data": "ai:open", "from": {"id": 2},
                                                "message": {"message_id": 5, "chat": {"type": "private"}}}})
        self.assertEqual(shown, [("2", None)])


if __name__ == "__main__":
    unittest.main()
