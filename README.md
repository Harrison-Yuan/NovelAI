# NovelAI

> AI-powered novel writing engine. One LLM agent + 8 atomic tools solve context memory, token cost, writing quality, and model unreliability for Chinese web novel (网文) creation.

**How it differs from most web-novel editors**: they keep the manuscript on their servers and stop at "select a passage, continue it once" — here the manuscript and your own model key never leave your machine (nothing goes through our servers), and the AI is a local agent that first reads your book chapter by chapter into structure (events, entities, conflicts, foreshadowing) before it writes, so every change it makes to a draft is a proposal waiting for you to accept it.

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
- **Writing Rules, Read On Demand** — `read_file("rules/*.json")` via the refs/rules whitelist; the model pulls the rule set for the chapter it is writing, and the tool loop says so when a prose write happens with none read this turn (auto-injection by phase/genre/tension was retired — see ARCHITECTURE.md §5.3 and docs/harness-alignment.md §E6)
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

### Backend (one process)

Model calls use **BYOK**: your own DeepSeek key, the desktop backend talks to the vendor directly,
**not through any server of ours**. So a local run is a single process — no second process to start
and no key to put in `backend/.env`.

```bash
cd backend
uv sync
cp .env.example .env      # there is no model-key entry in here any more
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 18888
```

The model key lives in a **machine-level** config file (deliberately a different thing from the
work library: exporting, backing up or sharing a novel never carries the key with it).
You fill it in **from the app** — click "配置模型 key" (the button on the first screen, or the entry
in the user menu at the top right); pasting a key triggers a real verification request right there.
No restart, no file to edit:

```bash
# it lands in ~/.novelai/model_config.json (0600), but you do not have to write it by hand
{
  "version": 1,
  "providers": {
    "deepseek": { "api_key": "sk-your-key" }
  }
}
```

> Hand-editing still works (no restart needed), but prefer the UI: that input box sends one real
> request and turns the vendor's rejection into a plain sentence per bucket (key rejected / out of
> balance / rate limited / unknown model / network). Rationale and the build order live in
> [docs/launch-checklist.md](docs/launch-checklist.md) (v3.0–v3.2, L0-2).

One request is enough to check the chain:

```bash
curl -s http://127.0.0.1:18888/api/models -H "Authorization: Bearer <access_token>"
# expect "availability": "ready" plus the aliases under a provider that has a key.
# "unconfigured" + reason "no_model_key" = that file does not exist yet;
# reason "config_unreadable" = it exists but could not be parsed. These are kept apart on purpose.
```

Get `<access_token>` from the local register endpoint (under `ENV=development` the desktop backend
trusts any Bearer — see checklist L0-3):

```bash
curl -s -X POST http://127.0.0.1:18888/api/auth/register \
  -H 'Content-Type: application/json' \
  -d '{"email":"dev@local.test","password":"dev-pass-123"}'   # use /api/auth/login if it exists
```

> Everything this section used to teach — "start an `AINOVEL_ROLE=gateway` process, point
> `VITE_AUTH_API_BASE_URL` back at localhost, run the device flow" — went away with decision ①
> being reversed on 2026-10-14 (platform key → BYOK); the desktop-side gateway leg has been deleted
> from the code too. A README that has to explain *why there are two processes* is a symptom of the
> wrong route; that lesson is recorded in checklist v3.0.

🪞 One boundary that still holds (measured): the **desktop backend** runs with `ENV: 'dev'`
hard-coded by Electron, where auth is "a Bearer header is enough", so every token resolves to the
same **mirror user** (`local@local.dev`) — in front of that backend two people are one person.
Under BYOK this no longer blocks model calls (the egress needs the locally configured model key,
not "who is running"), but it stays on the L0-3 bill: a shipped desktop build must not keep
that shortcut.

### Frontend (Desktop App)

```bash
cd frontend-electron
npm install
cp env.example .env
npm run dev   # starts Electron with HMR; it spawns the backend itself, no gateway URL to configure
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
