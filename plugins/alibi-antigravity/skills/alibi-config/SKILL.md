---
name: alibi-config
description: Open the Alibi settings page to choose reviewers (Claude via the claude CLI, OpenAI via Codex CLI, Google via Antigravity CLI, or a custom command) and how their verdicts combine. Use when the user types /alibi-config or asks to change Alibi reviewers.
---


# Alibi settings (Antigravity)

**Where Alibi's scripts are:** this file is `<PLUGIN>/skills/alibi-config/SKILL.md`. Below, `<PLUGIN>` means that plugin folder (when installed with `agy plugin install`, it is `~/.gemini/config/plugins/alibi`): write its absolute path into every command (each shell command runs on its own, so don't rely on a variable set in an earlier one). Run every command from the project root.

**Sandbox:** Antigravity may run commands in a sandbox that blocks the network, the home folder, the browser and other programs such as reviewer CLIs, sometimes without an error. These Alibi commands need them, so run them outside the sandbox from the first try (`BypassSandbox: true` on `run_command`; the user is asked to approve): `run.py begin`, `run.py diff`, `run.py panel`, `runs.py save`, `openurl.py`, `cloud.py`, `config_ui.py`. If the user declines one, say which step was skipped and carry on. Never report a review as complete if `run.py diff` or `run.py panel` failed.

**Python:** the commands below start with `python3`. Where that command does not exist (usual on Windows), use `python` instead, or `py -3`: check once with `--version` and use the one that works for every command. On Windows, the sandbox can run commands as a separate account that is not allowed to use a Python installed just for the user: Python then looks missing, or gives "Access is denied". In that case run the same Alibi command again and ask the user to approve running it outside the sandbox, with Python's full path if needed. Only if that also fails, tell the user Alibi needs Python 3 (on Windows, install it from python.org and tick "Add python.exe to PATH") and stop. Never download or install Python yourself. Every step is a single Python command, so it works the same in PowerShell, cmd, bash or zsh.

- If the user said `show`: run `python3 "<PLUGIN>/scripts/config_ui.py" show .` and summarise it in one or two lines.
- Otherwise run, in the background if you can, `python3 "<PLUGIN>/scripts/config_ui.py"` (add `--project .` if the user said `--project`, to save for this project only). It opens a settings page in the browser and waits until the user presses Save, up to 15 minutes. As soon as the script prints its `http://127.0.0.1:...` link, show that link to the user in your reply (on WSL or remote machines the browser may not open by itself, so they need it).
- When it finishes, run the `show` command above and confirm the reviewers and rule in one line.
- The model that does the work is set with Antigravity's own `/model`; Alibi cannot change it. Say so if the user asks.
- Inside Antigravity, Claude reviewers run through the `claude` command if it is installed; otherwise Antigravity reviews instead. Mention this if the user picks a Claude reviewer.
