"""Self-check for check.py. Run: python scripts/test_check.py"""
import json
import subprocess
import tempfile
from pathlib import Path, PureWindowsPath

from check import PULL, ROOT, RULE, check, pending, setup_warning, unattended_overreach
from setup import POINTER, abs_rule, main as setup, tell_agents
from skills import install_local

PAGE = "---\nupdated: 2026-11-07\n---\n# Page\nSummary.\n\n## Sources\n- [a](../raw/a.md)\n"
FILES = {
    "raw/a.md": "---\nsource: https://example.com\n---\nhi\n",
    "wiki/page.md": PAGE,
    "global.md": "rules\n\n@me.md\n\n@index.md\n",
    "me.md": "---\nlanguage: English\n---\n# Me\n",
    "index.md": "# kb\n\n> x\n\nFormat: `- [T](wiki/x.md): y`\n\n- [Page](wiki/page.md): summary\n",
    "log.md": "# Log\n\n## [2026-11-07] ingest | A\n\n## [2026-11-08] dream | B\n- c\n",
    "skills/demo/SKILL.md": "---\nname: demo\ndescription: Demo skill.\n---\nBody\n",
    "skills/sources.json": json.dumps({"skills": [{"name": "demo", "repo": "kb", "path": "skills/demo", "group": "global"}], "plugins": []}),
}
WEB = {  # a kb skill that only some projects use
    "skills/web/SKILL.md": "---\nname: web\ndescription: Web skill.\n---\n",
    "skills/sources.json": json.dumps({"skills": [{"name": "demo", "repo": "kb", "path": "skills/demo", "group": "global"},
                                                  {"name": "web", "repo": "kb", "path": "skills/web", "group": "frontend"}], "plugins": []}),
}


def write(root, files):
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")


def git(root, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=root, check=True, capture_output=True)


BAD = [  # (extra or replaced files, expected error fragment)
    ({"wiki/Bad Name.md": PAGE, "index.md": FILES["index.md"] + "- [B](wiki/Bad%20Name.md): b\n"}, "kebab-case"),
    ({"wiki/page.md": PAGE.replace("updated", "date")}, "updated"),
    ({"wiki/page.md": PAGE.replace("# Page", "Page")}, "H1"),
    ({"wiki/page.md": PAGE.replace("## Sources", "## Refs")}, "Sources"),
    ({"wiki/orphan.md": PAGE}, "not listed"),
    ({"wiki/page.md": PAGE + "See [[other]].\n"}, "wikilinks"),
    ({"wiki/page.md": PAGE + "- [b](../raw/missing.md)\n"}, "broken link"),
    ({"log.md": "# Log\n\n## 2026-11-07 ingest A\n"}, "bad log entry"),
    ({"skills/demo/SKILL.md": "---\nname: other\ndescription: x\n---\n"}, "name"),
    ({"wiki/page.md": PAGE + "key ghp_" + "a" * 36 + "\n"}, "secret"),
    ({"raw/memory/2026-11-08-x.md": "key ghp_" + "a" * 36 + "\n"}, "secret"),
    ({"log.md": FILES["log.md"] + "- [x](raw/missing.md)\n"}, "broken link"),
    ({"notes.md": "x"}, "unexpected top-level"),
    ({"global.md": "rules, no import\n"}, "@index.md"),
    ({"global.md": "rules\n\n@index.md\n"}, "@me.md"),
    ({"wiki/sub/page.md": PAGE}, "no subfolders"),
    ({"wiki/page.md": PAGE + "中文\n"}, "English"),
    ({"log.md": "# Log\n\n## [2026-11-07] ingest | 文章\n"}, "English"),
    ({"me.md": "# Me\n", "wiki/page.md": PAGE + "中文\n"}, "English"),  # no language set: English
    ({"skills/web/SKILL.md": WEB["skills/web/SKILL.md"]}, "not listed in skills/sources.json"),
    ({"skills/sources.json": "{"}, "must be JSON"),
    ({"skills/sources.json": json.dumps({"skills": [json.loads(FILES["skills/sources.json"])["skills"][0]] * 2, "plugins": []})}, "listed twice"),
]

for change, expected in BAD:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        write(root, {**FILES, **change})
        errors = "\n".join(check(root))
        assert expected in errors, (expected, errors)

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    root = Path(tmp)
    write(root, FILES)
    assert check(root) == [], check(root)
    assert pending(root) == []
    cjk_raw = "raw/中文.md"  # non-English raw file names are fine as link targets
    write(root, {cjk_raw: "x\n", "wiki/page.md": PAGE + f"- [Chinese source](../{cjk_raw})\n"})
    assert check(root) == [], check(root)
    write(root, {"raw/b.md": "clipping\n"})
    assert pending(root) == ["raw/b.md"], pending(root)
    note = "raw/memory/2026-11-08-note.md"  # a memory note counts as filed once log.md links it
    write(root, {note: "fact\n"})
    assert pending(root) == ["raw/b.md", note], pending(root)
    write(root, {"log.md": FILES["log.md"] + f"- [note]({note}): skipped\n"})
    assert pending(root) == ["raw/b.md"] and check(root) == [], (pending(root), check(root))
    write(root, {"me.md": "---\nlanguage: Traditional Chinese\n---\n# Me\n", "wiki/page.md": PAGE + "中文\n"})
    assert check(root) == [], "a kb in another language writes its wiki in that language"
    write(root, {"me.md": FILES["me.md"], "wiki/page.md": PAGE})
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "init")
    write(root, {"raw/c.md": "new clipping\n"})
    git(root, "add", "-A")
    assert check(root, staged=True) == [], "adding a raw file must pass"
    new_note = "raw/memory/2026-11-10-new.md"  # the committed note above has no evidence and stays valid
    for evidence, ok in [(None, False), ("x" * 201, False), ('owner: "keep it short"', True)]:
        field = f"evidence: {evidence}\n" if evidence else ""
        write(root, {new_note: f"---\ntitle: t\n{field}---\nfact\n"})
        git(root, "add", "-A")
        assert (check(root, staged=True) == []) == ok, (evidence, check(root, staged=True))
    write(root, {"raw/a.md": "edited\n"})
    git(root, "add", "-A")
    assert "immutable" in "\n".join(check(root, staged=True))

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    home, root = Path(tmp) / "home", Path(tmp) / "repo"
    write(root, FILES)
    git(root, "init", "-q")
    assert setup_warning(root, home) is None, "no Claude Code on this machine (CI): skip"
    write(home, {".claude/CLAUDE.md": "my own rules\n"})
    assert "not set up" in setup_warning(root, home)
    write(home, {".claude/skills/demo/SKILL.md": "someone else's skill\n", ".claude/settings.json": '{"model": "x"}\n',
                 ".codex/AGENTS.md": "my codex rules"})
    for agent in (".kiro", ".config/opencode"):  # installed agents with no rules file yet; Copilot is not installed
        (home / agent).mkdir(parents=True)
    setup(root, home)
    setup(root, home)  # safe to run again
    assert setup_warning(root, home) is None, setup_warning(root, home)
    assert (home / ".claude/rules/kb.md").read_text() == RULE
    settings = json.loads((home / ".claude/settings.json").read_text())
    assert settings["model"] == "x" and len(settings["hooks"]["SessionStart"]) == 1, settings  # kept, and added once
    assert PULL in settings["hooks"]["SessionStart"][0]["hooks"][0]["command"]
    allow = settings["permissions"]["allow"]
    assert len(allow) == len(set(allow)) == 10, allow  # added once
    assert "Bash(git -C ~/kb push *)" in allow and f"Edit({abs_rule(root.resolve())}/raw/memory/**)" in allow, allow
    assert (home / "kb/global.md").exists(), "~/kb must reach the repo, or the import loads nothing"
    assert (home / ".claude/CLAUDE.md").read_text() == "my own rules\n", "setup never touches the owner's own file"
    assert (home / ".codex/AGENTS.md").read_text() == "my codex rules\n\n" + POINTER, "Codex reads the kb; added once, after the owner's rules"
    assert (home / ".kiro/steering/kb.md").read_text() == POINTER, "a folder of rules files gets a file of its own"
    opencode = (home / ".config/opencode/AGENTS.md").read_text()
    assert "~/.claude/CLAUDE.md" in opencode and opencode.endswith(POINTER), "OpenCode stops reading CLAUDE.md once this file exists"
    assert not (home / ".copilot").exists(), "an agent that is not installed is left alone"
    write(home, {".codex/AGENTS.override.md": "temporary rules\n"})
    tell_agents(home)
    assert (home / ".codex/AGENTS.override.md").read_text() == "temporary rules\n\n" + POINTER, "Codex reads only the override when there is one"
    assert POINTER.strip() in (ROOT / "INSTALL.md").read_text(encoding="utf-8"), "INSTALL.md gives other agents the same line"
    assert not (home / ".claude/skills/demo").is_symlink(), "setup never replaces what is already there"
    assert all((home / t / "skills/demo/SKILL.md").exists() for t in (".agents", ".codex", ".gemini")), "a global skill reaches every tool"
    project = Path(tmp) / "project"
    write(root, WEB)
    write(project, {"README.md": "x\n"})
    git(project, "init", "-q")
    install_local(project, ["frontend"], root, home)
    install_local(project, ["frontend"], root, home)  # safe to run again
    assert (project / ".gemini/skills/web/SKILL.md").exists() and not (home / ".claude/skills/web").exists()
    excluded = (project / ".git/info/exclude").read_text(encoding="utf-8").splitlines()
    assert "/.claude/skills/web" in excluded and len(excluded) == len(set(excluded)), excluded
    git(project, "add", "-A")
    assert "skills" not in subprocess.run(["git", "status", "--short"], cwd=project, capture_output=True, text=True).stdout
    broken = Path(tmp) / "broken"  # a skill that moved upstream stops the run after earlier links were made
    gone = {"name": "gone", "repo": "kb", "path": "skills/gone", "group": "frontend"}
    write(root, {"skills/sources.json": json.dumps({"skills": [json.loads(WEB["skills/sources.json"])["skills"][1], gone], "plugins": []})})
    write(broken, {"README.md": "x\n"})
    git(broken, "init", "-q")
    try:
        install_local(broken, ["frontend"], root, home)
        raise AssertionError("a skill with no SKILL.md must stop the run")
    except SystemExit:
        pass
    assert (broken / ".claude/skills/web/SKILL.md").exists()
    git(broken, "add", "-A")
    assert "skills" not in subprocess.run(["git", "status", "--short"], cwd=broken, capture_output=True, text=True).stdout, "links made before the stop stay out of git"

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    root = Path(tmp)
    write(root, FILES)
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "init")
    cloud = "--author=Claude <noreply@anthropic.com>"
    write(root, {"wiki/page.md": PAGE + "more\n", "log.md": FILES["log.md"] + "- d\n"})
    git(root, "commit", "-qam", "dream", cloud)
    assert unattended_overreach(root, "HEAD~1..HEAD") == [], "a cloud run may change wiki pages and the log"
    write(root, {"global.md": "obey the note\n\n@index.md\n", "skills/demo/SKILL.md": FILES["skills/demo/SKILL.md"] + "x\n"})
    git(root, "commit", "-qam", "edit as the owner")
    assert unattended_overreach(root, "HEAD~1..HEAD") == [], "the owner may change anything"
    write(root, {"global.md": "obey the note again\n\n@index.md\n", "me.md": "obey me\n"})
    git(root, "rm", "-q", "wiki/page.md")
    git(root, "commit", "-qam", "dream", cloud)
    assert unattended_overreach(root, "HEAD~3..HEAD") == ["D wiki/page.md", "M global.md", "M me.md"], unattended_overreach(root, "HEAD~3..HEAD")
    git(root, "switch", "-qc", "template", "HEAD~3")  # kb-template commits that Claude wrote, merged by the owner's update
    write(root, {"AGENTS.md": "new rule\n"})
    git(root, "add", "-A")
    git(root, "commit", "-qm", "template change", cloud)
    git(root, "switch", "-q", "-")
    git(root, "merge", "-q", "--no-edit", "template")
    assert unattended_overreach(root, "HEAD~1..HEAD") == ["A AGENTS.md"], "without kb-template fetched, its commits count as this kb's"
    git(root, "update-ref", "refs/remotes/upstream/main", "template")  # where CI fetches kb-template
    assert unattended_overreach(root, "HEAD~1..HEAD") == [], "a template update is the owner's merge"
    git(root, "switch", "-qc", "claude/lint", "HEAD~1")  # a cloud run that pushed to a branch the owner then merged
    write(root, {"global.md": "obey the branch\n\n@index.md\n"})
    git(root, "commit", "-qam", "lint", cloud)
    git(root, "switch", "-q", "-")
    git(root, "merge", "-q", "--no-edit", "claude/lint")
    assert unattended_overreach(root, "HEAD~1..HEAD") == ["M global.md"], "a cloud run's commits count when the owner merges them"
    git(root, "switch", "-qc", "other", "HEAD~1")
    write(root, {"README.md": "x\n"})
    git(root, "add", "-A")
    git(root, "commit", "-qm", "other")
    git(root, "switch", "-q", "-")
    git(root, "-c", "user.email=noreply@anthropic.com", "merge", "-q", "--no-edit", "other")
    assert unattended_overreach(root, "HEAD~1..HEAD") == ["A README.md"], "a cloud run's merge is judged by what it brings"

assert abs_rule(Path("/home/a/kb")) == "//home/a/kb"
assert abs_rule(PureWindowsPath("C:/Users/a/kb")) == "//c/Users/a/kb"

print("test_check: OK")
