---
name: runs
description: Show past Alibi runs, red or green, so the user can scan a week of agent work. Use when the user runs /alibi:runs or asks for past runs. Add "all" for every project on this machine, "cloud" for this project's Project Runs page, or "share" to share that page.
argument-hint: "[all|cloud|share|join KEY|login|logout]"
---

**Python:** the commands below start with `python3`. Where that command does not work (usual on Windows, where `python3` may only open the Microsoft Store), use `python` instead: check once with `python3 --version` and use whichever works for every command. If neither works, tell the user Alibi needs Python 3 (on Windows, install it from python.org and tick "Add python.exe to PATH") and stop.

# Past Alibi runs

- If the user asked for `cloud` (this project's Project Runs page): run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/cloud.py" dashboard .alibi`. It opens a page listing every run saved for this project and prints its path; give the path. If it says cloud saving is not set up, tell the user to turn it on in the Alibi settings (`/alibi:config` in Claude Code, `$alibi-config` in Codex), under Project Runs, and stop.
- If the user asked to `share`: run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/cloud.py" key .alibi` and give the user the key it prints. Tell them: whoever they share it with turns on Project Runs in their own Alibi settings with the same Supabase project URL and publishable key, then types `/alibi:runs join <KEY>` (`$alibi-runs join <KEY>` in Codex) in their copy of this project. Anyone with the key can see and add runs for this project, so share it only with people they trust. Don't share it yourself.
- If the user asked to `login`: run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/cloud.py" login`. It opens GitHub in the browser and waits up to 5 minutes for the user to approve; tell them to finish in the browser, then pass on what it prints. `logout` works the same way with `logout`.
- If any cloud command says "not signed in", tell the user to run `/alibi:runs login` (`$alibi-runs login` in Codex) and stop.
- If the user asked to `join` with a key: run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/cloud.py" join <KEY> .alibi` and pass on what it prints.
- If the user asked for `all` (every project): run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/runs.py" all` and give the path it prints (`~/.alibi/index.html`).
- Otherwise: run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/runs.py" index .alibi` and give the path `.alibi/runs/index.html`.

Then list the last 5 runs in plain text from `.alibi/runs/*/summary.json` (newest first): verdict, task in a few words, and the top flag if AT RISK. Keep it to one line each.

To block pushes while the latest run is AT RISK, the user can add this to `.git/hooks/pre-push` (offer it, don't install it unasked):
`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/runs.py" gate .alibi`
