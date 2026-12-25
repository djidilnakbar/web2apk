.PHONY: run deps setup test install
.DEFAULT_GOAL := run

TOOLS := python aapt2 javac d8 apksigner keytool

run: deps
	-@pkill -f "[p]ython -m web2apk"; sleep 1
	@python -m web2apk

# Pasang alat build hanya jika ada yang belum tersedia
deps:
	@ok=1; for t in $(TOOLS); do command -v $$t >/dev/null || ok=0; done; \
	[ -f android.jar ] || [ -f "$$HOME/web2apk/android.jar" ] || ok=0; \
	[ $$ok = 1 ] || bash setup.sh

setup:
	@bash setup.sh

install:
	@bash update.sh
	@$(MAKE) --no-print-directory deps
	@bash install.sh

test:
	@python -m unittest discover -s tests -v
