#!/usr/bin/env python3
"""Buat project Android WebView dari link atau HTML.
Contoh:
  python web2apk/generator.py --url https://contoh.com --name "Toko Saya" --id com.saya.toko --perm camera,mic,location
  python web2apk/generator.py --html index.html --name Kalkulator --id com.saya.kalku
"""
import argparse, json, re, shutil, sys
from pathlib import Path
from urllib.parse import urlsplit
from xml.sax.saxutils import quoteattr

PERMS = {"camera": ["CAMERA"], "mic": ["RECORD_AUDIO", "MODIFY_AUDIO_SETTINGS"],
         "location": ["ACCESS_FINE_LOCATION", "ACCESS_COARSE_LOCATION"],
         "notification": ["POST_NOTIFICATIONS"],
         "media": ["READ_MEDIA_IMAGES", "READ_MEDIA_VIDEO", "READ_MEDIA_AUDIO", "READ_EXTERNAL_STORAGE:32"],
         "file": ["READ_EXTERNAL_STORAGE:32", "WRITE_EXTERNAL_STORAGE:29", "MANAGE_EXTERNAL_STORAGE"],
         "bluetooth": ["BLUETOOTH_CONNECT", "BLUETOOTH:30"],
         "vibrate": ["VIBRATE"], "network": ["ACCESS_NETWORK_STATE"], "awake": ["WAKE_LOCK"],
         "background": ["FOREGROUND_SERVICE", "FOREGROUND_SERVICE_SPECIAL_USE", "WAKE_LOCK",
                        "POST_NOTIFICATIONS", "REQUEST_IGNORE_BATTERY_OPTIMIZATIONS"]}
LOCAL = "appassets.androidplatform.net"
ORIENT = {"portrait": "portrait", "landscape": "sensorLandscape", "auto": "fullSensor"}

JAVA = (Path(__file__).parent / "templates/MainActivity.java").read_text(encoding="utf-8")

WORKFLOW = '''name: Build APK
on: [push, workflow_dispatch]
jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-java@v4
        with: {distribution: temurin, java-version: '17'}
      - uses: gradle/actions/setup-gradle@v4
        with: {gradle-version: '8.7'}
      - run: gradle assembleDebug
      - uses: actions/upload-artifact@v4
        with: {name: apk, path: app/build/outputs/apk/debug/app-debug.apk}
'''

def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")

def write_theme(res, bg):
    """Latar jendela, bilah status, navigasi, dan splash sistem memakai warna yang sama."""
    r, g, b = (int(bg[i:i + 2], 16) for i in (1, 3, 5))
    light = "true" if 0.299 * r + 0.587 * g + 0.114 * b > 150 else "false"
    for folder, sdk in (("values", 24), ("values-v27", 27), ("values-v31", 31)):
        items = {"android:windowBackground": bg, "android:colorBackground": bg,
                 "android:statusBarColor": bg, "android:navigationBarColor": bg,
                 "android:windowLightStatusBar": light}
        if sdk >= 27:
            items["android:windowLightNavigationBar"] = light
        if sdk >= 31:
            items["android:windowSplashScreenBackground"] = bg
        body = "".join(f'        <item name="{k}">{v}</item>\n' for k, v in items.items())
        write(res / folder / "styles.xml",
              '<?xml version="1.0" encoding="utf-8"?>\n<resources>\n'
              '    <style name="W2A" parent="@android:style/Theme.DeviceDefault.NoActionBar">\n'
              f'{body}    </style>\n</resources>\n')

def main():
    ap = argparse.ArgumentParser()
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--url")
    src.add_argument("--html", help="file .html atau folder berisi index.html")
    ap.add_argument("--name", required=True)
    ap.add_argument("--id", required=True, help="contoh: com.saya.app")
    ap.add_argument("--perm", default="", help=",".join(PERMS))
    ap.add_argument("--out", default="project")
    ap.add_argument("--orient", default="auto", choices=list(ORIENT))
    ap.add_argument("--bg", default="#0b0e17", help="warna latar, samakan dengan splash (#RRGGBB)")
    a = ap.parse_args()
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", a.bg):
        sys.exit("--bg harus #RRGGBB")

    if not re.fullmatch(r"[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+", a.id):
        sys.exit("--id tidak valid, contoh: com.saya.app")
    perms = [p.strip() for p in a.perm.split(",") if p.strip()]
    if set(perms) - set(PERMS):
        sys.exit("--perm hanya: " + ",".join(PERMS))
    out = Path(a.out)
    if out.exists():
        sys.exit(f"Folder '{out}' sudah ada, hapus atau pakai --out lain")

    if a.url:
        u = urlsplit(a.url)
        if u.scheme != "https" or not u.hostname:
            sys.exit("--url harus https://...")
        start, host = a.url, u.hostname
    else:
        h = Path(a.html)
        if not (h.is_file() or (h / "index.html").is_file()):
            sys.exit("HTML tidak ditemukan")
        start, host = f"https://{LOCAL}/index.html", LOCAL

    main_dir = out / "app/src/main"
    if a.html:
        if h.is_dir():
            shutil.copytree(h, main_dir / "assets")
        else:
            (main_dir / "assets").mkdir(parents=True)
            shutil.copy(h, main_dir / "assets/index.html")

    uses = ""
    for entry in dict.fromkeys(["INTERNET"] + [n for p in perms for n in PERMS[p]]):
        n, _, max_sdk = entry.partition(":")
        limit = f' android:maxSdkVersion="{max_sdk}"' if max_sdk else ""
        uses += f'    <uses-permission android:name="android.permission.{n}"{limit}/>\n'
    features = '    <uses-feature android:name="android.hardware.camera" android:required="false"/>\n' if "camera" in perms else ""
    background = "background" in perms
    single = ' android:launchMode="singleTask"' if background else ""
    service = '''        <service android:name=".MainActivity$KeepAlive" android:exported="false"
            android:foregroundServiceType="specialUse">
            <property android:name="android.app.PROPERTY_SPECIAL_USE_FGS_SUBTYPE"
                android:value="Keeps the web app running while it is in the background"/>
        </service>
''' if background else ""
    label = a.name.replace("\\", "\\\\")
    if label.startswith(("@", "?")):
        label = "\\" + label
    write(main_dir / "AndroidManifest.xml", f'''<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android">
{uses}{features}    <application android:label={quoteattr(label)}
        android:theme="@style/W2A">
        <activity android:name=".MainActivity" android:exported="true"{single}
            android:screenOrientation="{ORIENT[a.orient]}"
            android:configChanges="orientation|screenSize|screenLayout|smallestScreenSize|keyboardHidden">
            <intent-filter>
                <action android:name="android.intent.action.MAIN"/>
                <category android:name="android.intent.category.LAUNCHER"/>
            </intent-filter>
        </activity>
{service}    </application>
</manifest>
''')
    write_theme(main_dir / "res", a.bg)
    java = (JAVA.replace("__BG__", "0xff" + a.bg[1:]).replace("__PKG__", a.id).replace("__LOCAL__", LOCAL)
            .replace("__BACKGROUND__", str(background).lower())
            .replace("__AWAKE__", str("awake" in perms).lower())
            .replace("__HOST__", json.dumps(host)).replace("__START__", json.dumps(start)))
    write(main_dir / "java" / a.id.replace(".", "/") / "MainActivity.java", java)
    write(out / "settings.gradle", '''pluginManagement { repositories { google(); mavenCentral(); gradlePluginPortal() } }
dependencyResolutionManagement { repositories { google(); mavenCentral() } }
include ':app'
''')
    write(out / "build.gradle", "plugins { id 'com.android.application' version '8.5.2' apply false }\n")
    write(out / "app/build.gradle", f'''plugins {{ id 'com.android.application' }}
android {{
    namespace '{a.id}'
    compileSdk 34
    defaultConfig {{
        applicationId '{a.id}'
        minSdk 24
        targetSdk 34
        versionCode 1
        versionName '1.0'
    }}
}}
''')
    write(out / ".github/workflows/build.yml", WORKFLOW)
    print(f"Selesai: {out}/  ->  cd {out} && gradle assembleDebug")

if __name__ == "__main__":
    main()
