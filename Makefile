.PHONY: setup test probe credits demo

setup:
	uv venv --python 3.12 .venv
	uv pip install --python .venv/bin/python -r requirements.txt

test:
	.venv/bin/python -m pytest -q

run:
	.venv/bin/python -m uvicorn app.web:app --host 127.0.0.1 --port 8000

probe:
	.venv/bin/python -m app.p0_probe

credits:
	.venv/bin/python -m app.credits

demo:
	.venv/bin/python -m app.db demo

seed-plan:
	.venv/bin/python -m seed.build_seed
