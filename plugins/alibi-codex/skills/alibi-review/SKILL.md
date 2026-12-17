---
name: alibi-review
description: Build the Alibi review page for the current Codex run: a map of what the agent did, checked by the reviewer panel against the goals and answers, with red flags. Use after an alibi-start run finishes, or when the user types $alibi-review [--deep|--lite].
---


# Alibi review (Codex)

**Where Alibi's scripts are:** this file is `<PLUGIN>/skills/alibi-review/SKILL.md`. Below, `<PLUGIN>` means that plugin folder: write its absolute path into every command (each shell command runs on its own, so don't rely on a variable set in an earlier one). Run every command from the project root.

1. Stop recording, and fill in the steps from Codex's own session log if the step hook did not record them: `rm -f .alibi/active && python3 "<PLUGIN>/scripts/codex_log.py" .alibi`
2. Save the change set: `git diff HEAD -- . ':(exclude).alibi' > .alibi/patch.diff 2>/dev/null; git status --short -- . ':(exclude).alibi' > .alibi/status.txt 2>/dev/null` (include untracked files with `git add -N . && git diff HEAD -- . ':(exclude).alibi' > .alibi/patch.diff` only if the user's repo is fine with intent-to-add; otherwise list them from status.txt).
3. Run the reviewer panel. List the reviewers from the user's settings (`$alibi-config`):
   `python3 "<PLUGIN>/scripts/panel.py" plan .alibi --host codex` (add `--deep` or `--lite` if the user said so).
   Each line is one reviewer with a `name`; the last line is the combine rule. Inside Codex every reviewer runs through a command-line tool: Claude reviewers through the `claude` CLI if it is installed, otherwise Codex reviews instead (the line says so in `note`; mention it at the end). Clear old results first: `rm -rf .alibi/reviews && mkdir -p .alibi/reviews`. Then start them all at once in one command and wait for all of them, for example:
   `python3 "<PLUGIN>/scripts/panel.py" ext .alibi NAME1 TOOL1 "MODEL1" & python3 "<PLUGIN>/scripts/panel.py" ext .alibi NAME2 TOOL2 "MODEL2" & wait`
   (add `--cmd "CMD"` for a custom reviewer; use `""` when a line has no model). Each can take several minutes. If one reports ERROR (for example its CLI is not installed), go on with the others and mention it at the end.
   Reviewers must not edit project files. When all have finished, merge them: `python3 "<PLUGIN>/scripts/panel.py" combine .alibi`. This writes `.alibi/review.json` with the combined verdict, every reviewer's verdict, and the flags tagged by who raised them.
4. Render the page: `python3 "<PLUGIN>/scripts/render.py" .alibi`
   This writes `.alibi/review.html`.
5. Keep the run: `python3 "<PLUGIN>/scripts/runs.py" save .alibi`
   This archives it under `.alibi/runs/` and updates the past-runs pages (`.alibi/runs/index.html` for this project, `~/.alibi/index.html` for every project).
6. Open the page: start `python3 "<PLUGIN>/scripts/serve.py" .alibi` in the background and show the user the `http://127.0.0.1:...` link it prints, so they can open it themselves if no browser appears (skip if the user said not to, or the session is headless or remote). It serves the page on localhost and opens the browser, so the Redo button on each box can start Codex directly. It stops by itself after 2 hours without use. If it cannot start, open the file instead: `python3 "<PLUGIN>/scripts/openurl.py" .alibi/review.html` (then Redo gives a command to paste; in Codex, type `$alibi-redo` followed by the box id and note instead of the `/alibi:redo` it shows).
7. Tell the user the path of `.alibi/review.html`, the verdict, and the top flag, in at most three lines. Name each reviewer's verdict if there was more than one, and where they disagree. If the verdict is AT RISK and the only reviewer was Sonnet, offer `$alibi-review --deep` for a second opinion, or `$alibi-config` to add a reviewer from another company.
