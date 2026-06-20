# Contributing to NovelAI

Thanks for your interest in contributing! This project is early-stage and every contribution — bug report, feature suggestion, or pull request — makes a difference.

## How to Contribute

### 1. Issues

- **Bug reports**: Include steps to reproduce, expected behavior, actual behavior, and relevant logs.
- **Feature requests**: Describe the problem you're solving, not just the feature you want.
- **Questions**: Use [Discussions](https://github.com/cosvast/novelai/discussions) (once enabled).

### 2. Pull Requests

1. Fork the repository.
2. Create a feature branch: `git checkout -b feat/my-feature`
3. Make your changes.
4. Run tests: `cd backend && uv run pytest` (if applicable).
5. Commit with [Conventional Commits](https://www.conventionalcommits.org/):
   - `feat:` — new feature
   - `fix:` — bug fix
   - `perf:` — performance improvement
   - `docs:` — documentation
   - `refactor:` — code restructuring
   - `chore:` — tooling, dependencies, CI
6. Push and open a PR.

### 3. Development Setup

```bash
cd backend
uv sync
cp .env.example .env   # add your DEEPSEEK_API_KEY
./start-dev.sh
```

## Guidelines

- **Keep it focused** — One change per PR. Avoid refactoring unrelated code.
- **No AI-generated PRs** — If you used AI to write your contribution, disclose it in the PR description.
- **Respect the architecture** — The single-agent + atomic-tool design is intentional. Don't propose multi-agent overlays without a discussion first.

## Code of Conduct

This project follows the [Contributor Covenant](CODE_OF_CONDUCT.md). Be respectful, assume good faith, and help us build a welcoming community.
