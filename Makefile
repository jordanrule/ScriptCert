PYTHON ?= python3

.PHONY: test check coq tc39-check

test:
	$(PYTHON) -m unittest discover -s tests -v

coq:
	coqc coq/JsPearl.v

tc39-check:
	$(PYTHON) -m src.tc39_audit

check: test

