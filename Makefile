.PHONY: menu web tele update edit config clear deps setup test
.DEFAULT_GOAL := menu

# Pasang paket yang belum ada, lalu tampilkan pilihan
menu: clear
	@bash zip.sh auto
	@if bash paket.sh; then \
	  if [ -s "$$HOME/web2apk/pasang.log" ] && [ -t 1 ]; then \
	    sleep 2; rm -f "$$HOME/web2apk/pasang.log"; printf '\033[H\033[2J\033[3J'; \
	  fi; \
	fi; bash menu.sh

# Versi web lokal, dibuka di Chrome
web: clear deps
	-@pkill -f "[p]ython -m web2apk"; sleep 1
	@python -m web2apk

# Bot Telegram dan panel admin
tele: clear deps config
	-@pkill -f "[p]ython -m web2apk"; sleep 1
	@python -m web2apk.telegram

# Ubah token atau ID
edit:
	@nano telegram.env

# Siapkan telegram.env sekali saja
config:
	@if [ ! -f telegram.env ]; then \
	  old="$$(find "$$HOME" -name telegram.env 2>/dev/null | head -n1)"; \
	  if [ -n "$$old" ]; then cp "$$old" telegram.env; \
	  else \
	    printf '  Token bot dari BotFather : '; read -r token; \
	    printf '  ID Telegram Anda (angka) : '; read -r id; \
	    if [ -z "$$token" ] || [ -z "$$id" ]; then echo "  Token dan ID wajib diisi."; exit 1; fi; \
	    printf 'BOT_TOKEN=%s\nOWNER_ID=%s\n' "$$token" "$$id" > telegram.env; \
	  fi; \
	  chmod 600 telegram.env; \
	fi
# Bersihkan layar dan riwayat gulir, hanya di terminal
clear:
	@if [ -t 1 ]; then printf '\033[H\033[2J\033[3J'; fi

# Pasang hanya yang belum ada
deps:
	@bash paket.sh

setup:
	@bash paket.sh lihat

update: clear
	@bash update.sh
	@$(MAKE) --no-print-directory deps
	@bash install.sh

test:
	@python -m unittest discover -s tests -v
