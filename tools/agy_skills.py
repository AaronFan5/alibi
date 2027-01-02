"""Generate the Antigravity skills (plugins/alibi-antigravity/skills) from the Codex ones.

The Codex skills are already free of Claude-only parts and written as plain single commands, which is
what Antigravity needs too. This swaps the names, the way skills are typed (/alibi-start), how questions
are asked, and the notes that only apply to Codex. Used by tools/sync_codex.py.
"""
from codex_skills import build as codex_build

WHERE = ("**Where Alibi's scripts are:** this file is `<PLUGIN>/skills/{name}/SKILL.md`. Below, `<PLUGIN>` means that plugin folder "
         "(when installed with `agy plugin install`, it is `~/.gemini/config/plugins/alibi`): ")


SANDBOX = ("**Sandbox:** Antigravity may run commands in a sandbox that blocks the network, the home folder, the browser and other "
           "programs such as reviewer CLIs, sometimes without an error. These Alibi commands need them, so run them outside the sandbox "
           "from the first try (`BypassSandbox: true` on `run_command`; the user is asked to approve): `run.py begin`, `run.py diff`, "
           "`run.py panel`, `runs.py save`, `openurl.py`, `cloud.py`, `config_ui.py`. If the user declines one, say which step was skipped "
           "and carry on. Never report a review as complete if `run.py diff` or `run.py panel` failed.")


def convert(name, text):
    keep = {"OpenAI via Codex CLI": "\0A\0", "/alibi:redo": "\0B\0", "/alibi:runs": "\0C\0"}
    for k, v in keep.items():
        text = text.replace(k, v)
    text = text.replace("1. Stop recording, and fill in the steps from Codex's own session log if the step hook did not record them:",
                        "1. Stop recording:")
    text = text.replace("Ask the questions in one plain message, numbered, each with 2-4 concrete lettered options plus \"Use your judgement\", then **end your turn and wait for the answers**.",
                        "Ask the questions with the `ask_question` tool if you have it (2-4 concrete options per question, and always allow \"Use your judgement\"). If it says the user skipped, or you don't have it, ask in one plain message, numbered, each with 2-4 lettered options plus \"Use your judgement\", then **end your turn and wait for the answers**.")
    text = text.replace("(for example under `codex exec`)", "(for example a headless `agy -p` run)")
    text = text.replace("Don't start Alibi's local server here: Codex stops programs a command leaves running, so its link would stop working.",
                        "Don't start Alibi's local server here: a program that a command leaves running may be stopped when the command ends, so its link would stop working.")
    text = text.replace("**Where Alibi's scripts are:** this file is `<PLUGIN>/skills/%s/SKILL.md`. Below, `<PLUGIN>` means that plugin folder: " % name,
                        WHERE.format(name=name))
    a = "Then give the user the page as a link to the file's full path"
    if a in text:
        i = text.index(a); j = text.index("On the saved page", i)
        text = text[:i] + ("Then give the user the page's full path as plain text in backticks, and tell them to open it in their browser "
                           "(for example: open `C:\\Users\\me\\project\\.alibi\\review.html` in your browser). Don't make it a clickable link to the file "
                           "and don't open it in the editor: in the Antigravity app that shows the page's source code, not the page. "
                           "Don't start Alibi's local server here: a program that a command leaves running may be stopped when the command ends. ") + text[j:]
    text = text.replace("\n**Python:**", "\n" + SANDBOX + "\n\n**Python:**", 1)
    text = text.replace("--host codex", "--host antigravity").replace("$alibi-", "/alibi-")
    text = text.replace("otherwise Codex reviews instead", "otherwise Antigravity reviews instead")
    text = text.replace("Codex", "Antigravity")
    for k, v in keep.items():
        text = text.replace(v, k)
    for w in ("codex", "$alibi", "Codex CLI\0"):
        if w in text.replace("OpenAI via Codex CLI", "").replace("@openai/codex", ""):
            raise SystemExit(f"leftover Codex-only text in {name}: {w}")
    return text


def build():
    return {n: convert(n, t) for n, t in codex_build().items()}
