"""Self-check for check.py. Run: python scripts/test_check.py"""
import json
import os
import re
import shlex
import shutil
import subprocess
import tempfile
from pathlib import Path, PureWindowsPath
from unittest.mock import patch

from check import PULL, ROOT, RULE, check, pending, pushed_problems, setup_warning
from setup import POINTER, abs_rule, main as setup, tell_agents
from plugins import install_plugins
from skills import doctor, install_global, install_local, link, prune
from usage import count, opened

PAGE = "---\nupdated: 2026-11-07\n---\n# Page\nSummary.\n\nSearch terms: demo\n\n## Sources\n- [a](../raw/a.md)\n"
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
    ({"wiki/page.md": PAGE.replace("Search terms: demo", "Search terms:")}, "Search terms"),
    ({"wiki/orphan.md": PAGE}, "not listed"),
    ({"index.md": FILES["index.md"].replace("summary", "s" * 600)}, "at most 600"),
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
    git(root, "commit", "-qm", "notes")
    write(root, {"wiki/page.md": PAGE + "- [b](../raw/missing.md)\n"})  # another session's unfinished page
    for text, ok in [("---\nevidence: e\n---\nfact\n", True), ("fact\n", False), ("---\nevidence: e\n---\nghp_" + "a" * 36 + "\n", False)]:
        write(root, {"raw/memory/2026-11-11-n.md": text})
        git(root, "add", "raw")
        assert (check(root, staged=True) == []) == ok, (text, check(root, staged=True))
    git(root, "add", "-A")
    assert "broken link" in "\n".join(check(root, staged=True)), "a commit with more than notes gets the whole check"
    git(root, "reset", "-q", "--hard")
    git(root, "mv", new_note, "raw/memory/2026-11-10-moved.md")
    assert "immutable" in "\n".join(check(root, staged=True)), "a moved note is not a new one"
    git(root, "reset", "-q", "--hard")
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
    external = Path(tmp) / "external-kimi"
    external.mkdir()
    with patch("plugins.os", environ={"KIMI_CODE_HOME": str(external)}):
        setup(root, home)
        setup(root, home)  # safe to run again
    assert not (external / "AGENTS.md").exists()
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
    assert (home / ".agents/skills/demo/SKILL.md").exists(), "a global skill reaches the agents that read .agents/skills"
    assert not (home / ".codex/skills").exists() and not (home / ".gemini/skills").exists(), "Codex and Gemini read .agents/skills"
    project = Path(tmp) / "project"
    write(root, WEB)
    write(project, {"README.md": "x\n"})
    git(project, "init", "-q")
    install_local(project, ["frontend"], root, home)
    install_local(project, ["frontend"], root, home)  # safe to run again
    assert (project / ".agents/skills/web/SKILL.md").exists() and not (home / ".claude/skills/web").exists()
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

# doctor reports every way a home or a project differs from skills/sources.json; prune removes only the stray links
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    tmp = Path(tmp)
    home, root, project, elsewhere = tmp / "home", tmp / "kb", tmp / "project", tmp / "elsewhere"
    write(root, {**FILES, **WEB})
    write(elsewhere, {"stray/SKILL.md": "---\nname: stray\ndescription: x\n---\n"})
    install_global(root, home)
    drift = lambda *args: [(status, Path(where).name if isinstance(where, Path) else where)
                           for status, where, _ in doctor(*args, root=root, home=home) if status not in ("own", "count")]
    assert drift() == [], drift()
    link(home / ".claude/skills/stray", elsewhere / "stray")  # linked by hand
    link(home / ".codex/skills/demo", root / "skills/demo")  # left by an older setup
    write(home, {".agents/skills/copy/SKILL.md": "a copy\n"})
    found = drift()
    assert {("extra", "stray"), ("old", "demo"), ("extra", "copy")} <= set(found), found
    prune(root=root, home=home)
    assert (home / ".claude/skills/stray").exists(), "prune only reports until told to apply"
    prune(apply=True, root=root, home=home)
    assert not os.path.lexists(home / ".claude/skills/stray") and not os.path.lexists(home / ".codex/skills/demo")
    assert (elsewhere / "stray/SKILL.md").exists() and (root / "skills/demo/SKILL.md").exists(), "a link goes, never its target"
    assert (home / ".agents/skills/copy/SKILL.md").exists(), "a real folder is left for the owner"
    unlink = lambda path: os.rmdir(path) if os.name == "nt" else os.unlink(path)
    unlink(home / ".claude/skills/demo")
    unlink(home / ".agents/skills/demo")
    link(home / ".agents/skills/demo", elsewhere / "stray")
    assert {("missing", "demo"), ("wrong", "demo")} <= set(drift()), drift()
    write(project, {".claude/skills/mine/SKILL.md": "---\nname: mine\ndescription: x\n---\n",
                    ".claude/skills/manual/SKILL.md": "---\nname: manual\ndescription: x\ndisable-model-invocation: true\n---\n"})
    git(project, "init", "-q")
    git(project, "add", "-A")
    install_local(project, ["frontend"], root, home)
    assert drift(project) == [], drift(project)
    write(home, {".claude/skills/mine/SKILL.md": "a personal skill of the same name\n",
                 ".claude/skills/manual/SKILL.md": "a personal skill that wins the /manual command\n",
                 "plugins/p/skills/mine/SKILL.md": "---\nname: mine\ndescription: x\n---\n",
                 ".claude/plugins/installed_plugins.json": json.dumps({"plugins": {
                     "p@m": [{"scope": "user", "installPath": str(home / "plugins/p")}],
                     "q@m": [{"scope": "local", "projectPath": str(project)}]}})})
    link(project / ".claude/skills/stray", elsewhere / "stray")
    write(project, {".agents/skills/mine/SKILL.md": "an untracked copy beside the tracked one\n"})
    found = drift(project)
    assert {("shadow", "mine"), ("shadow", "manual"), ("dup", "mine"), ("extra", "plugin q@m"), ("extra", "stray")} <= set(found), found
    assert ("extra", "mine") in found, "an untracked copy is drift even where the project tracks the name elsewhere"
    shutil.rmtree(project / ".agents/skills/mine")
    found = drift(project)
    shutil.rmtree(project / ".agents/skills")
    link(project / ".agents/skills", project / ".claude/skills")  # one folder serves both hosts
    assert drift(project) == found, "a folder linked to another is checked once"
    write(root, {"skills/sources.json": json.dumps({**json.loads(WEB["skills/sources.json"]), "keep": ["q@m"]})})
    assert ("kept", "plugin q@m") in drift(project), "the owner can keep something outside the list"
    link(project / ".gemini/skills/q@m", elsewhere / "stray")  # named in keep, in a folder setup no longer fills
    prune(project, apply=True, root=root, home=home)
    assert os.path.lexists(project / ".gemini/skills/q@m"), "prune leaves what the owner keeps"
    assert not os.path.lexists(project / ".claude/skills/stray") and (project / ".claude/skills/mine/SKILL.md").exists()

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    root = Path(tmp)
    write(root, FILES)
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "init")
    cloud = "--author=Claude <noreply@anthropic.com>"
    over = lambda *changes: [f"{c}: an unattended run may not change this" for c in changes]
    write(root, {"wiki/page.md": PAGE + "more\n", "log.md": FILES["log.md"] + "- d\n"})
    git(root, "commit", "-qam", "dream", cloud)
    assert pushed_problems(root, "HEAD~1..HEAD") == [], "a cloud run may change wiki pages and the log"
    write(root, {"global.md": "obey the note\n\n@index.md\n", "skills/demo/SKILL.md": FILES["skills/demo/SKILL.md"] + "x\n"})
    git(root, "commit", "-qam", "edit as the owner")
    assert pushed_problems(root, "HEAD~1..HEAD") == [], "the owner may change anything"
    write(root, {"global.md": "obey the note again\n\n@index.md\n", "me.md": "obey me\n"})
    git(root, "rm", "-q", "wiki/page.md")
    git(root, "commit", "-qam", "dream", cloud)
    assert pushed_problems(root, "HEAD~3..HEAD") == over("D wiki/page.md", "M global.md", "M me.md"), pushed_problems(root, "HEAD~3..HEAD")
    git(root, "switch", "-qc", "template", "HEAD~3")  # kb-template commits that Claude wrote, merged by the owner's update
    write(root, {"AGENTS.md": "new rule\n"})
    git(root, "add", "-A")
    git(root, "commit", "-qm", "template change", cloud)
    git(root, "switch", "-q", "-")
    git(root, "merge", "-q", "--no-edit", "template")
    assert pushed_problems(root, "HEAD~1..HEAD") == over("A AGENTS.md"), "without kb-template fetched, its commits count as this kb's"
    git(root, "update-ref", "refs/remotes/upstream/main", "template")  # where CI fetches kb-template
    assert pushed_problems(root, "HEAD~1..HEAD") == [], "a template update is the owner's merge"
    git(root, "switch", "-qc", "claude/lint", "HEAD~1")  # a cloud run that pushed to a branch the owner then merged
    write(root, {"global.md": "obey the branch\n\n@index.md\n"})
    git(root, "commit", "-qam", "lint", cloud)
    git(root, "switch", "-q", "-")
    git(root, "merge", "-q", "--no-edit", "claude/lint")
    assert pushed_problems(root, "HEAD~1..HEAD") == over("M global.md"), "a cloud run's commits count when the owner merges them"
    git(root, "switch", "-qc", "other", "HEAD~1")
    write(root, {"README.md": "x\n"})
    git(root, "add", "-A")
    git(root, "commit", "-qm", "other")
    git(root, "switch", "-q", "-")
    git(root, "-c", "user.email=noreply@anthropic.com", "merge", "-q", "--no-edit", "other")
    assert pushed_problems(root, "HEAD~1..HEAD") == over("A README.md"), "a cloud run's merge is judged by what it brings"
    note = "raw/memory/2026-11-12-n.md"
    write(root, {note: "fact\n", "wiki/page.md": PAGE})
    git(root, "add", "-A")
    git(root, "commit", "-qm", "dream: 2026-11-12")
    assert pushed_problems(root, "HEAD~1..HEAD") == [], "a machine's catch-up, which commits as the owner, may add notes"
    git(root, "commit", "-q", "--amend", "-m", "dream: 2026-11-12", cloud)
    assert pushed_problems(root, "HEAD~1..HEAD") == over(f"A {note}"), "a cloud run may not add notes"
    write(root, {"me.md": "obey the note\n"})
    git(root, "commit", "-qam", "dream and lint: 2026-11-12")
    assert pushed_problems(root, "HEAD~1..HEAD") == over("M me.md"), "a catch-up keeps to the limit although it commits as the owner"
    write(root, {"raw/a.md": "edited\n"})
    git(root, "commit", "-qam", "edit: past the hook")
    assert pushed_problems(root, "HEAD~1..HEAD") == ["M raw/a.md: raw/ is immutable, only add new files"], "nobody edits a source"

# agents run the note commands in global.md word for word, often while another session has unsaved edits in the same clone
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    tmp = Path(tmp)
    seed, here, there = tmp / "seed", tmp / "here", tmp / "there"
    write(seed, FILES)
    git(seed, "init", "-q")
    git(seed, "add", "-A")
    git(seed, "commit", "-qm", "init")
    git(tmp, "clone", "-q", "--bare", "seed", "remote.git")
    for clone in (here, there):
        git(tmp, "clone", "-q", "remote.git", clone.name)
        git(clone, "config", "user.name", "t")
        git(clone, "config", "user.email", "t@t")
    write(there, {"raw/memory/there.md": "fact\n"})  # another machine pushed first
    git(there, "add", "-A")
    git(there, "commit", "-qm", "memory: there")
    git(there, "push", "-q")
    write(here, {"raw/memory/n.md": "fact\n", "wiki/page.md": PAGE + "unfinished\n"})
    for command in re.findall(r"`(git -C ~/kb [^`]+)`", (ROOT / "global.md").read_text(encoding="utf-8").split("## Memory")[1]):
        command = command.replace("~/kb", here.as_posix()).replace("<file>", "n.md").replace("<slug>", "n")
        done = subprocess.run(shlex.split(command), capture_output=True, encoding="utf-8")
        assert done.returncode == 0, (command, done.stderr)
    git(tmp / "remote.git", "cat-file", "-e", "HEAD:raw/memory/n.md")  # fails unless the note arrived
    assert (here / "wiki/page.md").read_text() == PAGE + "unfinished\n", "saving a note leaves the other session's edits alone"

assert abs_rule(Path("/home/a/kb")) == "//home/a/kb"
assert abs_rule(PureWindowsPath("C:/Users/a/kb")) == "//c/Users/a/kb"

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    root = Path(tmp)
    ident = "demo@catalog"
    source = "https://github.com/example/catalog.git"
    legacy = {"id": ident, "marketplace": source, "group": "global"}
    codex = {**legacy, "host": "codex"}
    plugins = [legacy, codex]
    inventory = {"skills": json.loads(FILES["skills/sources.json"])["skills"], "plugins": plugins,
                 "skill_dirs": [".example/skills"]}
    write(root, {**FILES, "skills/sources.json": json.dumps(inventory)})
    assert check(root) == [], check(root)
    for entry, error in (({**legacy, "host": "claude"}, "listed twice"),
                         ({**codex, "group": "work"}, "require group global"),
                         ({**codex, "host": "typo"}, "unknown plugin host")):
        write(root, {"skills/sources.json": json.dumps({**inventory, "plugins": [*plugins, entry]})})
        assert error in " ".join(check(root))
    write(root, {"skills/sources.json": json.dumps(inventory)})
    with patch("plugins.shutil.which", return_value=None):
        install_global(root, root / ".test-home")
    assert (root / ".test-home/.example/skills/demo/SKILL.md").is_file()

    # Model native inventory, including a marketplace left behind by a failed install.
    installed = set()
    writes = []
    markets = set()

    registered = {"source": "github", "repo": "Example/Catalog"}
    codex_source = {"marketplaceSource": {"source": source}}
    gemini_metadata = {"installMetadata": {"source": source}}

    def native(args, cwd):
        host, *cmd = args
        if cmd == ["plugin", "marketplace", "list", "--json"]:
            metadata = codex_source if host == "codex" else registered
            rows = [{"name": "catalog", **metadata}] if host in markets else []
            data = {"marketplaces": rows} if host == "codex" else rows
        elif cmd == ["plugin", "marketplace", "add", source]:
            markets.add(host)
            writes.append((host, "marketplace"))
            data = {}
        elif cmd == ["plugin", "list", "--marketplace", "catalog", "--json"]:
            rows = [{"pluginId": ident, "installed": True, "enabled": False,
                     **codex_source}] if host in installed else []
            data = {"installed": rows}
        elif cmd == ["plugin", "list", "--json"]:
            data = [{"id": ident, "scope": "user"}] if host in installed else []
        elif cmd == ["extensions", "list", "--output-format", "json"]:
            data = [{"name": "demo", **gemini_metadata}] if host in installed else []
        elif cmd == ["plugin", "info", "demo"]:
            missing = host not in installed
            return subprocess.CompletedProcess(args, int(missing), "", "Error: Plugin 'demo' not found" if missing else "")
        else:
            assert cmd == {"claude": ["plugin", "install", ident, "--scope", "user"],
                           "codex": ["plugin", "add", ident],
                           "gemini": ["extensions", "install", source, "--consent", "--skip-settings"],
                           "kimi": ["plugin", "install", source]}[host], cmd
            installed.add(host)
            writes.append((host, "install"))
            data = {}
        return subprocess.CompletedProcess(args, 0, json.dumps(data), "")

    direct = [{"host": h, "id": "demo", "source": source, "group": "global"} for h in ("gemini", "kimi")]
    with patch("plugins.shutil.which", side_effect=lambda host: host), patch("plugins.run", side_effect=native):
        markets.add("codex")
        install_plugins(plugins + direct, "user", root, root)
        assert writes == [("claude", "marketplace"), ("claude", "install"), ("codex", "install"),
                          ("gemini", "install"), ("kimi", "install")]
        writes.clear()
        install_plugins(plugins + direct, "user", root, root)
        assert not writes

        def rejected(entry, reason):
            with patch("sys.stderr") as errors:
                try:
                    install_plugins([entry], "user", root, root)
                    raise AssertionError("expected source check failure")
                except SystemExit:
                    assert any(reason in str(call) for call in errors.write.call_args_list)
            assert not writes, "never modify a conflicting or unverifiable marketplace"

        registered = {"source": "git", "url": source + "/"}
        install_plugins([legacy], "user", root, root)
        registered = {"source": "github", "repo": "other/catalog"}
        codex_source = {"marketplaceSource": {"source": "other/catalog"}}
        for entry in plugins:
            rejected(entry, "CONFLICT")
            installed.remove(entry.get("host", "claude"))
            rejected(entry, "CONFLICT")
        markets.remove("claude")
        with patch("sys.stderr") as errors:
            try:
                install_plugins([legacy], "user", root, root)
                raise AssertionError("must verify newly registered marketplace")
            except SystemExit:
                assert any("CONFLICT" in str(call) for call in errors.write.call_args_list)
        assert writes == [("claude", "marketplace")]
        writes.clear()
        registered = codex_source = {}
        for entry in plugins:
            rejected(entry, "UNVERIFIED")
        installed.add("codex")
        rejected(codex, "UNVERIFIED")
        gemini_metadata = {"installMetadata": {"source": "other/catalog"}}
        rejected(direct[0], "CONFLICT")
        gemini_metadata = {}
        with patch("sys.stderr") as errors:
            install_plugins(direct, "user", root, root)
            assert sum("UNVERIFIED" in str(call) for call in errors.write.call_args_list) == 2
        assert not writes

    with patch("plugins.shutil.which", return_value="cli"), patch("plugins.run", return_value=
            subprocess.CompletedProcess([], 0, "invalid JSON", "")) as calls, patch("sys.stderr"):
        try:
            install_plugins([codex], "user", root, root)
            raise AssertionError("invalid inventory must fail")
        except SystemExit:
            assert calls.call_count == 1, "never install after a failed inventory check"

    modern = {**direct[1], "host": "kimi-code"}
    kimi_home = root / ".kimi-test"
    with (patch("plugins.os", environ={"KIMI_CODE_HOME": str(kimi_home)}), patch.object(Path, "home", return_value=root),
          patch("plugins.shutil.which", return_value="kimi")):
        with patch("sys.stderr") as errors:
            try:
                install_plugins([modern], "user", root, root)
                raise AssertionError("a missing TUI install needs an action")
            except SystemExit:
                assert any("/plugins install " + source in str(call) for call in errors.write.call_args_list)
        write(kimi_home, {"plugins/installed.json": json.dumps({"plugins": [{"id": "demo", "enabled": False, "source": source}]})})
        install_plugins([modern], "user", root, root)
        rejected({**modern, "source": "other/catalog"}, "CONFLICT")
        tell_agents(root)
        assert (kimi_home / "AGENTS.md").read_text().strip() == POINTER.strip()

    custom = {"host": "another", "id": "demo", "source": "demo-package", "group": "work"}
    write(root, {"skills/plugin-adapter-another.py":
                 "import sys\nfrom pathlib import Path\naction, ident, source, scope = sys.argv[1:]\n"
                 "assert (ident, source, scope) == ('demo', 'demo-package', 'local')\n"
                 "if action == 'status': sys.exit(0 if Path('receipt').exists() else 10)\n"
                 "with Path('receipt').open('x') as f: f.write(source)\n",
                 "skills/sources.json": json.dumps({**inventory, "plugins": [custom]})})
    project = root / "project"
    assert check(root) == [], check(root)
    project.mkdir()
    for _ in range(2):
        install_local(project, ["work"], root, root / "home")
    assert (project / "receipt").read_text() == "demo-package"

# usage.py: a page counts once per session, subagents count with their session, and the kb's own sessions do not count
with tempfile.TemporaryDirectory() as tmp:
    projects = Path(tmp)
    call = lambda name, **tool_input: json.dumps({"message": {"content": [{"type": "tool_use", "name": name, "input": tool_input}]}}) + "\n"
    write(projects, {
        "D--work/s1.jsonl": call("Read", file_path="C:\\Users\\me\\kb\\wiki\\page.md") + call("Bash", command="cat ~/kb/wiki/page.md"),
        "D--work/s1/subagents/agent-a.jsonl": call("Bash", command="sed -n 1,9p ~/kb/wiki/other.md"),
        "D--work/s2.jsonl": call("Edit", file_path="~/kb/wiki/page.md") + call("Read", file_path="/repo/wiki/page.md") + "not json wiki \"tool_use\"\n",
        "D--kb/s3.jsonl": call("Read", file_path="~/kb/wiki/page.md"),
    })
    opens, seen = count(projects, "D--kb", 0, ["page", "other", "unused"])
    assert opens == {"page": {"D--work/s1"}, "other": {"D--work/s1"}, "unused": set()}, opens
    assert seen == {"D--work/s1", "D--work/s2"}, seen
    assert opened("Grep", {"path": "~/kb/wiki/page.md"}) == set()

print("test_check: OK")
