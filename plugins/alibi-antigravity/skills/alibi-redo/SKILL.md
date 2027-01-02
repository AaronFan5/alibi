---
name: alibi-redo
description: Send part of an Alibi run back to the agent in Antigravity. Use when the user types /alibi-redo <box-id> <what is wrong>, or pastes /alibi:redo from the review page.
---


# Redo from a box on the review page (Antigravity)

Arguments: what the user wrote after `/alibi-redo` (the review page shows `/alibi:redo <box> <note>`; treat it the same).

**Where Alibi's scripts are:** this file is `<PLUGIN>/skills/alibi-redo/SKILL.md`. Below, `<PLUGIN>` means that plugin folder (when installed with `agy plugin install`, it is `~/.gemini/config/plugins/alibi`): write its absolute path into every command (each shell command runs on its own, so don't rely on a variable set in an earlier one). Run every command from the project root.

**Sandbox:** Antigravity may run commands in a sandbox that blocks the network, the home folder, the browser and other programs such as reviewer CLIs, sometimes without an error. These Alibi commands need them, so run them outside the sandbox from the first try (`BypassSandbox: true` on `run_command`; the user is asked to approve): `run.py begin`, `run.py diff`, `run.py panel`, `runs.py save`, `openurl.py`, `cloud.py`, `config_ui.py`. If the user declines one, say which step was skipped and carry on. Never report a review as complete if `run.py diff` or `run.py panel` failed.

**Python:** the commands below start with `python3`. Where that command does not exist (usual on Windows), use `python` instead, or `py -3`: check once with `--version` and use the one that works for every command. On Windows, the sandbox can run commands as a separate account that is not allowed to use a Python installed just for the user: Python then looks missing, or gives "Access is denied". In that case run the same Alibi command again and ask the user to approve running it outside the sandbox, with Python's full path if needed. Only if that also fails, tell the user Alibi needs Python 3 (on Windows, install it from python.org and tick "Add python.exe to PATH") and stop. Never download or install Python yourself. Every step is a single Python command, so it works the same in PowerShell, cmd, bash or zsh.
The first word is the box id (g1.. or a1.. for goals, d1.., c1.., or flagN). The rest is the user's note, in their words. Treat the note as a new requirement that overrides the agent's earlier choice.

1. Read `.alibi/brief.json`, `.alibi/map.jsonl` and `.alibi/review.json` (if present). Find the box:
   - `dN` decision or `cN` check: from map.jsonl (or review.json nodes).
   - `aN`: the user's answer N in brief.json.
   - `flagN`: entry N (from 0) of `flags` in review.json.
2. Tell the user in one line what you are redoing and what you will keep.
3. If the box is a decision with a `snap` in map.jsonl, offer to put the code back to how it was at that decision. Ask once in a short message ("Roll the code back to before d2? yes / no, keep current code") and wait for the answer. If yes:
   - `python3 "<PLUGIN>/scripts/mapnote.py" undo-to <id>` prints `snap` and `untracked_then`.
   - Save the current state first: `git stash push -u -m "alibi before redo <id>"` (tell the user it's in git stash).
   - `git checkout <snap> -- .` then delete untracked files that were not in `untracked_then` (never touch `.alibi/`).
   - Drop the decision and everything noted after it from map.jsonl (keep earlier lines).
4. Record the note by updating the goal it belongs to, not by adding a competing one:
   - Find the goal the box serves: the box itself if it is a goal (gN/aN); otherwise the goal its `for`/`links_to` points at in map.jsonl or review.json; for a flag, the goal its text is about.
   - If the note changes what that goal should be (for example "raise an error instead of returning 0"), rewrite that goal in brief.json in place: set `text` to the new requirement, `a` to the note verbatim, and keep the old wording in `was` (for example `"was": "Return 0"`). Do not add a second goal for the same thing, and drop the old decisions and checks for that goal from map.jsonl so the map shows only the new path.
   - Only if the note adds something new that no goal covers, append `{"id": "g<next number>", "text": "<the note as one short requirement>", "q": "Redo <id>", "a": "<note verbatim>"}` to `goals` (if the brief has no `goals`, append `{"q": "Redo <id>", "a": "<note verbatim>"}` to `qa`).
5. Start recording again with `python3 "<PLUGIN>/scripts/run.py" resume .alibi` and work as in phase 2 of `alibi-start`: note decisions and checks with mapnote.py, linking to the new answer id, and run `mapnote.py show` before you finish.
6. Run `alibi-review` again so the page is rebuilt with a fresh review.
