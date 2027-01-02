# Alibi

Alibi is a plugin for Claude Code, Codex and Google Antigravity (the app and the `agy` command) that checks an agent's work before you merge it. The work can be reviewed by Claude, OpenAI Codex, Antigravity (Gemini models), or several of them at once.

Before the agent starts, it writes down what "done" means and asks you about anything unclear. While the agent works, it records each step. When the agent finishes, one or more separate reviewers check the change against that list and give you a verdict, the flags they found, and a map of the agent's decisions, each linked to the lines it touched. If one part is wrong, you can redo just that part.

In our own test on 51 real bugs from open-source projects, answering questions like Alibi's before the run took the agent from 27 to 38 correct fixes, graded by each project's own tests. That was one run each way, with a simulated user who saw only the bug report giving the answers.

## Install

Claude Code:

```
claude plugin marketplace add AaronFan5/alibi
claude plugin install alibi@alibi-plugins
```

In the Claude desktop app, use Alibi from the **Code** tab in a local session. It doesn't load in a regular chat or in Cowork, where `/alibi:start` is just treated as text.

Codex:

```
codex plugin marketplace add AaronFan5/alibi
```

Then install Alibi from the Codex app's plugin list and restart Codex. If Codex asks you to trust Alibi's hook, allow it. If you don't, Alibi rebuilds the steps from Codex's session log instead.

Antigravity:

```
agy plugin install https://github.com/AaronFan5/alibi/tree/main/plugins/alibi-antigravity
```

To update Alibi in Antigravity, close Antigravity first, then run the install command again.

You need Python 3 and git. On Windows, install Python from [python.org](https://www.python.org/downloads/) and tick "Add python.exe to PATH". The `python` command that comes with Windows only opens the Microsoft Store.

## Usage

| | |
|---|---|
| Start a run | `/alibi:start <task>` |
| Review it | `/alibi:review` |
| Redo one part | `/alibi:redo <box> <note>` |
| Settings | `/alibi:config` |
| Past runs | `/alibi:runs` |

That is how Claude Code writes them. In Codex type `$alibi-start`, and in Antigravity `/alibi-start`; the other four follow the same pattern.

1. `start` writes a short checklist and asks up to 3 questions where the task is unclear (more for big or vague tasks, or set it with `--questions N`). In Codex the questions come as one numbered message; answer in your next message.
2. While the agent works, a hook logs each tool call to `.alibi/run.jsonl` and the agent notes its decisions and checks.
3. `review` runs your reviewers, opens the review page, and prints a short text version in the chat.
4. On the review page, click a box, say what's wrong and press Redo. If the page was opened as a plain file (the usual case in Codex and Antigravity), it gives you a redo command to paste instead.
5. `runs` lists this project's runs. `runs all` lists every project on this computer. It also prints a command you can put in a pre-push hook to block pushes while the latest run is at risk.

## Reviewers

In settings, pick a company, then a model and how hard it should think. You can add as many reviewers as you like and choose how their verdicts combine: at risk if any says so, majority vote, or only if all agree. Models from different companies tend to miss different things.

- Claude: built in when you're in Claude Code. Inside Codex it uses the `claude` command if you have it.
- OpenAI: through the Codex CLI (`npm i -g @openai/codex`).
- Google Antigravity (Gemini models): through the [Antigravity CLI](https://antigravity.google/docs/cli) (`agy`). Install it and run `agy` once to sign in with your Google account. It replaced the Gemini CLI for personal accounts in June 2026.
- Anything else: any command that reads a prompt on stdin.

Each reviewer runs on your computer with your own account. Alibi never sees API keys. Leave the model on "Default" unless you know the exact model ID (for example `gpt-6.2-sol`, not `Sol`).

Tested with Claude reviewers, with OpenAI through Codex, and with Google through Antigravity 1.6. Antigravity has no read-only mode that works without someone approving each step, so the Google reviewer is given a temporary copy of your project to read, which is deleted afterwards.

## Project runs

Every project gets a page online listing its runs (`/alibi:runs cloud`), so you can look back over what your agents did. Sign in once with GitHub (`/alibi:runs login`, or the button in settings) and each review is saved there from then on. Nothing is sent until you sign in. Runs are always kept on your computer as well. `/alibi:runs logout` signs you out, and you can turn Project Runs off in settings.

- Each project gets its own private key the first time it saves, stored in `~/.alibi/cloud.json`. Only someone who has that key and is signed in with GitHub can see, add or delete the project's runs. Alibi's author can read the database, as [PRIVACY.md](https://github.com/AaronFan5/alibi/blob/main/PRIVACY.md) explains.
- `/alibi:runs share` prints the key. Someone else signs in, then runs `/alibi:runs join <key>` in their copy of the project to see the same page. They can add and delete runs too, so share it only with people you trust.
- To stop anyone flooding the cloud, each run is capped at about 2 MB, each person at 30 runs an hour and 200 a day (each project keeps only its newest 500), and everyone together at 120 an hour and 600 a day. Alibi's cloud stops taking new runs at 400 MB in total.
- What gets sent: the task, your answers to Alibi's questions, the review, and the review page, which includes the agent's code changes and the commands it ran. What those commands printed is removed from the page before upload, though a reviewer's notes may quote a line of it. The project's folder name is sent, not its full path. Your GitHub name and email are kept with your sign-in.
- To keep runs in your own [Supabase](https://supabase.com) project instead, turn on GitHub sign-in under Authentication, add `http://127.0.0.1:54213/**` to its redirect URLs, run [`cloud/schema.sql`](cloud/schema.sql) in its SQL Editor, and paste its URL and publishable key under "Use your own Supabase project" in settings. Never paste the secret key.

## What Alibi runs and sends

Everything runs on your computer. Two things send data out: your reviewers, and Project Runs once you sign in.

- **Recording.** A hook runs a small Python script after each tool call. It writes one line to `.alibi/run.jsonl` in your project and nothing else.
- **Pages.** The review and settings pages are served from `127.0.0.1` only, and they only accept requests from themselves. They load their fonts from Google Fonts.
- **Reviewers.** A review starts the reviewer CLIs you picked (`claude`, `codex`, `agy`) with your own accounts, so that company receives the task, the code changes and the recorded steps. Claude and Codex reviewers run read-only. The Google reviewer reads a temporary copy of your project.
- **Redo.** Redo starts your agent again on one part of the run, so it can edit files in your project. In Claude Code it runs `claude -p` with edits allowed and shell access limited to git and Python. In Codex it runs `codex exec --sandbox workspace-write`. In Antigravity it runs `agy -p` in auto mode, which is not limited to the project folder. If the agent stops before reviewing its change, the page runs your reviewers itself. It only starts when you ask for it.
- **Project Runs.** Nothing is sent until you sign in with GitHub. After that, each review is sent to `eizrdfhtgcvwkswqctdl.supabase.co` (Alibi's Supabase project, or your own), until you sign out or turn it off in settings. Signing in opens a one-time page on `127.0.0.1:54213` and keeps a login in `~/.alibi/session.json`.

## License and privacy

Alibi is free to install and use. All rights are reserved; see [LICENSE](https://github.com/AaronFan5/alibi/blob/main/LICENSE). What Project Runs stores is in [PRIVACY.md](https://github.com/AaronFan5/alibi/blob/main/PRIVACY.md).

## Contributing

`plugins/alibi` is the source. `plugins/alibi-codex` and `plugins/alibi-antigravity` are generated from it, so don't edit them by hand. Run `git config core.hooksPath .githooks` once and each commit will regenerate both copies, or run `python3 tools/sync_codex.py` yourself. CI fails if they drift apart.

Tests: `python3 -m unittest discover -s tests`.
