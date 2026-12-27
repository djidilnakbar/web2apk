import io
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from web2apk import archive, server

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

    def test_background_service(self):
        base = ("--url=https://example.com", "--id=com.uji.app")
        code, manifest = self.generate(*base, "--perm=background")
        self.assertEqual(code, 0)
        self.assertIn("MainActivity$KeepAlive", manifest)
        self.assertIn("FOREGROUND_SERVICE_SPECIAL_USE", manifest)
        self.assertNotIn("KeepAlive", self.generate(*base)[1])

    def test_rejects_http_and_bad_id(self):
        self.assertNotEqual(self.generate("--url=http://example.com", "--id=com.uji.app")[0], 0)
        self.assertNotEqual(self.generate("--url=https://example.com", "--id=salah")[0], 0)


class LaunchIconTest(unittest.TestCase):
    def test_hidden_for_custom_splash(self):
        with tempfile.TemporaryDirectory() as tmp:
            styles = Path(tmp) / "values-v31/styles.xml"
            styles.parent.mkdir()
            styles.write_text("<resources><style>\n    </style></resources>")
            server.hide_launch_icon(Path(tmp))
            self.assertIn("windowSplashScreenAnimatedIcon", styles.read_text())


class PageTest(unittest.TestCase):
    def test_page_is_assembled(self):
        self.assertNotIn("/*STYLE*/", server.PAGE)
        self.assertNotIn("/*SCRIPT*/", server.PAGE)
        self.assertIn("Web2Apk", server.PAGE)


class ArchiveTest(unittest.TestCase):
    def make(self, *names):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            for name in names:
                z.writestr(name, "x")
        return buf.getvalue()

    def test_wrapper_folder_and_subfolders(self):
        data = self.make("app/index.html", "app/css/a.css", "__MACOSX/app/x")
        self.assertEqual(archive.inspect(data)["root"], "app")
        with tempfile.TemporaryDirectory() as tmp:
            archive.extract(data, tmp)
            self.assertTrue((Path(tmp) / "css/a.css").is_file())

    def test_rejects_bad_zip(self):
        for data in (b"bukan zip", self.make("a.css"), self.make("index.html", "../x"),
                     self.make("a/index.html", "b/index.html")):
            with self.assertRaises(RuntimeError):
                archive.inspect(data)
