---
name: repo-index-factory
description: Bootstrap a layered, agent-readable repository index system and a matching set of per-repo skills for ANY project. Use when a repo has no agents-output/repository-index/ layered indexes, when the user asks to "set up repo indexes / index skills / make this repo agent-friendly", or when porting the Math Exam Studio indexing pattern to a new codebase. Produces curated + generated index layers, a deterministic generator, a pre-commit hook, CI validation, and tailored skills (index reader, index maintenance, design authoring, risk review, concept map).
---

# Repository Index Factory

A portable meta-skill: given a repository, it stands up the same layered indexing
system used in Math Exam Studio, then generates a per-repo skill set adapted to the
project's stack. Prefer this over hand-writing indexes/skills per project.

## Why layered indexing

Agents work best with **progressive disclosure**: high-level curated files for
orientation, generated files for exact `grep`-first lookup. An agent reads only the
layer it needs and stops. Never make an agent read the whole codebase (or a huge
YAML) for a narrow task.

## The layer model (target output)

Create these under `agents-output/repository-index/`:

| Layer | File | Curated/Generated | Purpose |
|---|---|---|---|
| 1 | `ARCHITECTURE.md` | Curated | concept → layer, data flow, invariants, entrypoints |
| 1 | `TECHNOLOGY.md` | Curated | stack, deps, commands, build/CI/deploy |
| 2 | `NAVIGATION.md` | Curated | task/concept → files to open |
| 3 | `KEYWORD-INDEX.md` | Generated | exact symbol/route/tool/env → file (grep-first) |
| 4 | `SYMBOLS.md` | Generated | file → public symbols; API/tool catalog |
| 5 | `repository-index.yaml` | Generated | full inventory (layer, language, size, hash) |
| - | `README.md` | Curated | index-of-indexes + decision tree |

Generated files are rebuilt deterministically; curated files hold human judgment.

## Bundled resources (in this skill folder)

- `resources/generate_index.py` - config-driven, repo-agnostic generator. Reads
  `.repo-index.toml` at the target repo root; writes the generated layers.
- `resources/pre-commit` - hook that runs the generator `--staged` and stages output.
- `resources/install_hook.py` - installs the hook into `.git/hooks` (no git config change).
- `templates/` - fill-in templates for curated indexes and each per-repo skill.

Copy resources into the target repo (e.g. `scripts/`) rather than referencing this
skill folder at runtime, so the repo is self-contained.

## Workflow

### Step 1: Understand the target repo

Detect the stack and structure (use the `explore` subagent for large repos):
- Languages/frameworks, source roots (`src/`, `app/`, `web/src/`, ...).
- Entrypoints (servers, CLIs, workers), HTTP routes, RPC/MCP tools.
- Dependency manifests, CI files, deploy config.
- Directories that are data/build artifacts to **skip** (node_modules, venvs,
  caches, builds, datasets, vector stores).
- The **non-negotiable invariants** of the codebase (the rules a change must never
  break). These are the heart of ARCHITECTURE.md and the risk skill.

### Step 2: Write `.repo-index.toml`

Config drives the generator so it stays repo-agnostic. Example:

```toml
[index]
out_dir = "agents-output/repository-index"

# Directories/prefixes to never index (data, builds, caches, deps).
skip_prefixes = [".git/", ".venv/", "node_modules/", "dist/", "build/", "data/"]

# Extra text suffixes beyond the built-in defaults.
extra_text_suffixes = []

# Map a top-level path prefix to a human "layer" label for the inventory.
[index.layers]
"src/api" = "http-api"
"src/core" = "domain"
"web/src" = "web-app"
"scripts" = "tooling"
```

### Step 3: Drop in the generator, hook, installer

Copy `resources/generate_index.py`, `resources/pre-commit`,
`resources/install_hook.py` into the repo (typically `scripts/` +
`.githooks/pre-commit`). Adjust the hook's staged file list if the out_dir differs.

Run once:

```text
python scripts/generate_index.py
python scripts/install_hook.py
```

### Step 4: Author the curated layers

Use `templates/ARCHITECTURE.md`, `templates/TECHNOLOGY.md`,
`templates/NAVIGATION.md`, `templates/README.md`. Fill from Step 1. The curated
files are lean orientation, not inventory - don't restate what generated files list.

### Step 5: Generate the per-repo skills

For each `*.SKILL.md` template in `templates/skills/`, create
`.cursor/skills/<name>/SKILL.md` in the target repo, replacing `{{PLACEHOLDERS}}`:

| Template | Produces | Adapt by |
|---|---|---|
| `repository-index.SKILL.md` | index reader | out_dir, layer names |
| `repository-index-maintenance.SKILL.md` | curated-layer maintenance | generator command, out_dir |
| `design-authoring.SKILL.md` | design/impact docs | repo invariants + change-impact map |
| `risk-review.SKILL.md` | failure-path review | repo domain prefixes + recurring gaps |
| `concept-map.SKILL.md` | domain/impact map | only if the repo has a domain model/ontology; else skip |

Always tailor `design-authoring` and `risk-review` to the repo's real invariants
and failure modes from Step 1 - a generic skill is far less useful than a
stack-specific one. Skip `concept-map` for repos with no domain knowledge graph.

### Step 6: Wire CI and README

- Add an index-freshness check to CI: run the generator `--staged --check` (or
  `--check`) and fail if it would change files.
- Add a short "Repository indexes" setup note to the repo README pointing to
  `install_hook.py` and the generator.

### Step 7: Validate

```text
python scripts/generate_index.py --check         # worktree
python scripts/generate_index.py --staged --check # pending commit
```

Confirm no em-dashes in curated files, references resolve, and every created
`SKILL.md` has valid front matter (`name`, `description`).

## Skill authoring rules (applies to every generated skill)

- Front matter: `name` (kebab-case, unique) and a `description` that states **what
  it does + explicit "Use when..." triggers**. Cursor routes on the description.
- Keep the body scannable: tables, checklists, short imperative steps.
- Cross-link sibling skills so the agent can hand off.
- Use `-`, not em-dashes. Add the project's AI-generated markers if its rules
  require them (check `.cursor/rules/` / `AGENTS.md`).
- Keep instructions grounded in real symbols/paths; verify a few before shipping.

## Maintenance

When the target repo's structure changes, the generated layers update via the hook;
the curated layers and skills are updated by the repo's own
`repository-index-maintenance` skill. This factory is only for **initial setup** or
**re-scaffolding**, not routine upkeep.
