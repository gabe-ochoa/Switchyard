PYTHON ?= python3

.PHONY: demo doctor test verify browser

demo:
	$(PYTHON) switchyard.py demo

doctor:
	$(PYTHON) switchyard.py doctor

test:
	$(PYTHON) -m unittest

verify:
	node --check web/app.js
	git diff --check

browser:
	mkdir -p .local
	node tests/browser.cjs
	node tests/duo.cjs
