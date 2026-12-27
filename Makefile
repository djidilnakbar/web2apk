.PHONY: help run install update _jalan deps config clear test
.DEFAULT_GOAL := help

help:
	@bash pesan.sh bantuan

# Langsung jalan di Termux (bot Telegram dan panel admin)
run: clear
	@if bash paket.sh cek; then $(MAKE) --no-print-directory _jalan; fi

_jalan: config
	-@pkill -f "[p]ython -m web2apk"; sleep 1
	@python -m web2apk.telegram

install: clear deps
	@bash pesan.sh siap

# Ambil pembaruan dari GitHub, tanpa login
update: clear
	@bash update.sh
	@bash paket.sh
	@bash pesan.sh selesai

# Siapkan telegram.env sekali saja
config:
	@if [ ! -f telegram.env ]; then \
	  old="$$(find "$$HOME" -name telegram.env 2>/dev/null | head -n1)"; \
	  if [ -n "$$old" ]; then cp "$$old" telegram.env; \
	  else \
	    printf '\n  \033[38;5;196m▸\033[0m Token bot dari BotFather : '; read -r token; \
	    printf '  \033[38;5;196m▸\033[0m ID Telegram Anda (angka) : '; read -r id; \
	    if [ -z "$$token" ] || [ -z "$$id" ]; then printf '\n  \033[38;5;196m✗\033[0m Token dan ID wajib diisi.\n\n'; exit 1; fi; \
	    printf 'BOT_TOKEN=%s\nOWNER_ID=%s\n' "$$token" "$$id" > telegram.env; \
	  fi; \
	  chmod 600 telegram.env; \
	fi

# Bersihkan layar dan riwayat gulir, hanya di terminal
clear:
	@if [ -t 1 ]; then printf '\033[H\033[2J\033[3J'; fi

# Pasang hanya yang belum ada ("deps" juga dipakai versi lama saat update)
deps:
	@bash paket.sh

test:
	@python -m unittest discover -s tests -v
