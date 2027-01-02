---
name: alibi-runs
description: Show past Alibi runs, red or green, so the user can scan a week of agent work. Use when the user types /alibi-runs or asks for past Alibi runs. Add "all" for every project on this machine, "cloud" for this project's Project Runs page, or "share" to share that page.
---


# Past Alibi runs (Antigravity)

**Where Alibi's scripts are:** this file is `<PLUGIN>/skills/alibi-runs/SKILL.md`. Below, `<PLUGIN>` means that plugin folder (when installed with `agy plugin install`, it is `~/.gemini/config/plugins/alibi`): write its absolute path into every command (each shell command runs on its own, so don't rely on a variable set in an earlier one). Run every command from the project root.

**Sandbox:** Antigravity may run commands in a sandbox that blocks the network, the home folder, the browser and other programs such as reviewer CLIs, sometimes without an error. These Alibi commands need them, so run them outside the sandbox from the first try (`BypassSandbox: true` on `run_command`; the user is asked to approve): `run.py begin`, `run.py diff`, `run.py panel`, `runs.py save`, `openurl.py`, `cloud.py`, `config_ui.py`. If the user declines one, say which step was skipped and carry on. Never report a review as complete if `run.py diff` or `run.py panel` failed.

**Python:** the commands below start with `python3`. Where that command does not exist (usual on Windows), use `python` instead, or `py -3`: check once with `--version` and use the one that works for every command. On Windows, the sandbox can run commands as a separate account that is not allowed to use a Python installed just for the user: Python then looks missing, or gives "Access is denied". In that case run the same Alibi command again and ask the user to approve running it outside the sandbox, with Python's full path if needed. Only if that also fails, tell the user Alibi needs Python 3 (on Windows, install it from python.org and tick "Add python.exe to PATH") and stop. Never download or install Python yourself. Every step is a single Python command, so it works the same in PowerShell, cmd, bash or zsh.

- If the user asked for `cloud` (this project's Project Runs page): run `python3 "<PLUGIN>/scripts/cloud.py" dashboard .alibi`. It opens a page listing every run saved for this project and prints its path; give the path. If it says cloud saving is not set up, tell the user to turn it on in the Alibi settings (`/alibi:config` in Claude Code, `/alibi-config` in Antigravity), under Project Runs, and stop.
- If the user asked to `share`: run `python3 "<PLUGIN>/scripts/cloud.py" key .alibi` and give the user the key it prints. Tell them: whoever they share it with signs in with GitHub (`/alibi:runs login`), then types `/alibi:runs join <KEY>` (`/alibi-runs join <KEY>` in Antigravity) in their copy of this project. Anyone with the key can see, add and delete runs for this project, so share it only with people they trust. Don't share it yourself.
- If the user asked to `login`: run `python3 "<PLUGIN>/scripts/cloud.py" login`. It opens GitHub in the browser and waits up to 5 minutes for the user to approve; tell them to finish in the browser, then pass on what it prints. `logout` works the same way with `logout`.
- If any cloud command says "not signed in", tell the user to run `/alibi:runs login` (`/alibi-runs login` in Antigravity) and stop.
- If the user asked to `join` with a key: run `python3 "<PLUGIN>/scripts/cloud.py" join <KEY> .alibi` and pass on what it prints.
- If the user asked for `all` (every project): run `python3 "<PLUGIN>/scripts/runs.py" all` and give the path it prints (`~/.alibi/index.html`).
- Otherwise: run `python3 "<PLUGIN>/scripts/runs.py" index .alibi` and give the path `.alibi/runs/index.html`.

Then list the last 5 runs in plain text from `.alibi/runs/*/summary.json` (newest first): verdict, task in a few words, and the top flag if AT RISK. Keep it to one line each.

To block pushes while the latest run is AT RISK, the user can add this to `.git/hooks/pre-push` (offer it, don't install it unasked):
`python3 "<PLUGIN>/scripts/runs.py" gate .alibi`
