import io
import threading
import unittest
import urllib.error
from unittest import mock

from web2apk import telegram


class StartTest(unittest.TestCase):
    def setUp(self):
        telegram.STARTING.clear()

    def wait_idle(self):
        for _ in range(500):
            if not telegram.STARTING:
                return
            threading.Event().wait(0.01)
        self.fail("/start tidak selesai")

    def test_many_users_are_served_at_the_same_time(self):
        together = threading.Barrier(200, timeout=10)  # lolos hanya jika 200 berjalan serentak
        served = []
        with mock.patch.object(telegram, "start", lambda chat, *a: (together.wait(), served.append(chat))):
            for i in range(200):
                telegram.launch(str(i), 1)
            self.wait_idle()
        self.assertEqual(len(served), 200)

    def test_repeated_start_from_one_user_is_merged(self):
        gate, served = threading.Event(), []
        with mock.patch.object(telegram, "start", lambda chat, command, *a: (gate.wait(5), served.append(command))):
            for command in range(1, 21):
                telegram.launch("5", command)
            gate.set()
            self.wait_idle()
        self.assertEqual(served, [1, 20])

    def test_rate_limited_reply_is_sent_again(self):
        limited = urllib.error.HTTPError("u", 429, "limit", {}, io.BytesIO(b'{"parameters":{"retry_after":3}}'))
        with mock.patch.object(telegram, "greet", side_effect=[limited, None]) as greet, \
             mock.patch.object(telegram.time, "sleep") as sleep, mock.patch.object(telegram, "status"):
            telegram.start("5", 1)
        self.assertEqual(greet.call_count, 2)
        sleep.assert_called_once_with(3)
