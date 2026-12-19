# Tools and libraries

Checked 19 Dec 2026. Installed versions are what `uv pip install` put in `.venv`. "Latest" is the version PyPI returned that afternoon. Do not copy an older tutorial over these.

## Installed, and used

| Package | Installed | Latest on PyPI that day | Why this one |
|---|---|---|---|
| Python | 3.12.13, via `uv`, in `.venv` | — | System `python3` is 3.9.6. The app does not use it |
| httpx | 0.28.1 | 0.29.0 | The probe already ran on 0.28.1. Not upgraded mid-check |
| python-dotenv | 1.2.1 | 1.2.4 | Reads `.env`. Not upgraded mid-check |
| pytest | 9.0.2 | 9.2.0 | Tests passed on 9.0.2 |
| pyyaml | 6.0.5 | 6.0.5 | Reads `policy.yaml`. Version 6 removed the default loader, so the code calls `yaml.safe_load` |
| langgraph | 1.3.5 | 1.3.5 | The case graph. `StateGraph` merges a `TypedDict`. A plain `dict` replaced the whole state |
| langgraph-checkpoint-sqlite | 3.2.0 | 3.2.0 | `SqliteSaver.from_conn_string` is a context manager. `setup()` creates `checkpoints` and `writes`, and sets WAL. One connection, with a lock. `LANGGRAPH_STRICT_MSGPACK` is read when the serializer imports, so `app/graph.py` sets it before that import |
| pydantic | 2.14.4 | 2.14.4 | Came in with LangGraph. The email draft is checked with `model_validate` |
| fastapi | 0.168.3 | 0.168.3 | The console. `TemplateResponse` takes the request first |
| uvicorn | 0.58.0 | 0.58.0 | `python -m uvicorn app.web:app` |
| jinja2 | 3.1.6 | 3.1.6 | Templates in `app/templates`. Auto-escapes HTML |

## Not installed yet

Pin these when the phase that needs them starts. Read the installed package's own signature before writing a call. A snippet from 2024 is not a source.

| Package | PyPI, 19 Dec 2026 | Requires | Use |
|---|---|---|---|
| openai | 3.74.1 | Python ≥ 3.10 | Not installed. The working call is plain HTTP to `/chat/completions`, the same request that returned 200 in `saved/llm_primary.json` |
| agentmail | 2.0.33 | Python ≥ 3.10 | Official client. The inbox check used HTTP directly and got 200. The mail module can use this package |
| svix | 2.11.2 | Python ≥ 3.10 | Only if we switch to AgentMail's polling webhook. Not used now |

## AgentMail, from their docs and this account

- Base URL used: `https://api.agentmail.to`.
- List: `GET /v0/inboxes/{inbox_id}/messages`. Returned 200, count 0.
- Send: `POST /v0/inboxes/{inbox_id}/messages/send` with `to`, `subject`, and `text`. The 200 body is `message_id` and `thread_id`. Docs: https://docs.agentmail.to/api-reference/inboxes/messages/send.mdx
- Send stays behind the allowlist and a daily cap of 50. The account page allows 100 a day and 3,000 a month. The rate-limits doc says 100 a day and no monthly cap. The code follows the tighter daily number. An unverified agent can only send to the account's own address.
- A webhook they POST to us needs a public URL. We do not use one. See D-015.

## Crustdata prices, from this key's headers

See `docs/API_NOTES.md`. Identify 0.2, enrich 2, person search 0.23 per result when work history is requested, person enrich 1. The day plan that uses those numbers is in `docs/DATA_AND_CREDITS.md`.
