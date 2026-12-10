# Night Watch — RUET CSE Fest 2K27

Deterministic Python/FastAPI implementation for Mission 01.

## Run locally

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements-dev.txt
PYTHONPATH=src uvicorn nightwatch.main:app --host 0.0.0.0 --port 8000 --workers 1
```

Endpoints: `GET /health`, `POST /decide`.

AI-assisted development tools used: ChatGPT (OpenAI) for specification analysis, architecture, code generation, review and test design. Runtime decisions are deterministic and do not call an AI API.

## Important

This is an active work-in-progress. Do not submit or deploy until the full conformance and load-test suite passes and the team has reviewed the code. Keep exactly one server worker and one persistent instance: session state is held in memory.
