---
name: review
description: Build the Alibi review page for the current run - a map of what the agent did, checked by the user's reviewer panel against the goals and answers, with red flags. Use after a /alibi:start run finishes, or when the user runs /alibi:review [--deep|--lite].
---

**Python:** the commands below start with `python3`. Where that command does not work (usual on Windows, where `python3` may only open the Microsoft Store), use `python` instead: check once with `python3 --version` and use whichever works for every command. If neither works, tell the user Alibi needs Python 3 (on Windows, install it from python.org and tick "Add python.exe to PATH") and stop.

# Alibi review

1. Stop recording: `rm -f .alibi/active`
2. Save the change set: `git diff HEAD -- . ':(exclude).alibi' > .alibi/patch.diff 2>/dev/null; git status --short -- . ':(exclude).alibi' > .alibi/status.txt 2>/dev/null` (include untracked files with `git add -N . && git diff HEAD -- . ':(exclude).alibi' > .alibi/patch.diff` only if the user's repo is fine with intent-to-add; otherwise list them from status.txt).
3. Run the reviewer panel. List the reviewers from the user's settings (`/alibi:config`):
   `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/panel.py" plan .alibi` (add `--deep` or `--lite` if the user said so; that only changes "auto" Claude reviewers).
   Each line is one reviewer with a `name`; the last line is the combine rule. Clear old results first: `rm -rf .alibi/reviews && mkdir -p .alibi/reviews`. Then start all reviewers at the same time:
   - `"kind": "claude"`: launch the subagent named in `agent` with model `model`, and this prompt (replace PROJECT with the absolute project root and NAME with the reviewer's name):
     "Review the run in PROJECT/.alibi (brief.json, run.jsonl, patch.diff, status.txt). The code is in PROJECT. Write your JSON to PROJECT/.alibi/reviews/NAME.json instead of review.json."
   - `"kind": "cli"`: run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/panel.py" ext .alibi NAME TOOL "MODEL"` (add `--cmd "CMD"` for a custom one) in the background. It can take several minutes. If it reports ERROR (for example the CLI is not installed), go on with the others and mention it at the end.
   Reviewers must not edit project files. When all have finished, merge them: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/panel.py" combine .alibi`. This writes `.alibi/review.json` with the combined verdict, every reviewer's verdict, and the flags tagged by who raised them.
4. Render the page: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/render.py" .alibi`
   This writes `.alibi/review.html`.
5. Keep the run: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/runs.py" save .alibi`
   This archives it under `.alibi/runs/` and updates the past-runs pages (`.alibi/runs/index.html` for this project, `~/.alibi/index.html` for every project).
6. Open the page (skip if the user said not to, or the session is headless or remote): start `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/serve.py" .alibi` in the background. It serves the page on localhost and opens the browser, so the Redo button on each box can start the agent directly; show the user the `http://127.0.0.1:...` link it prints. It stops by itself after 2 hours without use. **In the Claude Code desktop app**, keep it inside the app instead: start serve.py with `--no-open` and open the link in the app's Browser pane if you have a tool for that, or give the review file as a markdown link, `[review page](.alibi/review.html)`, which opens in the Browser pane when clicked. If the server cannot start, open the file instead: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/openurl.py" .alibi/review.html` (then Redo gives a command to paste).
7. Show the review in the chat too, so the user doesn't need the page: run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/summary.py" .alibi` and put its output in your reply exactly as printed (it is markdown: the verdict, each goal with how it was checked, the flags with file and line, and the decision tree with box ids). Below it, in at most two lines: where the reviewers disagree, if there was more than one, and any reviewer that could not run. If the verdict is AT RISK and the only reviewer was Sonnet, offer `/alibi:review --deep` for a second opinion, or `/alibi:config` to add a reviewer from another company.
