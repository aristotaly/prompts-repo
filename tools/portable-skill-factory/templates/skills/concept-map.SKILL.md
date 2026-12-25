---
name: {{PROJECT_SLUG}}-concept-map
description: Query and maintain the {{PROJECT_NAME}} domain model/ontology and reason about code-impact of changes to it. Use for "which X are allowed/valid", impact analysis on domain rules, domain routing, or when extending/validating the domain model and the code that consumes it. (Only create this skill if the repo has a real domain knowledge model; otherwise skip it.)
---

# {{PROJECT_NAME}} Concept Map

Two connected graphs:

- **Domain model** - the meaning/rules of the domain. Source of truth:
  `{{DOMAIN_MODEL_LOCATION}}`.
- **Code impact map** - which code reads/enforces each domain fact, so
  "if I change domain fact X, what breaks?" is answerable.

Use `repository-index` (`KEYWORD-INDEX.md`/`SYMBOLS.md`) to locate exact code.

## Where things live

```
{{DOMAIN_MODEL_FILES}}
{{DOMAIN_CODE_FILES}}
```

## Answering questions (preferred order)

1. Use the domain API: {{KEY_FUNCTIONS_AND_WHAT_THEY_ANSWER}}
2. Read the source-of-truth domain files directly.
3. Trace consumers via `KEYWORD-INDEX.md`.

## Grounding rule

Never assert a domain relationship not present in the source-of-truth domain
files. Code/prompts derive from them, never the reverse. Add missing facts there
first.

## Maintaining

After editing the domain model:
1. Confirm it still loads/validates.
2. Run the domain tests: {{DOMAIN_TESTS}}.
3. Verify consumers reflect the change (see code-impact table).
4. Regenerate repository indexes if domain code modules changed.

## Code-impact traversal

| Change | Consumers to check |
|---|---|
| {{domain change}} | {{consuming code}} |
