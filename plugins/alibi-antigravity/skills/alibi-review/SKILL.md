---
name: alibi-review
description: Build the Alibi review page for the current Antigravity run: a map of what the agent did, checked by the reviewer panel against the goals and answers, with red flags. Use after an alibi-start run finishes, or when the user types /alibi-review [--deep|--lite].
---


# Alibi review (Antigravity)

**Where Alibi's scripts are:** this file is `<PLUGIN>/skills/alibi-review/SKILL.md`. Below, `<PLUGIN>` means that plugin folder (when installed with `agy plugin install`, it is `~/.gemini/config/plugins/alibi`): write its absolute path into every command (each shell command runs on its own, so don't rely on a variable set in an earlier one). Run every command from the project root.

**Sandbox:** Antigravity may run commands in a sandbox that blocks the network, the home folder, the browser and other programs such as reviewer CLIs, sometimes without an error. These Alibi commands need them, so run them outside the sandbox from the first try (`BypassSandbox: true` on `run_command`; the user is asked to approve): `run.py begin`, `run.py diff`, `run.py panel`, `runs.py save`, `openurl.py`, `cloud.py`, `config_ui.py`. If the user declines one, say which step was skipped and carry on. Never report a review as complete if `run.py diff` or `run.py panel` failed.

**Python:** the commands below start with `python3`. Where that command does not exist (usual on Windows), use `python` instead, or `py -3`: check once with `--version` and use the one that works for every command. On Windows, the sandbox can run commands as a separate account that is not allowed to use a Python installed just for the user: Python then looks missing, or gives "Access is denied". In that case run the same Alibi command again and ask the user to approve running it outside the sandbox, with Python's full path if needed. Only if that also fails, tell the user Alibi needs Python 3 (on Windows, install it from python.org and tick "Add python.exe to PATH") and stop. Never download or install Python yourself. Every step is a single Python command, so it works the same in PowerShell, cmd, bash or zsh.

1. Stop recording:
   `python3 "<PLUGIN>/scripts/run.py" stop .alibi`
2. Save the change set, which is only what changed since the run started, new files included (in `.alibi/patch.diff`):
   `python3 "<PLUGIN>/scripts/run.py" diff .alibi`
3. Run the reviewer panel from the user's settings (`/alibi-config`). One command starts every reviewer at once, waits for all of them, and merges their verdicts into `.alibi/review.json`:
   `python3 "<PLUGIN>/scripts/run.py" panel .alibi --host antigravity` (add `--deep` or `--lite` if the user said so).
   It can take several minutes: give it a long timeout (20 minutes) and don't stop it early. Inside Antigravity every reviewer runs through a command-line tool: Claude reviewers through the `claude` CLI if it is installed, otherwise Antigravity reviews instead (the output says so in a `note:` line; mention it at the end). If a reviewer reports ERROR (for example its CLI is not installed), the others still count; mention it at the end. Reviewers must not edit project files.
4. Render the page: `python3 "<PLUGIN>/scripts/render.py" .alibi`
   This writes `.alibi/review.html`.
5. Keep the run: `python3 "<PLUGIN>/scripts/runs.py" save .alibi`
   This archives it under `.alibi/runs/` and updates the past-runs pages (`.alibi/runs/index.html` for this project, `~/.alibi/index.html` for every project).
6. Open the saved page (skip if the user said not to, or the session is headless or remote):
   `python3 "<PLUGIN>/scripts/openurl.py" .alibi/review.html`
   Then give the user the page's full path as plain text in backticks, and tell them to open it in their browser (for example: open `C:\Users\me\project\.alibi\review.html` in your browser). Don't make it a clickable link to the file and don't open it in the editor: in the Antigravity app that shows the page's source code, not the page. Don't start Alibi's local server here: a program that a command leaves running may be stopped when the command ends. On the saved page, each box's Redo gives a `/alibi-redo <box> <note>` command for the user to paste into this chat. A copy of every run is also kept under `.alibi/runs/`.
7. Show the review in the chat too (in the Antigravity app and the terminal alike), so the user doesn't need the page: run `python3 "<PLUGIN>/scripts/summary.py" .alibi` and put its output in your reply exactly as printed (it is markdown: the verdict, each goal with how it was checked, the flags with file and line, and the decision tree with box ids). Below it, in at most two lines: where the reviewers disagree, if there was more than one, and any reviewer that could not run. If the verdict is AT RISK and the only reviewer was Sonnet, offer `/alibi-review --deep` for a second opinion, or `/alibi-config` to add a reviewer from another company.
