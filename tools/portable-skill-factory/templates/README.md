# {{PROJECT_NAME}} Repository Index

Index-of-indexes. Read layers top-down and stop as soon as you have what you need.

## Decision tree

- "How does X work / where does it fit?" -> `ARCHITECTURE.md`
- "What stack / how do I run it?" -> `TECHNOLOGY.md`
- "Where do I change X? which files does Y touch?" -> grep `NAVIGATION.md`
- "Exact symbol / route / tool / env var?" -> grep `KEYWORD-INDEX.md`, then `SYMBOLS.md`
- "Full file inventory / per-file hash?" -> `repository-index.yaml` (never read whole)

## Layers

| Layer | File | Curated/Generated |
|---|---|---|
| 1 | `ARCHITECTURE.md` | Curated |
| 1 | `TECHNOLOGY.md` | Curated |
| 2 | `NAVIGATION.md` | Curated |
| 3 | `KEYWORD-INDEX.md` | Generated |
| 4 | `SYMBOLS.md` | Generated |
| 5 | `repository-index.yaml` | Generated |

Generated files: rebuild with `python scripts/generate_index.py`. Never hand-edit.
