"""Count which wiki pages this machine's Claude Code sessions opened.

Usage: python scripts/usage.py [days]   (default 45)
A page counts as opened when a session outside this kb's own folder names it in a file read or a shell command.
A subagent counts with its session. It shows use on this machine only, never whether a session that needed a
page found it: before dropping a page for low use, check the other machines.
"""
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGE = re.compile(r"kb[/\\]+wiki[/\\]+([a-z0-9-]+)\.md")
# shortcut: a page read by a bare name after `cd ~/kb/wiki` is missed; parse the shell command if the counts look low


def opened(name, tool_input):
    """The wiki pages one tool call names. Only reads and shell commands count, not edits."""
    if name == "Read":
        text = tool_input.get("file_path")
    elif name in ("Bash", "PowerShell"):
        text = tool_input.get("command")
    else:
        return set()
    return set(PAGE.findall(text or ""))


def sessions(projects, own, since):
    """Yield (session id, transcript path) for each transcript changed since `since`, outside the kb's own folder."""
    for path in projects.glob("*/**/*.jsonl"):
        project, *rest = path.relative_to(projects).parts
        if not project.startswith(own) and path.stat().st_mtime >= since:
            yield f"{project}/{rest[0].removesuffix('.jsonl')}", path


def count(projects, own, since, pages):
    """Return ({page: set of sessions that opened it}, set of all sessions seen)."""
    opens, seen = {p: set() for p in pages}, set()
    for session, path in sessions(projects, own, since):
        seen.add(session)
        with path.open(encoding="utf-8", errors="replace") as lines:
            for line in lines:
                if "wiki" not in line or '"tool_use"' not in line:
                    continue
                try:
                    content = json.loads(line).get("message", {}).get("content")
                except (ValueError, AttributeError):
                    continue
                for item in content if isinstance(content, list) else []:
                    if isinstance(item, dict) and item.get("type") == "tool_use":
                        for page in opened(item.get("name"), item.get("input") or {}):
                            if page in opens:
                                opens[page].add(session)
    return opens, seen


if __name__ == "__main__":
    days = int(sys.argv[1]) if len(sys.argv) > 1 else 45
    sizes = {p.stem: p.stat().st_size for p in (ROOT / "wiki").glob("*.md")}
    own = re.sub(r"[^A-Za-z0-9]", "-", str(ROOT))  # how Claude Code names a project's transcript folder
    projects = Path.home() / ".claude" / "projects"
    if sys.platform == "win32":  # subagent transcripts sit deeper than Windows' 260-character path limit
        projects = Path("\\\\?\\" + str(projects))
    opens, seen = count(projects, own, time.time() - days * 86400, sizes)
    print(f"{len(seen)} sessions outside this kb in the last {days} days; {len(set().union(*opens.values()))} opened a page")
    print("sessions    KB  page")
    for page in sorted(sizes, key=lambda p: (-len(opens[p]), p)):
        print(f"{len(opens[page]):8d} {sizes[page] / 1000:5.1f}  {page}")
