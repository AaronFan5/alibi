---
name: config
description: Open the Alibi settings page to choose reviewers (Claude Opus/Sonnet/Haiku, OpenAI via Codex CLI, Google via Antigravity CLI, or a custom command), how many, and how their verdicts combine. Use when the user runs /alibi:config or asks to change Alibi's reviewers or models.
argument-hint: "[--project] [show]"
---

**Python:** the commands below start with `python3`. Where that command does not work (usual on Windows, where `python3` may only open the Microsoft Store), use `python` instead: check once with `python3 --version` and use whichever works for every command. If neither works, tell the user Alibi needs Python 3 (on Windows, install it from python.org and tick "Add python.exe to PATH") and stop.

# Alibi settings

- If the user said `show`: run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/config_ui.py" show "$PWD"` and summarise it in one or two lines.
- Otherwise run, in the background if you can, `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/config_ui.py"` (add `--project "$PWD"` if the user said `--project`, to save for this project only). It opens a settings page in the browser and waits until the user presses Save, up to 15 minutes. As soon as the script prints its `http://127.0.0.1:...` link, show that link to the user in your reply (on WSL or remote machines the browser may not open by itself, so they need it).
- When it finishes, run the `show` command above and confirm the reviewers and rule in one line.
- The model that does the work is set with Claude Code's own `/model`; Alibi cannot change it. Say so if the user asks.
