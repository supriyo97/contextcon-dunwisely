.PHONY: setup test probe credits

setup:
	uv venv --python 3.12 .venv
	uv pip install --python .venv/bin/python -r requirements.txt

test:
	.venv/bin/python -m pytest -q

probe:
	.venv/bin/python -m app.p0_probe

credits:
	.venv/bin/python -m app.credits
