"""Set up this machine to use the kb. Safe to run again, for example after adding a skill.

Usage: python scripts/setup.py
Turns on the pre-commit check, links ~/kb, installs the global skills and plugins (scripts/skills.py), writes ~/.claude/rules/kb.md, which imports global.md,
adds a line to every other installed agent's own rules file (AGENT_RULES) that tells it to read global.md, adds a session-start hook to ~/.claude/settings.json that pulls the kb in the background,
and allows agents in any project to save a memory note without a prompt.
It only adds: anything already at one of those paths is left alone and reported.
"""
import json
import subprocess
import sys
from pathlib import Path

from check import PULL, ROOT, RULE, setup_warning
from plugins import kimi_home
from skills import install_global, link

POINTER = ("Before you start work in a session, read ~/kb/global.md and the files its `@` lines name (~/kb/me.md, ~/kb/index.md), "
           "and follow them: they are the rules of my knowledge base.\n")
# Where each agent other than Claude Code reads its user-level rules; one row per agent, a new agent is a new row.
# (the agent's folder, which shows it is installed; its rules files, of which it reads the first that exists, else the last is created;
#  optionally a file it stops reading once that rules file exists). Cursor keeps its user rules in its settings: see INSTALL.md.
AGENT_RULES = [
    (".codex", [".codex/AGENTS.override.md", ".codex/AGENTS.md"]),  # developers.openai.com/codex/guides/agents-md
    (".gemini", [".gemini/GEMINI.md"]),  # geminicli.com/docs/cli/gemini-md
    (".kimi-code", [".kimi-code/AGENTS.md"]),  # moonshotai.github.io/kimi-code/en/customization/agents
    (".copilot", [".copilot/copilot-instructions.md"]),  # docs.github.com: Copilot CLI custom instructions
    (".config/opencode", [".config/opencode/AGENTS.md"], ".claude/CLAUDE.md"),  # opencode.ai/docs/rules
    (".kiro", [".kiro/steering/kb.md"]),  # kiro.dev/docs/steering: a folder, every file always included
    (".codeium/windsurf", [".codeium/windsurf/memories/global_rules.md"]),  # docs.windsurf.com: memories
    (".config/goose", [".config/goose/.goosehints"]),  # goose docs: using goosehints
]

def load(settings, what):
    try:
        return json.loads(settings.read_text(encoding="utf-8")) if settings.exists() else {}
    except ValueError:
        print(f"SKIP  {settings} is not valid JSON; add {what} by hand")


def save(settings, data):
    settings.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def add_pull_hook(settings, kb):
    """Every session reads the catalog from this machine's clone, so pull it when a session starts."""
    data = load(settings, "the session-start pull")
    if data is None:
        return
    if PULL in json.dumps(data.get("hooks", {})):
        print(f"ok    {settings} already pulls the kb")
        return
    # quiet and never failing, so an offline machine shows no hook error; needs sh or Git Bash, not PowerShell
    command = f'git -C "{kb.as_posix()}" {PULL} >/dev/null 2>&1 || true'
    hook = {"hooks": [{"type": "command", "command": command, "async": True}]}
    data.setdefault("hooks", {}).setdefault("SessionStart", []).append(hook)
    save(settings, data)
    print(f"hook  {settings}: pull the kb when a session starts")


def abs_rule(path):
    """Claude Code writes an absolute path in a rule as //path, and C:\\x as //c/x."""
    posix = path.as_posix()
    if path.drive:
        posix = path.drive[0].lower() + posix[len(path.drive):]
    return "//" + posix.lstrip("/")


def memory_rules(home, kb):
    """The note workflow in global.md, and nothing more: auto mode blocks git outside the project unless allowed.
    Bash rules match text, so allow both ways of naming ~/kb; an Edit rule must match the link and its target."""
    rules = []
    for base in ("~/kb", (home / "kb").as_posix()):
        rules += [f"Bash(git -C {base} {cmd})" for cmd in ("pull *", "add raw/memory/*", "commit *", "push *")]
    return rules + ["Edit(~/kb/raw/memory/**)", f"Edit({abs_rule(kb.resolve())}/raw/memory/**)"]


def allow_memory_notes(settings, home, kb):
    data = load(settings, "the memory-note permissions")
    if data is None:
        return
    allow = data.setdefault("permissions", {}).setdefault("allow", [])
    missing = [rule for rule in memory_rules(home, kb) if rule not in allow]
    if not missing:
        print(f"ok    {settings} already allows memory notes")
        return
    allow += missing
    save(settings, data)
    print(f"allow {settings}: save memory notes to the kb without a prompt")


def tell_agents(home):
    """Other agents have no @ import of ~/.claude/rules/kb.md, so POINTER in each one's own rules file tells it to read global.md.
    Appended after the owner's own rules there, never replacing them; an agent that is not installed is left alone."""
    # ponytail: plain paths under home; CODEX_HOME, COPILOT_HOME and Gemini's context.fileName are not followed
    for folder, files, *dropped in AGENT_RULES:
        if folder == ".kimi-code":
            folder = kimi_home(home).resolve()
            files = [str(Path(folder) / "AGENTS.md")]
        if not (home / folder).is_dir():
            continue
        path = next((home / f for f in files if (home / f).exists()), home / files[-1])
        text = path.read_text(encoding="utf-8-sig") if path.exists() else ""
        if "~/kb/global.md" in text:
            print(f"ok    {path} already reads the kb")
            continue
        keep = [f"Also follow ~/{d}: this agent reads it only while this file does not exist.\n\n"
                for d in dropped if not text and (home / d).exists()]
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as f:
            f.write(("" if not text else "\n" if text.endswith("\n") else "\n\n") + "".join(keep) + POINTER)
        print(f"rules {path}: read the kb's rules when a session starts")


def main(root=ROOT, home=Path.home()):
    subprocess.run(["git", "config", "core.hooksPath", ".githooks"], cwd=root, check=True)
    link(home / "kb", root)
    rule = home / ".claude" / "rules" / "kb.md"
    rule.parent.mkdir(parents=True, exist_ok=True)
    rule.write_text(RULE, encoding="utf-8")
    tell_agents(home)
    add_pull_hook(home / ".claude" / "settings.json", home / "kb")
    allow_memory_notes(home / ".claude" / "settings.json", home, home / "kb")
    install_global(root, home)  # last: a failed clone must not stop the kb itself from being set up
    print(setup_warning(root, home) or "setup: OK")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # plugin installs print non-ASCII marks
    main()
