# Alibi

A plugin for agent runs you don't watch step by step, whether that's ten minutes or all night. Every run comes with an alibi: what you asked for, what the agent did, and the proof.

Alibi runs inside **Claude Code** and, as of this version, **OpenAI's Codex** (see [Codex](#codex), new and not yet tested against a real Codex account). Gemini CLI is next. Reviews can already use models from other companies (see Setup).

## Setup

**Install**

```
claude plugin marketplace add AaronFan5/alibi
claude plugin install alibi@alibi-plugins
```

Or for local testing: `claude --plugin-dir /path/to/alibi`. Needs `python3` and git. Nothing leaves your machine beyond your normal Claude Code session and any reviewer CLIs you choose.

**Configure**

`/alibi:config` opens a settings page in your browser. There you can:

- **Pick reviewers.** Add or remove as many as you want. Options are Claude Opus, Sonnet or Haiku (inside Claude Code), OpenAI (through the Codex CLI), Google (through the Gemini CLI), or any command that reads a prompt on stdin.
- **Choose how verdicts combine.** At Risk if any reviewer says so, by majority vote, or only if all agree.

The review page shows each reviewer's verdict and tags every flag with who raised it. `/alibi:config --project` saves settings for the current project only. The model doing the work is still chosen with Claude Code's `/model`.

As a prototype, Alibi has been tested with Claude reviewers only. OpenAI and Google reviewers are built in but not yet tested; they run through their own CLI on your computer (`npm i -g @openai/codex` or `npm i -g @google/gemini-cli`), using your account with that company, and Alibi never handles API keys. The goal is a mixed panel, since models from different companies make different mistakes and should catch more together.

## Usage

1. **Start:** `/alibi:start <task>` writes a short checklist of what the finished state should look like. It asks you questions only where the task is unclear: up to 3 by default, more for vague or large tasks, or set the number with `--questions N`. If your answer contradicts the task, it may ask for clarification. In tests on 51 real bugs, answering these questions moved the agent from 27 to 38 correct fixes.
2. **Record:** while the run is active, a hook logs every tool call to `.alibi/run.jsonl`, and the agent draws a map of its decisions and checks.
3. **Review:** when the agent finishes, `/alibi:review` has independent reviewer(s) check every goal. It builds a review page with a verdict, red flags, a tree map, and the exact place in the code for each box. The page opens in your browser.
4. **Redo:** if you don't like a change, click its box, write what's wrong and press **Redo**. The agent fixes that part in your project and the page updates when it's done. If the page was opened as a plain file, you get a `/alibi:redo` command to paste instead.
5. **Past runs:** `/alibi:runs` lists this project's runs and `/alibi:runs all` lists every project on this machine. Add `python3 scripts/runs.py gate .alibi` to a pre-push hook to block pushes while the latest run is at risk.

## Codex

Alibi also ships as a Codex plugin (`plugins/alibi-codex`). It does the same thing: a checklist and questions before the run, every step recorded, an independent review page at the end, and Redo from any box.

> **Status: new and not yet run against real Codex.** It is built from Codex's documented plugin, skill, hook and session-log formats and covered by automated tests with a sample Codex session, but the first real run may need small fixes. Please report anything that breaks.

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

**In the chat:** every review also prints a short text version right in the chat or terminal: the verdict, each goal with how it was checked, the flags with file and line, and the agent's decisions as a tree with box ids, so you can redo a box without opening the page (`summary.py .alibi` prints it again). In the Claude Code desktop app the full page opens in the app's Browser pane.

Differences from Claude Code:
- **Questions** come as one plain numbered message; answer them in your next message. Codex has no multiple-choice question box.
- **Reviewers** all run as command-line tools. A Claude reviewer runs through the `claude` command if Claude Code is installed; otherwise Codex reviews instead, and the review says so. Add OpenAI, Google or custom reviewers in `$alibi-config` as before.
- **Redo** from the review page starts `codex exec --full-auto` in your project, so it can edit files without asking.

**Windows:** Alibi needs Python 3. Install it from [python.org](https://www.python.org/downloads/) and tick "Add python.exe to PATH" (the `python` that ships with Windows is only a shortcut to the Microsoft Store). Every step the skills run is a single Python command, so it works in PowerShell and cmd, and the skills use `python` where `python3` doesn't exist. The step hook is set up as `python3`; if it can't start on your machine, Alibi rebuilds the steps from Codex's session log instead, as above.

**For contributors:** `plugins/alibi` is the one codebase. Make every change there (scripts, skills, reviewer, version); `plugins/alibi-codex` is generated from it and is never edited by hand. Run `git config core.hooksPath .githooks` once per clone, and every commit then copies the scripts, README and version over and rebuilds the Codex skills automatically. To do it by hand: `python3 tools/sync_codex.py`. GitHub runs `tools/sync_codex.py --check` and the tests on every push and fails if the two drift apart.
