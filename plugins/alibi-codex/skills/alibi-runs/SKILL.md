---
name: alibi-runs
description: Show past Alibi runs, red or green, so the user can scan a week of agent work. Use when the user types $alibi-runs or asks for past Alibi runs. Add "all" for every project on this machine.
---


# Past Alibi runs (Codex)

**Where Alibi's scripts are:** this file is `<PLUGIN>/skills/alibi-runs/SKILL.md`. Below, `<PLUGIN>` means that plugin folder: write its absolute path into every command (each shell command runs on its own, so don't rely on a variable set in an earlier one). Run every command from the project root.

**Python:** the commands below start with `python3`. Where that command does not exist (usual on Windows), use `python` instead, or `py -3`: check once with `--version` and use the one that works for every command. If none works, tell the user Alibi needs Python 3 (on Windows, install it from python.org and tick "Add python.exe to PATH") and stop. Every step is a single Python command, so it works the same in PowerShell, cmd, bash or zsh.

- If the user asked for `all` (every project): run `python3 "<PLUGIN>/scripts/runs.py" all` and give the path it prints (`~/.alibi/index.html`).
- Otherwise: run `python3 "<PLUGIN>/scripts/runs.py" index .alibi` and give the path `.alibi/runs/index.html`.

Then list the last 5 runs in plain text from `.alibi/runs/*/summary.json` (newest first): verdict, task in a few words, and the top flag if AT RISK. Keep it to one line each.

To block pushes while the latest run is AT RISK, the user can add this to `.git/hooks/pre-push` (offer it, don't install it unasked):
`python3 "<PLUGIN>/scripts/runs.py" gate .alibi`
