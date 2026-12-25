---
name: repository-index-maintenance
description: Keep the curated {{PROJECT_NAME}} indexes (ARCHITECTURE.md, TECHNOLOGY.md, NAVIGATION.md, README.md) aligned with the codebase after commits, pulls, or structural changes. Use after a git pull lands new commits, after adding/removing a module or layer, after dependency/CI/deploy changes, or when a curated index no longer matches reality.
---

# Repository Index Maintenance

Generated layers (`KEYWORD-INDEX.md`, `SYMBOLS.md`, `repository-index.yaml`) are
rebuilt by `scripts/generate_index.py` and the pre-commit hook. This skill is the
discipline for the **curated** layers you must keep true.

## Checklist

```
- [ ] Detect what changed (git log/diff since ORIG_HEAD or git status)
- [ ] Route each fact to a curated layer (or none if it is just a symbol)
- [ ] Apply additive, lean updates
- [ ] Regenerate: python scripts/generate_index.py [--staged]
- [ ] Verify: --check clean, references resolve, no em-dashes
- [ ] Report what changed
```

## Routing

| Fact | Curated layer |
|---|---|
| New layer / flow / boundary / invariant / entrypoint | `ARCHITECTURE.md` |
| New framework / major dep / data store / build/CI/deploy | `TECHNOLOGY.md` |
| New task/concept worth routing | `NAVIGATION.md` |
| Layer set changed | `README.md` |
| Exact symbol only (class/fn/route/tool/env) | none - generated |

Curated files are orientation, not inventory. Use `-`, never em-dashes.

## Verify

```text
python scripts/generate_index.py --check
python scripts/generate_index.py --staged --check   # pending commit
```
