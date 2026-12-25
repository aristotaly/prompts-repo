# Phase loop (prompts_repo)

Consistent multi-model loop: build -> test -> fix -> re-test -> next phase, until every phase in specs/ is closed.
DeepSeek does the heavy phases; the free model behind local FCC (FREE_128B) does the grunt work.

## Run (PowerShell)

    cd C:\APS\prompts_repo
    .\run_phase_loop.ps1 --dry-run                 # routing + tiers + $2.00 cap, no API calls
    .\run_phase_loop.ps1 --check-balance           # prints only the numeric DeepSeek balance
    .\run_phase_loop.ps1                           # live: runs all open phases in order
    .\run_phase_loop.ps1 --only 3                  # one phase
    .\run_phase_loop.ps1 --from-phase 5            # resume from a phase
    .\run_phase_loop.ps1 --max-deepseek-usd 2.00   # hard DeepSeek cap (default 2.00)

Or directly: python run_phase_loop.py --dry-run

## Per phase: 4-call zero-duplication loop

1. slice (FREE_128B): verbatim context slices -> output/CONTEXT_SLICE.md (<= 2,500 tok)
2. build (phase Tier: DEEPSEEK or FREE_128B): only this phase's files, written under source/ (<= 6,000 tok in)
3. verify (FREE_128B): the phase's cumulative commands run locally in source/; exit code decides PASS/FAIL; compact JSON in output/verify_phase_NN.json
4. fix (DEEPSEEK, only on FAIL): gets only output/FAIL_PACKET.json (last 25 error lines + failing diff, <= 3,500 tok), then re-test

Tier comes from the "Tier: DEEPSEEK" / "Tier: FREE_128B" tag on line 2 of each phase file (default FREE_128B).
Loop guard: the same failure signature twice -> output/escalation_phase_NN.md and stop.
State: output/loop_state.json (CLOSED phases are skipped on the next run).

## Cost tracking and the $2.00 DeepSeek cap

- Every model call is logged to output/cost_log.jsonl and output/cost_log.csv (timestamp, phase, step, tier, model, prompt/cache/completion tokens, estimated USD, cumulative USD, cap_hit, fallback_reason).
- output/cost_summary.json rolls up per phase and DeepSeek vs FREE_128B (calls, tokens, estimated USD, DeepSeek balance delta).
- Live runs snapshot GET https://api.deepseek.com/user/balance before/after each phase and before each DeepSeek call. Only the numeric balance is logged.
- Before every DeepSeek call: effective = max(logged DeepSeek USD, balance delta USD). If effective + worst case of the next call > cap, that step runs on FREE_128B, and cap_hit=true with fallback_reason="deepseek_budget_cap_2.00_usd" is recorded in the cost log, cost summary and DEV_NOTES. The loop continues.
- DeepSeek prices are set in loop_config.json (conservative defaults). FREE_128B is counted as $0.
- The DeepSeek key is read in memory from DEEPSEEK_API_KEY or C:\APS\deepseek.txt and is never printed or logged.

## Notes (Kfir Sasson's OKF pattern)

tools/portable-skill-factory is a clone of kfirs/portable-skill-factory. Its okf-capabilities skill is installed for this project only at .claude/skills/okf-capabilities/ (no user-level files touched).
After each phase the loop writes an OKF capability card agents-output/capabilities/phase-NN.md, updates index.md and CHANGELOG.md there, and appends output/DEV_NOTES.md.
