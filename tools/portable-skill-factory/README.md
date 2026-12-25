# Portable Skill Factory

A portable [Cursor Agent Skill](https://docs.cursor.com) that bootstraps a
**layered, agent-readable repository index system** and a matching set of
**per-repo skills** for _any_ codebase. Instead of hand-writing indexes and skills
for every project, you run one meta-skill and it scaffolds everything, adapted to
the target repo's stack.

## OKF capabilities

The [`okf-capabilities` skill](skills/okf-capabilities/SKILL.md) helps coding agents
get oriented in an application and pick up earlier decisions across chats. Both
agents use the same versioned Open Knowledge Format (OKF) wiki in the project.
A feature index leads to capability cards, which point to code, tests, and
decision records.

![Two agent conversations connected through a versioned OKF wiki](docs/okf-agent-flow.gif)

### Install once for all projects in a client

Clone this repository and copy the entire `skills/okf-capabilities` folder
(including `templates/`) to your client's user-level skills directory.
For Codex, that is `~/.agents/skills/okf-capabilities`.

**macOS/Linux (Codex):**

```bash
git clone https://github.com/kfirs/portable-skill-factory.git
cd portable-skill-factory
mkdir -p ~/.agents/skills
cp -R skills/okf-capabilities ~/.agents/skills/
```

**Windows PowerShell (Codex):**

```powershell
git clone https://github.com/kfirs/portable-skill-factory.git
Set-Location portable-skill-factory
New-Item -ItemType Directory -Force "$HOME/.agents/skills" | Out-Null
Copy-Item -Recurse -Force "./skills/okf-capabilities" "$HOME/.agents/skills/"
```

For Cursor, use its user-level `~/.cursor/skills/` instead. For Claude Code, use
`~/.claude/skills/` and invoke `/okf-capabilities` (see below). Each separate
machine or cloud environment needs its own install. If Codex lists both a project copy
and the user-level copy, they are separate skills; pick the project copy when
you want its project-specific entry point.

Run `$okf-capabilities` in Codex, or `/okf-capabilities` in Claude Code, with
the intended project open. It follows that
project's own wiki and validation rules, and does not create a wiki unless the
task calls for it. To onboard a repository, adapt the [starter AGENTS.md](templates/AGENTS.md)
with its actual index and validator. Clients that cannot load installed skills
can still follow those checked-in instructions. For one-repo distribution, put
the entire skill folder under that repository's skill directory instead.

The shared workflow asks agents to verify current code, update affected cards in
the same PR (including behavior introduced by new files), avoid churn when no
rule changed, and record the result in the PR summary. Start with the
[capability card template](skills/okf-capabilities/templates/card.md) if the
project is adopting OKF for the first time.

### Claude Code

Use the same skill folder; there is no separate Claude-specific copy to maintain.
After cloning this repo, run from the clone:

**macOS/Linux:**

```bash
mkdir -p ~/.claude/skills
cp -R skills/okf-capabilities ~/.claude/skills/
```

**Windows PowerShell:**

```powershell
New-Item -ItemType Directory -Force "$HOME/.claude/skills" | Out-Null
Copy-Item -Recurse -Force "./skills/okf-capabilities" "$HOME/.claude/skills/"
```

Start Claude Code in the project you want to work on and enter
`/okf-capabilities`. Try: `/okf-capabilities Find the relevant wiki card and
verify it against the current code.` For a repo-wide install, commit the full
skill folder under `.claude/skills/okf-capabilities/` instead. The personal
folder covers projects on that machine, not Claude Code cloud sessions.
See [Claude Code's skill locations](https://code.claude.com/docs/en/skills#where-skills-live).

Keep project conventions in one place. If your Claude Code setup does not
automatically load the repo's `AGENTS.md` and you want that guidance even
before invoking the skill, add a single line, `@AGENTS.md`, to the
**root** `CLAUDE.md` (append to any existing instructions; don't replace them).
Use `/memory` to confirm what loaded. See
[Claude Code's project instructions](https://code.claude.com/docs/en/memory#agentsmd).

## Why

AI agents work best with **progressive disclosure**: a few curated high-level files
for orientation, plus generated files for exact `grep`-first lookup. An agent reads
only the layer it needs and stops - it never has to read the whole codebase (or a
huge inventory file) to answer a narrow question.

This repo packages that pattern so it can be dropped into any project.

## What's in here

Install [`$okf-capabilities`](skills/okf-capabilities/) once per Codex environment
and use it across projects. The factory adapts the five files in
[`templates/skills/`](templates/skills/) to each target repository.

```
AGENTS.md                     # instructions for contributors to this repository
SKILL.md                      # the meta-skill: 7-step workflow to scaffold a repo
skills/                       # shared installable skills
  okf-capabilities/
    SKILL.md                  # find, read, and maintain OKF capability cards
    templates/card.md        # starter capability card
resources/
  generate_index.py           # config-driven, repo-agnostic index generator
  pre-commit                  # git hook: regenerate + stage indexes on commit
  install_hook.py             # installs the hook into .git/hooks (no config change)
  .repo-index.toml.example    # generator config starter
templates/
  AGENTS.md                   # starter OKF guidance for adopting projects
  README.md                   # index-of-indexes + decision tree (curated)
  ARCHITECTURE.md             # concept -> layer, data flow, invariants (curated)
  TECHNOLOGY.md               # stack, deps, commands (curated)
  NAVIGATION.md               # task/concept -> files (curated)
  skills/                    # templates for generated project skills
    repository-index.SKILL.md              # how an agent reads the indexes
    repository-index-maintenance.SKILL.md  # keep curated layers true
    design-authoring.SKILL.md              # write design/impact docs
    risk-review.SKILL.md                   # enumerate failure paths
    concept-map.SKILL.md                   # domain-model + code-impact map
```

## The layer model it produces

Under `agents-output/repository-index/` in the target repo:

| Layer | File | Curated/Generated | Purpose |
|---|---|---|---|
| 1 | `ARCHITECTURE.md` | Curated | concept -> layer, data flow, invariants, entrypoints |
| 1 | `TECHNOLOGY.md` | Curated | stack, deps, commands, build/CI/deploy |
| 2 | `NAVIGATION.md` | Curated | task/concept -> files to open |
| 3 | `KEYWORD-INDEX.md` | Generated | exact symbol/route/tool/env -> file (grep-first) |
| 4 | `SYMBOLS.md` | Generated | file -> public symbols |
| 5 | `repository-index.yaml` | Generated | full inventory (layer, language, size, hash) |
| - | `README.md` | Curated | index-of-indexes + decision tree |

Generated files are rebuilt deterministically by `generate_index.py`; curated files
hold human judgment and are maintained by the generated `repository-index-maintenance`
skill.

## Capabilities

- **Repo-agnostic generator** - `generate_index.py` extracts symbols across Python
  (AST), TypeScript/JavaScript (exports), and other languages, plus HTTP routes and
  environment variables. It is driven by a `.repo-index.toml` config (skip dirs,
  extra suffixes, path -> layer labels), so no code edits are needed per repo.
- **Deterministic + idempotent** - writes only when content changes; supports
  `--check` (fail if stale) for CI and `--staged` (index the git-staged snapshot)
  for the pre-commit hook.
- **Automatic freshness** - a pre-commit hook regenerates and stages the generated
  indexes on every commit; `install_hook.py` wires it into a clone without touching
  git config.
- **Tailored per-repo skills** - five skill templates that you fill from what you
  learned about the repo (its real invariants, domain prefixes, and failure modes),
  so the agent gets stack-specific guidance rather than generic advice.

## How to use

### 1. Install the meta-skill

Copy `SKILL.md` (and the `resources/` + `templates/` folders) into your Cursor
skills directory so the agent can discover it:

- Personal (all your projects): `~/.cursor/skills/repo-index-factory/`
- Or a single project: `<repo>/.cursor/skills/repo-index-factory/`

```bash
git clone https://github.com/kfirs/portable-skill-factory.git
mkdir -p ~/.cursor/skills/repo-index-factory
cp -r portable-skill-factory/* ~/.cursor/skills/repo-index-factory/
```

### 2. Run it against a target repo

In Cursor, from the target repository, ask the agent to
"set up the repository indexes and index skills" (or reference the
`repo-index-factory` skill). It will follow the 7-step workflow in `SKILL.md`:

1. Understand the target repo (stack, entrypoints, invariants, dirs to skip).
2. Write `.repo-index.toml` (start from `resources/.repo-index.toml.example`).
3. Copy `generate_index.py`, `pre-commit`, `install_hook.py` into the repo.
4. Author the curated layers from the templates.
5. Generate the per-repo skills from the skill templates.
6. Wire CI (`generate_index.py --staged --check`) and a README note.
7. Validate.

### 3. Do it manually (no agent)

```bash
# from the target repo root
cp <factory>/resources/generate_index.py     scripts/generate_index.py
cp <factory>/resources/install_hook.py        scripts/install_hook.py
cp <factory>/resources/pre-commit             .githooks/pre-commit
cp <factory>/resources/.repo-index.toml.example .repo-index.toml   # then edit

python scripts/generate_index.py     # build the generated layers
python scripts/install_hook.py       # install the pre-commit hook

# then copy templates/*.md into agents-output/repository-index/ and fill them,
# and copy templates/skills/*.SKILL.md into .cursor/skills/<name>/SKILL.md
```

## Generator config (`.repo-index.toml`)

```toml
[index]
out_dir = "agents-output/repository-index"
skip_prefixes = [".git/", ".venv/", "node_modules/", "dist/", "build/", "data/"]
extra_text_suffixes = []

[index.layers]          # longest-prefix wins; unmatched falls back to top-level dir
"src/api" = "http-api"
"src/core" = "domain"
"web/src" = "web-app"
"scripts" = "tooling"
```

## Requirements

- Python 3.11+ (uses the stdlib `tomllib`; on 3.10 or earlier install `tomli`).
- `git` on `PATH`.

## License

MIT. See `LICENSE`.

## Agent attribution in pull requests

To adopt agent attribution, keep the **Pull request attribution** section in
[the starter `AGENTS.md`](templates/AGENTS.md) and copy the
[PR template](templates/pull_request_template.md) to
`.github/pull_request_template.md` in your project's default branch.
