# Alibi

A plugin for agent runs you don't watch step by step, whether that's ten minutes or all night. Every run comes with an alibi: what you asked for, what the agent did, and the proof.

For testing purposes, this plugin currently runs inside Claude Code only. The goal is to expand to other AI coding agents (OpenAI's Codex, Google's Gemini CLI and others). Reviews can already use models from other companies (see Setup).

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
