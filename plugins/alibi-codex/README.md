# Alibi

A plugin for agent runs you don't watch step by step, whether that's ten minutes or all night. Every run comes with an alibi: what you asked for, what the agent did, and the proof.

Alibi runs inside **Claude Code** and, as of this version, **OpenAI's Codex** (see [Codex](#codex)). Gemini is next. Reviews can already use models from other companies (see Setup).

## Setup

**Install**

```
claude plugin marketplace add AaronFan5/alibi
claude plugin install alibi@alibi-plugins
```

Or for local testing: `claude --plugin-dir /path/to/alibi`. Needs `python3` and git. Nothing leaves your machine beyond your normal Claude Code session and any reviewer CLIs you choose.

**Configure**

`/alibi:config` opens a settings page in your browser. There you can:

- **Pick reviewers.** Add or remove as many as you want. Options are Claude Opus, Sonnet or Haiku (inside Claude Code), OpenAI (through the Codex CLI), Google (through the Antigravity CLI, `agy`), or any command that reads a prompt on stdin.
- **Choose how verdicts combine.** At Risk if any reviewer says so, by majority vote, or only if all agree.

The review page shows each reviewer's verdict and tags every flag with who raised it. `/alibi:config --project` saves settings for the current project only. The model doing the work is still chosen with Claude Code's `/model`.

As a prototype, Alibi has been tested with Claude reviewers and with an OpenAI reviewer (GPT-6.2 Sol through Codex). Google reviewers are built in but not yet tested. Non-Claude reviewers run through their own CLI on your computer (`npm i -g @openai/codex`, or the [Antigravity CLI](https://antigravity.google/docs/cli) for Google, which replaced Gemini CLI for personal Google accounts in June 2026), using your account with that company, and Alibi never handles API keys. The goal is a mixed panel, since models from different companies make different mistakes and should catch more together.

## Usage

1. **Start:** `/alibi:start <task>` writes a short checklist of what the finished state should look like. It asks you questions only where the task is unclear: up to 3 by default, more for vague or large tasks, or set the number with `--questions N`. If your answer contradicts the task, it may ask for clarification. In tests on 51 real bugs, answering these questions moved the agent from 27 to 38 correct fixes.
2. **Record:** while the run is active, a hook logs every tool call to `.alibi/run.jsonl`, and the agent draws a map of its decisions and checks.
3. **Review:** when the agent finishes, `/alibi:review` has independent reviewer(s) check every goal. It builds a review page with a verdict, red flags, a tree map, and the exact place in the code for each box. The page opens in your browser.
4. **Redo:** if you don't like a change, click its box, write what's wrong and press **Redo**. The agent fixes that part in your project and the page updates when it's done. If the page was opened as a plain file, you get a `/alibi:redo` command to paste instead.
5. **Past runs:** `/alibi:runs` lists this project's runs and `/alibi:runs all` lists every project on this machine. Add `python3 scripts/runs.py gate .alibi` to a pre-push hook to block pushes while the latest run is at risk.

## Codex

Alibi also ships as a Codex plugin (`plugins/alibi-codex`). It does the same thing: a checklist and questions before the run, every step recorded, an independent review page at the end, and Redo from any box.

> **Status:** tested end to end on a real Codex account on Windows (Codex app, GPT-6.2 Sol reviewer). Please report anything that breaks.

**Install**

```
codex plugin marketplace add AaronFan5/alibi
```

Then install **Alibi** from the plugin list in the Codex app (or the CLI's plugin menu, if your version has one) and restart Codex. Codex may ask you to trust Alibi's step hook (`/hooks`); allow it. If you don't, or your Codex doesn't run plugin hooks, Alibi still works: it rebuilds the steps from Codex's own session log when the review starts.

**Use**

| Claude Code | Codex |
|---|---|
| `/alibi:start <task>` | `$alibi-start <task>` |
| `/alibi:review` | `$alibi-review` |
| `/alibi:redo <box> <note>` | `$alibi-redo <box> <note>` |
| `/alibi:config` | `$alibi-config` |
| `/alibi:runs` | `$alibi-runs` |

(Type `$` in Codex to pick a skill, or just ask "use alibi-start to fix ...".)

**Reviewers:** in `$alibi-config` (or `/alibi:config`) pick a company (Claude, OpenAI or Google, or your own command), then one of its models and a strength. **Default** lets that tool pick a model your plan can use. If you type a model ID yourself, it must be the tool's exact ID (for example `gpt-6.2-sol`, not `Sol`), or the review fails and the page says why.

**In the chat:** every review also prints a short text version right in the chat or terminal: the verdict, each goal with how it was checked, the flags with file and line, and the agent's decisions as a tree with box ids, so you can redo a box without opening the page (`summary.py .alibi` prints it again).

Differences from Claude Code:
- **Questions** come as one plain numbered message; answer them in your next message. Codex has no multiple-choice question box.
- **Reviewers** all run as command-line tools. A Claude reviewer runs through the `claude` command if Claude Code is installed; otherwise Codex reviews instead, and the review says so. Add OpenAI, Google or custom reviewers in `$alibi-config` as before.
- **Review page:** Codex opens the saved page (`.alibi/review.html`) directly. Its Redo button gives you a `$alibi-redo <box> <note>` command to paste into the chat, and Codex redoes that part.

**Windows:** Alibi needs Python 3. Install it from [python.org](https://www.python.org/downloads/) and tick "Add python.exe to PATH" (the `python` that ships with Windows is only a shortcut to the Microsoft Store). Every step the skills run is a single Python command, so it works in PowerShell and cmd, and the skills use `python` where `python3` doesn't exist. The step hook is set up as `python3`; if it can't start on your machine, Alibi rebuilds the steps from Codex's session log instead, as above.

**For contributors:** `plugins/alibi` is the one codebase. Make every change there (scripts, skills, reviewer, version); `plugins/alibi-codex` is generated from it and is never edited by hand. Run `git config core.hooksPath .githooks` once per clone, and every commit then copies the scripts, README and version over and rebuilds the Codex skills automatically. To do it by hand: `python3 tools/sync_codex.py`. GitHub runs `tools/sync_codex.py --check` and the tests on every push and fails if the two drift apart.

## Project Runs (optional, proof of concept)

Off by default. Turn it on in `/alibi:config` (or `$alibi-config`) under **Project Runs**, and every review is also saved to Alibi's cloud. Each of your projects gets its own private **Project Runs** page listing every run, and you can share a project's page later. Runs always stay on your computer too.

- `/alibi:runs cloud` (or `$alibi-runs cloud`) opens the project's Project Runs page; click a run to open its review page.
- The first time a project saves a run, Alibi makes a private key for that project, kept in `~/.alibi/cloud.json`. Only someone with that key can see or add to the project's runs.
- `/alibi:runs share` prints the project's key. Anyone you give it to types `/alibi:runs join <key>` in their copy of the project, and you both see the same page.
- What is sent: the task, the review, the review page (which includes the agent's code change) and the project's folder name, never its full path.

**Your own Supabase instead:** to keep runs in your own free [Supabase](https://supabase.com) project, run [`cloud/schema.sql`](cloud/schema.sql) in its SQL Editor, then paste its URL and **publishable** key under "Use your own Supabase project" in settings. Never paste the secret (service_role) key.
