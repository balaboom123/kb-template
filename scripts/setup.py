"""Set up this machine to use the kb. Safe to run again, for example after adding a skill.

Usage: python scripts/setup.py
Turns on the pre-commit check, links ~/kb, installs the global skills and plugins (scripts/skills.py), writes ~/.claude/rules/kb.md, which imports global.md,
adds a session-start hook to ~/.claude/settings.json that pulls the kb in the background,
and allows agents in any project to save a memory note without a prompt.
It only adds: anything already at one of those paths is left alone and reported.
"""
import json
import subprocess
import sys
from pathlib import Path

from check import PULL, ROOT, RULE, setup_warning
from skills import install_global, link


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


def main(root=ROOT, home=Path.home()):
    subprocess.run(["git", "config", "core.hooksPath", ".githooks"], cwd=root, check=True)
    link(home / "kb", root)
    rule = home / ".claude" / "rules" / "kb.md"
    rule.parent.mkdir(parents=True, exist_ok=True)
    rule.write_text(RULE, encoding="utf-8")
    add_pull_hook(home / ".claude" / "settings.json", home / "kb")
    allow_memory_notes(home / ".claude" / "settings.json", home, home / "kb")
    install_global(root, home)  # last: a failed clone must not stop the kb itself from being set up
    print(setup_warning(root, home) or "setup: OK")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # plugin installs print non-ASCII marks
    main()
