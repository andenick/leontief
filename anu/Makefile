.PHONY: all fetch construct validate clean

PYTHON ?= python

all: fetch construct validate

fetch:
	$(PYTHON) scripts/L01_fetch_bea.py

construct:
	$(PYTHON) scripts/P01_construct_io.py

validate:
	$(PYTHON) scripts/V01_validate.py

clean:
	rm -rf data/raw data/processed
