import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from web2apk import server

GENERATOR = Path(server.__file__).with_name("generator.py")


class GeneratorTest(unittest.TestCase):
    def generate(self, *args):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "project"
            code = subprocess.run(
                [sys.executable, str(GENERATOR), *args, "--name=Uji", f"--out={out}"],
                capture_output=True).returncode
            manifest = out / "app/src/main/AndroidManifest.xml"
            return code, manifest.read_text() if manifest.is_file() else ""

    def test_url_with_permission(self):
        code, manifest = self.generate("--url=https://example.com", "--id=com.uji.app", "--perm=camera")
        self.assertEqual(code, 0)
        self.assertIn("android.permission.CAMERA", manifest)

    def test_rejects_http_and_bad_id(self):
        self.assertNotEqual(self.generate("--url=http://example.com", "--id=com.uji.app")[0], 0)
        self.assertNotEqual(self.generate("--url=https://example.com", "--id=salah")[0], 0)


class PageTest(unittest.TestCase):
    def test_page_is_assembled(self):
        self.assertNotIn("/*STYLE*/", server.PAGE)
        self.assertNotIn("/*SCRIPT*/", server.PAGE)
        self.assertIn("Web ke APK", server.PAGE)
