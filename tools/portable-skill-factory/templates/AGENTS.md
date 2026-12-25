# Project knowledge

Use `$okf-capabilities` for project behavior questions, implementation, and PR
review. If your client does not load skills, follow this section directly.
Start at the project's capability index (for example,
`agents-output/capabilities/index.md`); set this path to the actual location
when adopting the template. Open the closest card and verify it against the
current code or tests. Follow a linked decision for historical rationale.
Distinguish current code from a deployment or record you have not checked.

For implementation, inspect the whole diff, including new files not already
linked from the wiki. In the same PR, update the affected card when behavior
changes; use local templates and refresh evidence and routing as needed.
Record accepted durable decisions and link them to affected cards. Do not
rewrite cards for a behavior-preserving refactor with valid references.
For read-only work, report stale cards without editing.

Run the project's wiki validator if available. A changed-file check is advisory,
not proof that all behavior changes are documented. In the PR summary, list
the changed cards and actual validation results, or give a specific no-change
reason. Report any check you could not run.

# Pull request attribution

When you open a pull request as an agent, put `Created by: <agent name>` on
the first line of its description. Use your configured project name if you
have one. Otherwise use your client name (for example, `Codex`) and append the
task name if it is available and safe to share. Replace the template placeholder
even when opening a PR via CLI or API. Leave the title for the change itself.
This is attribution, not proof of identity or authorization.
