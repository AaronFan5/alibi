---
name: alibi-start
description: Start a checked Alibi run in Antigravity. Writes a short "done means" checklist, asks the user 0-3 questions only where the task is unclear, before any code changes, records every step, then builds a review page. Use when the user types /alibi-start or asks for an Alibi run before a long or unattended task. Not for quick questions.
---


# Alibi run (Antigravity)

The task is whatever the user asked for alongside this skill (for example "/alibi-start fix the ORDER BY ALL bug"). If they wrote `--questions N`, see step 5.

**Where Alibi's scripts are:** this file is `<PLUGIN>/skills/alibi-start/SKILL.md`. Below, `<PLUGIN>` means that plugin folder (when installed with `agy plugin install`, it is `~/.gemini/config/plugins/alibi`): write its absolute path into every command (each shell command runs on its own, so don't rely on a variable set in an earlier one). Run every command from the project root.

**Sandbox:** Antigravity may run commands in a sandbox that blocks the network, the home folder, the browser and other programs such as reviewer CLIs, sometimes without an error. These Alibi commands need them, so run them outside the sandbox from the first try (`BypassSandbox: true` on `run_command`; the user is asked to approve): `run.py begin`, `run.py diff`, `run.py panel`, `runs.py save`, `openurl.py`, `cloud.py`, `config_ui.py`. If the user declines one, say which step was skipped and carry on. Never report a review as complete if `run.py diff` or `run.py panel` failed.

**Python:** the commands below start with `python3`. Where that command does not exist (usual on Windows), use `python` instead, or `py -3`: check once with `--version` and use the one that works for every command. On Windows, the sandbox can run commands as a separate account that is not allowed to use a Python installed just for the user: Python then looks missing, or gives "Access is denied". In that case run the same Alibi command again and ask the user to approve running it outside the sandbox, with Python's full path if needed. Only if that also fails, tell the user Alibi needs Python 3 (on Windows, install it from python.org and tick "Add python.exe to PATH") and stop. Never download or install Python yourself. Every step is a single Python command, so it works the same in PowerShell, cmd, bash or zsh.

Follow these phases in order. Do not skip phase 1.

## Phase 1: Ask before working (no edits yet)

1. Set up the run folder in the project root. This clears the last run's files, starts recording steps, and keeps `.alibi/` out of git:
   `python3 "<PLUGIN>/scripts/run.py" begin .alibi --host antigravity`
2. Read the task and look around the code read-only (grep, read files). About 12 tool calls at most.
3. Write the **"done means" checklist**: the things that must be true when the work is finished, in plain words a user can judge. Use as many items as the task really has: 1 for a small fix, 8 or more for a big job. Include anything the task says must not break or change. Each item is one short, checkable sentence (for example "Rounding: totals round up to the cent" or "Existing CLI flags keep working"). Don't pad it and don't merge separate goals.
4. Find the checklist items where the task leaves the **expected behaviour** open. For example:
   - should a bad input raise an error, warn, or be handled silently, and which error?
   - the exact output or format expected, where the task doesn't show it
   - which related cases are in scope (other entry points, types, dialects, platforms with the same problem)
   - whether existing behaviour elsewhere should change too
   Ask about behaviour, never about implementation. Ask only where the answer would change what a correct result does. If everything is clear, ask nothing. Phrase each question with a concrete example (an input and the possible outputs), not as an abstract design choice.
5. Ask the questions with the `ask_question` tool if you have it (2-4 concrete options per question, and always allow "Use your judgement"). If it says the user skipped, or you don't have it, ask in one plain message, numbered, each with 2-4 lettered options plus "Use your judgement", then **end your turn and wait for the answers**. Do not edit anything until the user replies. If nobody can answer (for example a headless `agy -p` run), use your judgement, say which option you picked, and record `"a": "(no answer: agent chose X)"`. Rewrite each item an answer settles so it says what the user chose.
   How many:
   - **Default: up to 3, in one round.** That is enough for most tasks; in testing, more questions on ordinary bugs did not help.
   - **More when the task really needs it.** If the request is very vague, or it is a large change (a refactor, a new feature touching many parts, a migration), you may ask a second round, and a third, of up to 3 questions each, but only about goals that are still open and would change the result. Stop as soon as the remaining unknowns are small enough to decide yourself. Hard limit: 9 questions in total.
   - **The user can set it.** If the task text says `--questions N` (for example `--questions 6` or `--questions 0`), use N as the limit instead and ignore the rounds rule.
   The cap is on questions, not on goals: a big task can have many goals.
6. **Check each answer against the task.** For every answer, compare it with what the task or bug report says (expected output, error messages, linked examples, "should" sentences) and with the code you read. If an answer contradicts the task (for example the report says "stop casting to NUMERIC" and the answer says "cast to NUMERIC"), don't silently pick one: ask one short follow-up message that quotes both, e.g. "Your answer says X, but the report says Y. Which should win?" with the options "My answer (X)", "The report (Y)", "Use your judgement". This follow-up doesn't count toward the question limit. Record the outcome in the goal's text, and add `"conflict": "<one line: what disagreed and what was chosen>"` to that goal.
7. Show the final checklist to the user in one short message (numbered g1, g2, ...), and give the path of the live map, `.alibi/review.html`, which fills in as you work (open it with `python3 "<PLUGIN>/scripts/render.py" .alibi`, then `python3 "<PLUGIN>/scripts/openurl.py" .alibi/review.html` if the user wants to watch). Then start. Don't wait for approval of the checklist unless you asked questions; the user can stop you if it's wrong.
8. Write `.alibi/brief.json`:
   `{"task": "<the task>", "goals": [{"id": "g1", "text": "<checklist item>", "q": "<question, if one was asked about it>", "a": "<the user's answer verbatim, if any>", "conflict": "<only if step 6 found one>"}], "qa": [{"q": "...", "a": "..."}], "started": "<local time>"}`
   Use `"qa": []` when you asked nothing. Every goal needs an id and text; `q` and `a` only where they apply.

## Phase 2: Do the work, and draw the map as you go

Work as you normally would. Treat the goals in `.alibi/brief.json` as the requirements (`g1`, `g2`, ...): make each one true and check it. Before each command, say in one short sentence why you are running it (the review page shows the steps).

Draw the map while you work. The user can open `.alibi/review.html` at any time and watch it grow. Use `python3 "<PLUGIN>/scripts/mapnote.py"` (written `$M` below). In PowerShell put the text in single quotes, because double quotes eat anything after a `$` ("$5 off" becomes " off"):
- Right before an edit that carries a real choice, note it: `$M decide "Return NaN for object min/max when any value is missing" --for g3`. Use `--for` with the goal ids it serves, or nothing if it serves only the task. Keep it to one plain sentence a user can judge. Note choices, not every keystroke: usually 2-8 per run.
- After you run something that shows a decision works (or doesn't), note it: `$M check "dask bool array with NaN: min gives NaN" --verifies d2 --result pass` (or `--result fail`). Report a failing check honestly, then fix or explain.
- Before you finish, run `$M show`. It lists every goal with its decisions and checks. Any goal marked NOT CHECKED or FAILING needs a real check now. If you truly can't check it, say so in your final message. Don't paper over it.

## Phase 3: Review

When the work is done, follow the `alibi-review` skill. Then tell the user, in two lines at most, where the review page is and what its top flag is.
