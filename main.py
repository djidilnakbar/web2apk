"""Pintu masuk untuk panel hosting (Pterodactyl dan sejenisnya). Startup file: main.py"""
import os
import sys

if sys.version_info < (3, 10):
    sys.exit("Butuh Python 3.10 atau lebih baru. Ganti versi Python di panel.")

os.environ["WEB2APK_PANEL"] = "1"
# Konsol panel bukan terminal HP: tanpa animasi, warna, dan pembersihan layar
sys.stdout.reconfigure(line_buffering=True, errors="replace")
sys.stdout.isatty = lambda: False
if sys.stdin:
    sys.stdin.isatty = lambda: False
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def main():
    from web2apk import panel
    panel.prepare()
    from web2apk import telegram
    telegram.main()


if __name__ == "__main__":
    main()
