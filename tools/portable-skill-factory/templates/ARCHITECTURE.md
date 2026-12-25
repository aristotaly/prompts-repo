# {{PROJECT_NAME}} Architecture Index

## Purpose

{{ONE_PARAGRAPH_WHAT_THE_SYSTEM_DOES}}

## System map

```text
{{ASCII_DATA_FLOW_FROM_INPUT_TO_OUTPUT}}
```

## Architectural layers

| Layer | Authoritative locations | Responsibility |
|---|---|---|
| {{LAYER}} | `{{PATH}}` | {{RESPONSIBILITY}} |

## Main execution paths

### {{PATH_NAME}}

1. {{STEP}}

## Non-negotiable invariants

1. {{INVARIANT - a rule a change must never break}}

## Entrypoints and validation

- {{how to run / test each surface}}

## Change-impact guide

- {{CHANGE_TYPE}}: {{what else must be touched/checked}}
