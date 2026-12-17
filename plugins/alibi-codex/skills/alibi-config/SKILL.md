---
name: alibi-config
description: Open the Alibi settings page to choose reviewers (Claude via the claude CLI, OpenAI via Codex CLI, Google via Gemini CLI, or a custom command) and how their verdicts combine. Use when the user types $alibi-config or asks to change Alibi reviewers.
---


# Alibi settings (Codex)

**Where Alibi's scripts are:** this file is `<PLUGIN>/skills/alibi-config/SKILL.md`. Below, `<PLUGIN>` means that plugin folder: write its absolute path into every command (each shell command runs on its own, so don't rely on a variable set in an earlier one). Run every command from the project root.

- If the user said `show`: run `python3 "<PLUGIN>/scripts/config_ui.py" show "$PWD"` and summarise it in one or two lines.
- Otherwise run, in the background if you can, `python3 "<PLUGIN>/scripts/config_ui.py"` (add `--project "$PWD"` if the user said `--project`, to save for this project only). It opens a settings page in the browser and waits until the user presses Save, up to 15 minutes. As soon as the script prints its `http://127.0.0.1:...` link, show that link to the user in your reply (on WSL or remote machines the browser may not open by itself, so they need it).
- When it finishes, run the `show` command above and confirm the reviewers and rule in one line.
- The model that does the work is set with Codex's own `/model`; Alibi cannot change it. Say so if the user asks.
- Inside Codex, Claude reviewers run through the `claude` command if it is installed; otherwise Codex reviews instead. Mention this if the user picks a Claude reviewer.
