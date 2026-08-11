PYTHON ?= python3

.PHONY: test check coq tc39-check tc39-check-live

test:
	$(PYTHON) -m unittest discover -s tests -v

coq:
	coqc coq/JsPearl.v

tc39-check:
	$(PYTHON) -m src.tc39_audit

tc39-check-live:
	SSL_CERT_FILE="$$($(PYTHON) -c 'import certifi; print(certifi.where())')" $(PYTHON) -m src.tc39_audit

check: test

