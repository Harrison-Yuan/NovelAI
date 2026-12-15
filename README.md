# 神作 (NovelAI)

> **Write 50 chapters in, and the AI still remembers the foreshadowing from chapter one.**
> A local-first desktop writing studio for AI-assisted web fiction — your manuscript never leaves your machine, your model key stays yours, and every edit waits for your approval.

English | [简体中文](README_CN.md)

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-blue.svg)](#desktop-app)
[![Backend](https://img.shields.io/badge/backend-Python%203.12%20%2B%20FastAPI-3776AB.svg)](backend)
[![Frontend](https://img.shields.io/badge/frontend-Electron%20%2B%20React%20%2B%20TypeScript-61DAFB.svg)](frontend-electron)
[![Local-first](https://img.shields.io/badge/local--first-BYOK%20%C2%B7%20no%20cloud%20manuscripts-brightgreen.svg)](#why-novelai)

---

## Why NovelAI

Most writing tools keep your manuscript on their servers and stop at "select a passage, continue once". NovelAI flips it:

- **Local-first**: chapters, story bible and version history stay on your machine (plain files + local SQLite under `~/.novelai`). Nothing is uploaded to our servers.
- **Bring your own key (BYOK)**: DeepSeek, OpenAI or any OpenAI-compatible endpoint. Your key lives only in a machine-level file (`model_config.json`, mode `0600`); the app talks to the vendor directly.
- **Reads the book before it writes**: the agent turns the whole manuscript into structured memory — characters, lore, conflicts, foreshadowing, outline, chapter index — before drafting or editing.
- **Every edit is reviewable**: AI changes to prose appear as diffs and a change ledger; accept or reject each change, with a version snapshot on every save.

---

## Features

### Agent Desk: ask while you write

- Single-agent tool loop with WebSocket / SSE streaming, task lists, sub-tasks and background jobs
- Reads and writes prose, searches chapters, queries and edits the story bible, explores character relationships, runs structural analysis, and pulls writing references
- Session history, event-sourced transcript, token usage stats
- Instant model verification: paste a key and the app sends one real request, translating vendor rejections into plain-language reasons

### Story Bible: long-form memory that holds

- **Characters, lore, conflicts and foreshadowing** in one place; relationships and factions are queryable by the agent
- Book indexing proposes candidate entries from chapters for you to **adopt or ignore**; your adoption marks decide what the agent may cite
- **Outline canvas**: scene cards, act/chapter lanes, causal edges, chapter tags, undo/redo, search, minimap, shortcuts and a template library
- **Book-wide index**: per-chapter L1 / LN structured summaries, coverage progress and gap list; projections are always recomputable from prose
- Chapter full-text keyword search — no stale index to drift from the text

### Editor: built for real writing

- TipTap / ProseMirror editor with tabs, multiple windows and a virtual chapter list
- **Change ledger**: see exactly what the AI changed, line by line, and accept or reject each item
- **Version history**: source-tagged snapshots, diffs and rollback
- External-edit detection; baseline-checked saves (409) so a stale tab never overwrites new prose
- Punctuation pairing repair, command palette, search & replace, word count, themes

### Import and continue

- Start a new work, or import an existing novel: preview the split chapters, then rebuild character state, timeline and foreshadowing context — and keep writing

### Desktop app

- Cross-platform: Windows, macOS (Intel and Apple Silicon), Linux
- Bundles the local backend (PyInstaller) and supports in-app auto-update
- Optional sign-in via WeChat QR or browser device authorization (for the community and licensing)

### Community (optional)

- An in-app creator community for discussion, feedback and suggestions

---

## Quick Start

### Download

Get the installer from [https://www.cosvast.com](https://www.cosvast.com).

### Run from source

Requirements: Python 3.12+, Node.js 18+, pnpm 10+, [uv](https://github.com/astral-sh/uv)

```bash
pnpm setup    # first time: install desktop deps + sync backend venv
pnpm dev      # start Vite + Electron + local backend
```

If the process exits immediately with `3221225477` and no window appears, Chromium sandbox cannot start in this restricted environment (VM / remote desktop / container). Use:

```bash
pnpm dev:nosandbox
```

Run one side only:

```bash
pnpm dev:frontend   # Vite + Electron only
pnpm dev:backend    # backend only (uvicorn --reload)
```

### Configure a model key

Click **Configure model key** on the first screen or in the user menu. Pasting a key triggers a real verification request right away — no restart needed. You can also edit `~/.novelai/model_config.json` (mode `0600`):

```json
{
  "version": 1,
  "providers": {
    "deepseek": { "api_key": "sk-your-key" }
  }
}
```

### Where your data lives

| Platform | Default directory |
|---|---|
| macOS / Linux | `~/.novelai` |
| Windows | `%LOCALAPPDATA%\.novelai` |

Override with `AINOVEL_USER_DATA_DIR`. Model keys are stored in a separate machine-level file and are never exported or backed up with a work.

---

## Architecture

```mermaid
flowchart LR
    UI["Electron desktop<br/>React + TypeScript + TipTap"] -->|HTTP / WebSocket / SSE<br/>127.0.0.1:18888| API["Local FastAPI backend<br/>Python 3.12"]
    API --> AGENT["Single-agent tool loop<br/>tasks · sub-tasks · jobs"]
    API --> DATA["Story bible · Outline canvas<br/>chapter index projections"]
    API --> LLM["LLM client<br/>BYOK, direct to vendor"]
    API --> STORE[("~/.novelai<br/>manuscript files + SQLite")]
```

The cloud only handles optional accounts, community and licensing endpoints — **no manuscripts, no model keys**.

### Project layout

```
novelai/
├── backend/                 # FastAPI + agent runtime + toolset
│   ├── app/langgraph_agent/ # agent loop, context compaction, event log
│   ├── app/tools/           # atomic / knowledge / web tools
│   ├── app/services/        # chapters, story bible, indexing, quality checks
│   └── app/api/endpoints/   # REST + WebSocket + SSE
├── frontend-electron/       # Electron + React + TypeScript + TipTap
├── docs/                    # behavior contracts, scenarios, architecture ledger
├── scripts/                 # build, release, gates
└── ARCHITECTURE.md          # architecture and engineering decisions
```

### Tech stack

| Component | Choice |
|---|---|
| Desktop | Electron 33, React 18, TypeScript, Vite, TipTap 2, Tailwind CSS, Zustand |
| Backend | Python 3.12, FastAPI, SQLAlchemy, SQLite (local) / PostgreSQL (server accounts) |
| Agent | Custom single-agent tool loop, WebSocket + SSE streaming |
| Models | BYOK: DeepSeek, OpenAI, custom OpenAI-compatible endpoints |
| Search & index | Chapter full-text keyword search + recomputable L1 / LN structured projections |
| Packaging | electron-builder + PyInstaller, native GitHub Actions builds per platform |
| Auth | Self-hosted JWT; WeChat Open Platform QR login, RFC 8628 device authorization |
| License | MIT |

---

## Documentation

- [Creation scenarios and invariants](docs/creation-scenarios.md)
- [Agent behavior rules](docs/agent-rules.md)
- [Outline canvas guide](docs/outline-canvas-guide.md)
- [Where data lives](docs/data-sources.md)
- [Backend guardrails](docs/backend-guardrails.md)
- [Architecture and engineering decisions](ARCHITECTURE.md)
- [Launch checklist](docs/launch-checklist.md)

---

## Contributing

Issues and PRs are welcome. Please open an issue to align on scope first.

Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/): `type: summary`, where `type` is `feat` / `fix` / `refactor` / `docs` / `chore` / `perf`.

Run the backend test suite before submitting:

```bash
cd backend && .venv/bin/python -m pytest -q -rsf -p no:randomly
```

If this project helps you, consider giving it a star.

---

## License

[MIT License](LICENSE)
