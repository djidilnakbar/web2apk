.PHONY: help run install update deps config clear test
.DEFAULT_GOAL := help

help:
	@printf '\n  make run      Jalankan aplikasi\n  make install  Pasang paket\n  make update   Perbarui dari GitHub\n\n'

# Langsung jalan di Termux (bot Telegram dan panel admin)
run: clear deps config
	-@pkill -f "[p]ython -m web2apk"; sleep 1
	@python -m web2apk.telegram

install: clear deps
	@printf '\n  Paket siap. Ketik: make run\n\n'

# Ambil pembaruan dari GitHub, tanpa login
update: clear
	@bash update.sh
	@bash paket.sh
	@printf '\n  Ketik: make run\n\n'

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

# Pasang hanya yang belum ada ("deps" juga dipakai versi lama saat update)
deps:
	@bash paket.sh

test:
	@python -m unittest discover -s tests -v
