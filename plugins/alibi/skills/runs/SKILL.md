---
name: runs
description: Show past Alibi runs, red or green, so the user can scan a week of agent work. Use when the user runs /alibi:runs or asks for past runs. Add "all" for every project on this machine.
argument-hint: "[all]"
---

# Past Alibi runs

- If the user asked for `all` (every project): run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/runs.py" all` and give the path it prints (`~/.alibi/index.html`).
- Otherwise: run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/runs.py" index .alibi` and give the path `.alibi/runs/index.html`.

Then list the last 5 runs in plain text from `.alibi/runs/*/summary.json` (newest first): verdict, task in a few words, and the top flag if AT RISK. Keep it to one line each.

To block pushes while the latest run is AT RISK, the user can add this to `.git/hooks/pre-push` (offer it, don't install it unasked):
`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/runs.py" gate .alibi`
