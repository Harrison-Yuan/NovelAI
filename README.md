# NovelAI

> AI-powered novel writing engine. One LLM agent + 8 atomic tools solve context memory, token cost, writing quality, and model unreliability for Chinese web novel (网文) creation.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/python-3.12+-blue.svg)](https://www.python.org/downloads/)
[![LangGraph](https://img.shields.io/badge/LangGraph-Ready-important)](https://github.com/langchain-ai/langgraph)
[![DeepSeek](https://img.shields.io/badge/LLM-DeepSeek%20V4-green)](https://deepseek.com)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](#contributing)

---

## Features

- **Single Agent + Tool Loop** — One LLM autonomously calls 8 atomic tools, no hardcoded intent routing, no multi-agent overhead
- **Context Budget Management** — L1 sliding window → L2 Flash LLM distillation → Handoff protocol. Never lose track of a 50-chapter story arc
- **Task Anchoring** — Periodic re-anchoring prevents LLM attention drift across long tool chains
- **Writing Rule Engine** — JSON-driven rule injection by phase/chapter/genre/tension. Add new rules without code changes
- **L1 Structured Extraction** — One LLM call per chapter extracts events, entities, conflicts, and foreshadowing into structured data
- **Human-in-the-Loop** — `ask_user` via LangGraph `interrupt()` pauses execution for user approval at planning, drafting, or review stages
- **Token Economics** — Prompt caching optimized, System Prompt compressed 69%, `edit_file` saves 97% output tokens over full rewrites, tool result smart truncation
- **Model Unreliability Compensation** — Fake tool call XML recovery, response sanitization, round budget awareness with graceful degradation

---

## Architecture Overview

```
LangGraph Graph (2 nodes):

  START → agent_node (LLM + 8 atomic tools, ≤20 rounds) → END

Tools: read_file | write_file | edit_file | glob | grep | search | extract_chapter_l1 | ask_user
```

See [ARCHITECTURE.md](ARCHITECTURE.md) for the complete deep dive — context memory pipeline, token cost engineering, rule engine design, data flywheel, and all technical trade-offs.

---

## Quick Start

### Prerequisites

- Python 3.12+
- Node.js 18+
- [uv](https://github.com/astral-sh/uv) (Python package manager)
- DeepSeek API key (or compatible OpenAI API key)

### Backend (running model calls locally = two processes)

> ⚠️ **This section describes the current code, not the target shipping shape.** Decision ① was
> reversed on 2026-10-14 in favour of **BYOK — the user fills in their own DeepSeek key in the app
> and the desktop talks to the vendor directly**; platform-billed inference is deferred to a later
> tier. Once that lands, everything below ("two processes + sign a token locally + point auth back at
> localhost") **goes away** — no second process to start, no login state to hand to anyone. Until
> then the code is still gateway-shaped and these are the steps that work. Rationale and the new
> build order (b1–b5) live in [docs/launch-checklist.md](docs/launch-checklist.md) (v3.0, L0-2).

In the `desktop` role the inference gateway is the **only** egress (old decision ①: the platform owns
the vendor keys, they never ship inside the app). So a local run needs two processes: a gateway
(holds the vendor key) and the desktop backend (project files, auth, what the frontend talks to).

```bash
cd backend
uv sync
cp .env.example .env      # put DEEPSEEK_API_KEY here
                          # ⚠️ it only takes effect for `AINOVEL_ROLE=gateway`.
                          # A desktop-role process never falls back to it — a missing gateway URL
                          # is a hard error, by design.

# terminal 1: the inference gateway
#   `gateway` + development ENV refuses to start (dev auth is "any Bearer counts", and this
#   process holds the platform's keys), so run it as production even locally.
AINOVEL_ROLE=gateway ENV=production \
  .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 18889

# terminal 2: the desktop backend (Electron starts it on 18888; match that port)
AINOVEL_GATEWAY_URL=http://127.0.0.1:18889 \
  .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 18888
```

Both processes must share the **same `SECRET_KEY` and the same sqlite file** (default:
`~/.novelai/novelai.db`): the gateway validates a token minted locally for a local user, which
means it has to verify the signature *and* find that row in `users`. (The postgres string in
`AINOVEL_DATABASE_URL` is not read in the sqlite mode — don't be misled by it.)

Get a usable token with one request:

```bash
curl -s -X POST http://127.0.0.1:18888/api/auth/register \
  -H 'Content-Type: application/json' \
  -d '{"email":"dev@local.test","password":"dev-pass-123"}'   # use /api/auth/login if it exists
```

Put the returned `access_token` into `localStorage.authToken` in Electron devtools — `client.ts`
attaches it to every request. To check the chain end to end, this is enough:

```bash
curl -s http://127.0.0.1:18888/api/models -H "Authorization: Bearer <access_token>"
# expect "availability": "fresh" plus the aliases the platform actually configured
# (availability is answered by the platform, not guessed from the local table)
```

**One last step** (without it, model calls inside the app get 401): the token the desktop app holds
was signed by *whichever server it logged in against*, and this local gateway cannot verify a JWT
signed by a different symmetric key (HS256 — verifying and issuing are the same secret). For local
development, point auth at the local backend too:

```bash
# frontend-electron/.env
VITE_API_BASE_URL=http://localhost:18888
VITE_AUTH_API_BASE_URL=http://localhost:18888   # auth served by this backend as well
VITE_WEB_BASE_URL=http://localhost:18888        # it also serves the /device authorize page
```

Then pick "browser authorization" in the login dialog and approve with the account you registered
above. The app now carries a token the local gateway recognizes — the device flow endpoints
(`/api/auth/device`, `/device/authorize`, `/device/token`) are all registered locally, and
`GET /device` was measured to return 200.

⚠️ This solves the **development shape** only. In production the login endpoint and the gateway are
both cloud and share one issuance — "a cloud token doesn't open the local gateway" is not a bug to
fix, it is evidence that the two shapes are correctly separate. What is genuinely still owed is
L0-3: the local backend's development-mode shortcut ("anything after Bearer counts as logged in")
must not exist in a shipped desktop build.

🪞 One boundary that is easy to get wrong (measured): the **desktop backend** runs with `ENV: 'dev'`
hard-coded by Electron, where auth is "a Bearer header is enough", so every token resolves to the
same **mirror user** (`local@local.dev`) — in front of that backend two people are one person.
The **gateway process**, however, must start as `production` (`gateway + development` refuses to
boot) and verifies signatures for real: measured, tokens for alice and bob are logged there as
`user=2` and `user=3`, and a garbage token gets 401.
⇒ "Bill per person" and "quota per person" (checklist 3d / 3e) live on the gateway side and
**are testable locally**; only the logic hanging off the desktop backend's `current_user.id`
gets flattened.

### Frontend (Desktop App)

```bash
cd frontend-electron
npm install
cp env.example .env
# Electron spawns the backend with `...process.env` (backend-manager.js:75-81), so exporting the
# gateway URL in this shell is enough — no code change needed:
AINOVEL_GATEWAY_URL=http://127.0.0.1:18889 npm run dev   # starts Electron with HMR
```

---

## Project Structure

```
novelai/
├── backend/
│   └── app/
│       ├── langgraph_agent/       # Agent loop, context compaction, rule engine
│       │   ├── nodes/agent_node.py
│       │   ├── message_compactor.py
│       │   ├── context_assembler.py
│       │   └── writing_rule_engine.py
│       ├── tools/atomic/          # 8 atomic tool implementations
│       ├── services/             # Business services (summary, search, world bible, knowledge graph)
│       ├── llm/                  # LLM provider, prompt cache, response cleaner, token tracker
│       └── api/endpoints/        # 30+ REST + WebSocket + SSE endpoints
├── frontend-electron/            # Electron + React + TypeScript + TipTap editor
├── docs/                         # Documentation
└── ARCHITECTURE.md               # Deep technical architecture analysis
```

---

## Tech Stack

| Component | Choice |
|-----------|--------|
| Agent Framework | LangGraph (2-node graph) |
| LLM | DeepSeek V4 (Pro / Flash), OpenAI GPT-4o |
| Backend | Python 3.12+, FastAPI, uv |
| Retrieval | Chapter full-text keyword search (no index to go stale) |
| Graph DB | Kuzu (embedded) |
| Frontend | Electron 33, React 18, TypeScript, TipTap |
| Auth | Casdoor OAuth2 + JWT |
| Payments | Alipay, WeChat Pay, Stripe |
| Storage | SQLite (desktop) / PostgreSQL (server) + MinIO |

---

## Key Principles

- **UX before visuals** — Every UI/feature change must reduce cognitive load, difficulty, and button count ("did the user have to think/click less?"). Design tokens are secondary. See `DESIGN_STANDARD.md` §1 「极致用户体验」.
- **Minimize round count, not tool calls** — Each round = one LLM API call = cost. Every tool call is a judgment call for the LLM, not a pre-scripted instruction.
- **Atomic tools, not agents** — 8 tools are enough. Adding more increases LLM selection cost with diminishing returns.
- **Data before inference** — L1 structured extraction means the LLM reads a 300-token summary instead of a 3000-token chapter.
- **Fail gracefully** — Round limit reached? Output what's done + ask if user wants to continue. Never leave the user with "processing timeout".

---

## Contributing

Contributions are welcome. Please open an issue first to align on scope, then submit a PR.

Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/): `type: summary`, where `type` is one of `feat` / `fix` / `refactor` / `docs` / `chore` / `perf`.

---

## License

MIT License. See [LICENSE](LICENSE) for details.
