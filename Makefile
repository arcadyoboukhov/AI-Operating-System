.PHONY: test compile health

test:
	python -m unittest discover -v

compile:
	python -m compileall ai_os tests

health:
	python -m ai_os --json health

