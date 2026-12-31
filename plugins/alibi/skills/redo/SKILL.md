---
name: redo
description: Send part of an Alibi run back to the agent. The user copied the command from a box on the review page. Use when the user runs /alibi:redo <box-id> <what is wrong>.
argument-hint: "<box id, e.g. d2> <what is wrong>"
---

**Python:** the commands below start with `python3`. Where that command does not work (usual on Windows, where `python3` may only open the Microsoft Store), use `python` instead: check once with `python3 --version` and use whichever works for every command. If neither works, tell the user Alibi needs Python 3 (on Windows, install it from python.org and tick "Add python.exe to PATH") and stop.

# Redo from a box on the review page

Arguments: $ARGUMENTS
The first word is the box id (g1.. or a1.. for goals, d1.., c1.., or flagN). The rest is the user's note, in their words. Treat the note as a new requirement that overrides the agent's earlier choice.

1. Read `.alibi/brief.json`, `.alibi/map.jsonl` and `.alibi/review.json` (if present). Find the box:
   - `dN` decision or `cN` check: from map.jsonl (or review.json nodes).
   - `aN`: the user's answer N in brief.json.
   - `flagN`: entry N (from 0) of `flags` in review.json.
2. Tell the user in one line what you are redoing and what you will keep.
3. If the box is a decision with a `snap` in map.jsonl, offer to put the code back to how it was at that decision. Ask once with AskUserQuestion ("Roll the code back to before d2?" Yes / No, keep current code). If yes:
   - `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/mapnote.py" undo-to <id>` prints `snap` and `untracked_then`.
   - Save the current state first: `git stash push -u -m "alibi before redo <id>"` (tell the user it's in git stash).
   - `git checkout <snap> -- .` then delete untracked files that were not in `untracked_then` (never touch `.alibi/`).
   - Drop the decision and everything noted after it from map.jsonl (keep earlier lines).
4. Record the note by updating the goal it belongs to, not by adding a competing one:
   - Find the goal the box serves: the box itself if it is a goal (gN/aN); otherwise the goal its `for`/`links_to` points at in map.jsonl or review.json; for a flag, the goal its text is about.
   - If the note changes what that goal should be (for example "raise an error instead of returning 0"), rewrite that goal in brief.json in place: set `text` to the new requirement, `a` to the note verbatim, and keep the old wording in `was` (for example `"was": "Return 0"`). Do not add a second goal for the same thing, and drop the old decisions and checks for that goal from map.jsonl so the map shows only the new path.
   - Only if the note adds something new that no goal covers, append `{"id": "g<next number>", "text": "<the note as one short requirement>", "q": "Redo <id>", "a": "<note verbatim>"}` to `goals` (if the brief has no `goals`, append `{"q": "Redo <id>", "a": "<note verbatim>"}` to `qa`).
5. `touch .alibi/active` and work as in phase 2 of `alibi:start`: note decisions and checks with mapnote.py, linking to the new answer id, and run `mapnote.py show` before you finish.
6. Run `alibi:review` again so the page is rebuilt with a fresh review.
