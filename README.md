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

### Backend

```bash
cd backend
uv sync
cp .env.example .env    # set your DEEPSEEK_API_KEY
./start-dev.sh           # starts on http://localhost:8000
```

### Frontend (Desktop App)

```bash
cd frontend-electron
npm install
cp env.example .env
npm run dev              # starts Electron with HMR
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
