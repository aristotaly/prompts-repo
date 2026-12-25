---
name: {{PROJECT_SLUG}}-risk-review
description: Enumerate correctness, safety, and regression risks in {{PROJECT_NAME}} changes and designs. Use when reviewing a change or design for failure paths, when a section has vague "it should be correct/safe" coverage, or before approving edits to critical modules.
---

# {{PROJECT_NAME}} Risk Review

Turn "looks fine" into a scored list of concrete failure paths with mitigations.
Use `repository-index` to locate the code under review.

## Threat-path model

```
[Goal]
  OR  (any single path breaks it)
  ├── path -> consequence (mitigation: ...)
  AND (all must hold)
  └── p1 + p2 -> consequence (mitigation: ...)
```

## Scoring

| Attribute | Values |
|---|---|
| Likelihood | LOW / MEDIUM / HIGH |
| Impact | LOW / MEDIUM / HIGH / CRITICAL |
| Detection | NONE / LOW / MEDIUM / HIGH (is there a test/gate?) |
| Mitigation | present / partial / absent |

CRITICAL impact + >=MEDIUM likelihood, or absent mitigation on a HIGH-impact path
-> blocker.

## Domain prefixes (this repo)

| Prefix | Domain | Typical failure modes |
|---|---|---|
| {{PREFIX-}} | {{domain}} | {{failure modes}} |

## Recurring gaps (always check)

{{NUMBERED_LIST_OF_KNOWN_RECURRING_GAPS_IN_THIS_REPO}}

## Finding format

```
[risk] {{PREFIX}} (impact, detection): <what fails and why>. Mitigation: <fix + test>.
```

## Summary table (for approvals)

```markdown
| Domain | Paths | Unmitigated | Highest risk |
|---|---|---|---|
Recommendation: block on ...
```
