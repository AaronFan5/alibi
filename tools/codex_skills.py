"""Generate the Codex skills (plugins/alibi-codex/skills) from the Claude Code skills.

The Claude skills are the source of truth. This rewrites the Claude-only parts (plugin path variable,
AskUserQuestion, subagent reviewers, /alibi:x commands) for Codex. Used by tools/sync_codex.py.
"""
import os
PLUGINS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'plugins')
P = '''
**Where Alibi's scripts are:** this file is `<PLUGIN>/skills/{name}/SKILL.md`. Below, `<PLUGIN>` means that plugin folder: write its absolute path into every command (each shell command runs on its own, so don't rely on a variable set in an earlier one). Run every command from the project root.

**Python:** the commands below start with `python3`. Where that command does not exist (usual on Windows), use `python` instead, or `py -3`: check once with `--version` and use the one that works for every command. On Windows, the sandbox can run commands as a separate account that is not allowed to use a Python installed just for the user: Python then looks missing, or gives "Access is denied". In that case run the same Alibi command again and ask the user to approve running it outside the sandbox, with Python's full path if needed. Only if that also fails, tell the user Alibi needs Python 3 (on Windows, install it from python.org and tick "Add python.exe to PATH") and stop. Never download or install Python yourself. Every step is a single Python command, so it works the same in PowerShell, cmd, bash or zsh.
'''
def common(body, name):
    body = __import__('re').sub(r'\*\*Python:\*\* the commands below start with `python3`\. Where that command does not work.*?and stop\.\n\n', '', body, count=1, flags=__import__('re').S)  # Codex skills get their own Python note
    body = body.replace('python3 "${CLAUDE_PLUGIN_ROOT}/scripts/', 'python3 "<PLUGIN>/scripts/')
    body = body.replace('`M="python3 ${CLAUDE_PLUGIN_ROOT}/scripts/mapnote.py"`:', '`python3 "<PLUGIN>/scripts/mapnote.py"` (written `$M` below). In PowerShell put the text in single quotes, because double quotes eat anything after a `$` ("$5 off" becomes " off"):')
    body = body.replace('`alibi:review`', '`alibi-review`').replace('alibi:review', 'alibi-review').replace('`alibi:start`', '`alibi-start`')
    body = body.replace('"$PWD"', '.')  # $PWD is not a variable in Windows cmd; "." works in every shell
    body = body.replace('(written `$M` below):', '(written `$M` below; always type the full command, `$M` is only shorthand here):')
    body = body.replace('`python3 "<PLUGIN>/scripts/render.py" .alibi && python3 "<PLUGIN>/scripts/openurl.py" .alibi/review.html`', '`python3 "<PLUGIN>/scripts/render.py" .alibi`, then `python3 "<PLUGIN>/scripts/openurl.py" .alibi/review.html`')
    return body
def head(name, desc):
    return f"---\nname: {name}\ndescription: {desc}\n---\n"
def build():
    return dict(OUT)

out = {}
# start
b = open(os.path.join(PLUGINS, 'alibi/skills/start/SKILL.md')).read().split('---', 2)[2]
b = b.replace('# Alibi run\n\nTask from the user: $ARGUMENTS\n', '# Alibi run (Codex)\n\nThe task is whatever the user asked for alongside this skill (for example "$alibi-start fix the ORDER BY ALL bug"). If they wrote `--questions N`, see step 5.\n' + P.format(name='alibi-start'))
i = b.index('1. Set up the run folder'); j = b.index('2. Read the task')
b = b[:i] + '''1. Set up the run folder in the project root. This clears the last run's files, starts recording steps, and keeps `.alibi/` out of git:
   `python3 "<PLUGIN>/scripts/run.py" begin .alibi --host codex`
''' + b[j:]
b = b.replace('5. Ask the questions with the AskUserQuestion tool. Offer 2-4 concrete options per question and always allow "Use your judgement". If AskUserQuestion is not available (for example a headless run), ask in plain text and wait. Rewrite each item an answer settles so it says what the user chose.',
 '5. Ask the questions in one plain message, numbered, each with 2-4 concrete lettered options plus "Use your judgement", then **end your turn and wait for the answers**. Do not edit anything until the user replies. If nobody can answer (for example under `codex exec`), use your judgement, say which option you picked, and record `"a": "(no answer: agent chose X)"`. Rewrite each item an answer settles so it says what the user chose.')
b = b.replace('ask one short follow-up with AskUserQuestion that quotes both', 'ask one short follow-up message that quotes both')
b = b.replace('Give every Bash command a short description of why you are running it (the review page shows these).', 'Before each command, say in one short sentence why you are running it (the review page shows the steps).')
b = b.replace('When the work is done, run the `alibi:review` skill.', 'When the work is done, follow the `alibi-review` skill.')
out['alibi-start'] = head('alibi-start', 'Start a checked Alibi run in Codex. Writes a short "done means" checklist, asks the user 0-3 questions only where the task is unclear, before any code changes, records every step, then builds a review page. Use when the user types $alibi-start or asks for an Alibi run before a long or unattended task. Not for quick questions.') + common(b, 'alibi-start')
# review
b = open(os.path.join(PLUGINS, 'alibi/skills/review/SKILL.md')).read().split('---', 2)[2]
b = b.replace('# Alibi review\n', '# Alibi review (Codex)\n' + P.format(name='alibi-review'))
old12 = b[b.index('1. Stop recording'):b.index('3. Run the reviewer panel.')]
b = b.replace(old12, '''1. Stop recording, and fill in the steps from Codex's own session log if the step hook did not record them:
   `python3 "<PLUGIN>/scripts/run.py" stop .alibi`
2. Save the change set, which is only what changed since the run started, new files included (in `.alibi/patch.diff`):
   `python3 "<PLUGIN>/scripts/run.py" diff .alibi`
''')
old3 = b[b.index('3. Run the reviewer panel.'):b.index('4. Render the page')]
new3 = '''3. Run the reviewer panel from the user's settings (`$alibi-config`). One command starts every reviewer at once, waits for all of them, and merges their verdicts into `.alibi/review.json`:
   `python3 "<PLUGIN>/scripts/run.py" panel .alibi --host codex` (add `--deep` or `--lite` if the user said so).
   It can take several minutes: give it a long timeout (20 minutes) and don't stop it early. Inside Codex every reviewer runs through a command-line tool: Claude reviewers through the `claude` CLI if it is installed, otherwise Codex reviews instead (the output says so in a `note:` line; mention it at the end). If a reviewer reports ERROR (for example its CLI is not installed), the others still count; mention it at the end. Reviewers must not edit project files.
'''
b = b.replace(old3, new3)
i = b.index('6. Open the page'); j = b.index('7. Show the review in the chat')
b = b[:i] + '''6. Open the saved page (skip if the user said not to, or the session is headless or remote):
   `python3 "<PLUGIN>/scripts/openurl.py" .alibi/review.html`
   Then give the user the page as a link to the file's full path (for example `[Alibi review](C:/Users/me/project/.alibi/review.html)`), not a `http://127.0.0.1` link. Don't start Alibi's local server here: Codex stops programs a command leaves running, so its link would stop working. On the saved page, each box's Redo gives a `$alibi-redo <box> <note>` command for the user to paste into this chat. A copy of every run is also kept under `.alibi/runs/`.
''' + b[j:]
b = b.replace('(then Redo gives a command to paste)', '(then Redo gives a command to paste; in Codex, type `$alibi-redo` followed by the box id and note instead of the `/alibi:redo` it shows)')
b = b.replace("offer `/alibi:review --deep` for a second opinion, or `/alibi:config` to add a reviewer from another company.", "offer `$alibi-review --deep` for a second opinion, or `$alibi-config` to add a reviewer from another company.")
b = b.replace('Show the review in the chat too, so the user doesn\'t need the page', 'Show the review in the chat too (in the Codex app and the terminal alike), so the user doesn\'t need the page')
out['alibi-review'] = head('alibi-review', 'Build the Alibi review page for the current Codex run: a map of what the agent did, checked by the reviewer panel against the goals and answers, with red flags. Use after an alibi-start run finishes, or when the user types $alibi-review [--deep|--lite].') + common(b, 'alibi-review')
# redo
b = open(os.path.join(PLUGINS, 'alibi/skills/redo/SKILL.md')).read().split('---', 2)[2]
b = b.replace('# Redo from a box on the review page\n\nArguments: $ARGUMENTS\n', '# Redo from a box on the review page (Codex)\n\nArguments: what the user wrote after `$alibi-redo` (the review page shows `/alibi:redo <box> <note>`; treat it the same).\n' + P.format(name='alibi-redo'))
b = b.replace('Ask once with AskUserQuestion ("Roll the code back to before d2?" Yes / No, keep current code).', 'Ask once in a short message ("Roll the code back to before d2? yes / no, keep current code") and wait for the answer.')
b = b.replace('5. `touch .alibi/active` and work as in phase 2 of `alibi:start`', '5. Start recording again with `python3 "<PLUGIN>/scripts/run.py" resume .alibi` and work as in phase 2 of `alibi-start`')
out['alibi-redo'] = head('alibi-redo', 'Send part of an Alibi run back to the agent in Codex. Use when the user types $alibi-redo <box-id> <what is wrong>, or pastes /alibi:redo from the review page.') + common(b, 'alibi-redo')
# config
b = open(os.path.join(PLUGINS, 'alibi/skills/config/SKILL.md')).read().split('---', 2)[2]
b = b.replace('# Alibi settings\n', '# Alibi settings (Codex)\n' + P.format(name='alibi-config'))
b = b.replace("- The model that does the work is set with Claude Code's own `/model`; Alibi cannot change it. Say so if the user asks.", "- The model that does the work is set with Codex's own `/model`; Alibi cannot change it. Say so if the user asks.\n- Inside Codex, Claude reviewers run through the `claude` command if it is installed; otherwise Codex reviews instead. Mention this if the user picks a Claude reviewer.")
out['alibi-config'] = head('alibi-config', 'Open the Alibi settings page to choose reviewers (Claude via the claude CLI, OpenAI via Codex CLI, Google via Antigravity CLI, or a custom command) and how their verdicts combine. Use when the user types $alibi-config or asks to change Alibi reviewers.') + common(b, 'alibi-config')
# runs
b = open(os.path.join(PLUGINS, 'alibi/skills/runs/SKILL.md')).read().split('---', 2)[2]
b = b.replace('# Past Alibi runs\n', '# Past Alibi runs (Codex)\n' + P.format(name='alibi-runs'))
out['alibi-runs'] = head('alibi-runs', 'Show past Alibi runs, red or green, so the user can scan a week of agent work. Use when the user types $alibi-runs or asks for past Alibi runs. Add "all" for every project on this machine, "cloud" for this project\'s Project Runs page, or "share" to share that page.') + common(b, 'alibi-runs')
for _n, _t in out.items():
    for _w in ('${CLAUDE', 'AskUserQuestion', '$ARGUMENTS', 'subagent'):
        if _w in _t:
            raise SystemExit(f'leftover Claude-only text in {_n}: {_w}')
OUT = out
