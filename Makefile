.PHONY: run setup test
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

test:
	@python -m unittest discover -s tests -v
