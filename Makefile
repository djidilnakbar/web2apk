.PHONY: run setup test install update uninstall
.DEFAULT_GOAL := run

TOOLS := python aapt2 javac d8 apksigner keytool

run:
	-@pkill -f "[p]ython -m web2apk"; sleep 1
	@ok=1; for t in $(TOOLS); do command -v $$t >/dev/null || ok=0; done; \
	[ -f android.jar ] || [ -f "$$HOME/web2apk/android.jar" ] || ok=0; \
	[ $$ok = 1 ] || bash setup.sh
	@python -m web2apk

setup:
	@bash setup.sh

install:
	@bash update.sh
	@bash setup.sh
	@bash install.sh

update:
	@bash update.sh

uninstall:
	@cmd="$${PREFIX:-$$HOME/.local}/bin/web2apk"; \
	if grep -q "dibuat oleh web2apk install" "$$cmd" 2>/dev/null; then rm "$$cmd"; echo "Perintah web2apk dihapus."; \
	else echo "Perintah web2apk tidak terpasang."; fi

test:
	@python -m unittest discover -s tests -v
