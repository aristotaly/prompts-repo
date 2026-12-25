---
name: repository-index
description: Reads and maintains the {{PROJECT_NAME}} repository indexes for architecture, technologies, files, symbols, routes, and tools. Use at the start of repository exploration, when locating implementation code, after structural or dependency changes, and whenever preparing a Git commit.
---

# Repository Index

Layered indexes under `{{OUT_DIR}}` let you orient and locate code without
recursively reading the repo. Read layers top-down and stop early.

## The layers

| Layer | File | Use it for |
|---|---|---|
| 1 | `ARCHITECTURE.md` | concept -> layer, data flow, invariants |
| 1 | `TECHNOLOGY.md` | stack, dependencies, commands |
| 2 | `NAVIGATION.md` | task/concept -> files to open |
| 3 | `KEYWORD-INDEX.md` | exact symbol/route/tool/env -> file (grep-first) |
| 4 | `SYMBOLS.md` | file -> its public symbols |
| 5 | `repository-index.yaml` | full inventory (layer, language, size, hash) |

`README.md` is the index-of-indexes with a decision tree.

## Companion skills

- `repository-index-maintenance` - keep curated layers true.
- `design-authoring` - write a design/impact doc.
- `risk-review` - enumerate failure paths.
{{OPTIONAL_CONCEPT_MAP_LINE}}

## Start every task

1. Concept question -> `ARCHITECTURE.md` (+ `TECHNOLOGY.md`).
2. "Where do I change X?" -> grep `NAVIGATION.md`.
3. Exact identifier -> grep `KEYWORD-INDEX.md`, then `SYMBOLS.md`.
4. Full inventory only -> `repository-index.yaml` (never read whole).
5. Verify in source before editing; indexes are navigation aids.

## After code changes

```text
python scripts/generate_index.py
```

Deterministic; writes only on change. Never hand-edit generated files. The
pre-commit hook runs `--staged` and stages the generated files automatically;
install it once with `python scripts/install_hook.py`.
