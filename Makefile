PY ?= python

install:
	$(PY) -m pip install -r requirements.txt

generate:
	$(PY) -m pipeline generate

run:
	$(PY) -m pipeline run

report:
	$(PY) -m pipeline report

test:
	$(PY) -m pytest -q

clean:
	rm -rf data

all: clean generate run report

.PHONY: install generate run report test clean all
