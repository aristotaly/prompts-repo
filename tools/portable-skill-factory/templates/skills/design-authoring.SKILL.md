---
name: {{PROJECT_SLUG}}-design-authoring
description: Author technical design and impact documents for {{PROJECT_NAME}} following the repo's layered structure and non-negotiable invariants. Use when creating or updating a design doc, writing a change-impact analysis, or specifying a new capability.
---

# {{PROJECT_NAME}} Design Authoring

Orient with `{{OUT_DIR}}/ARCHITECTURE.md` first, then draft. Documents go in
`agents-output/<TICKET-ID-or-feature-short-name>/`. Never at repo root.

## Template

```markdown
# [Feature] Technical Design

## Metadata
- Feature / ticket / version / date / status

## Overview
### The Problem        [plain language, no symbols]
### Why It Matters      [one concrete consequence]
### Solution Direction  [conceptual shape + main trade-off]
### Does NOT Cover      [explicit out-of-scope + why]
### Key Decisions       [decision: one-line rationale]

## Key Terms            [table; define every non-obvious term]

## Requirements
## Current State Analysis    [per affected layer]
## Architecture Overview     [where it sits; data flow; integration]
## Data Model                [schema/contract changes + fan-out]
## Configuration             [new keys; new behavior defaults OFF]
{{DOMAIN_SPECIFIC_SECTIONS}}
## Failure Modes             [use risk-review skill]
## Backward Compatibility
## Testing Requirements
## Dependencies
## Risks and Mitigation      [table]
```

## Mandatory principles (this repo)

{{NUMBERED_INVARIANTS_FROM_ARCHITECTURE_MD}}

## Change-impact checklist

{{CHECKLIST_FROM_ARCHITECTURE_CHANGE_IMPACT_GUIDE}}

## Conventions

- Cite sources after code blocks: `*Source: path/File (lines X-Y)*`.
- Show before/after when modifying behavior. Use `-`, not em-dashes.
- Run the risk-review skill to fill Risks and Mitigation.
