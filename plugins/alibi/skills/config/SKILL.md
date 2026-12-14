---
name: config
description: Open the Alibi settings page to choose reviewers (Claude Opus/Sonnet/Haiku, OpenAI via Codex CLI, Google via Gemini CLI, or a custom command), how many, and how their verdicts combine. Use when the user runs /alibi:config or asks to change Alibi's reviewers or models.
argument-hint: "[--project] [show]"
---

# Alibi settings

- If the user said `show`: run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/config_ui.py" show "$PWD"` and summarise it in one or two lines.
- Otherwise run, in the background if you can, `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/config_ui.py"` (add `--project "$PWD"` if the user said `--project`, to save for this project only). It opens a settings page in the browser and waits until the user presses Save, up to 15 minutes. Tell the user the page is open (print the URL the script printed, in case the browser did not open).
- When it finishes, run the `show` command above and confirm the reviewers and rule in one line.
- The model that does the work is set with Claude Code's own `/model`; Alibi cannot change it. Say so if the user asks.
