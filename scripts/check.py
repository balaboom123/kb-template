"""Check that the knowledge base follows AGENTS.md.

Usage: python scripts/check.py [--staged | --pending | --pushed <git range>]
--staged  also blocks staged edits, deletions or renames of raw/ files (used by the pre-commit hook).
          A commit that only adds memory notes is blocked by problems in those notes alone.
--pending lists raw/ files that no wiki page or log entry links to yet (not ingested). Never fails.
--pushed  fails if a commit in the range edited raw/, or an unattended run changed more than it may (used by CI).
On a machine with Claude Code (~/.claude), it also warns (without failing) if scripts/setup.py has not been run.
"""
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

from plugins import validate as validate_plugin
from skills import skill_dirs

ROOT = Path(__file__).resolve().parent.parent
TOP_LEVEL = {"AGENTS.md", "CLAUDE.md", "README.md", "INSTALL.md", "LICENSE", "global.md", "me.md", "index.md", "log.md", "raw", "wiki", "skills", "scripts"}
KEBAB = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*\.md")
RULE = "@~/kb/global.md\n"  # scripts/setup.py writes this to ~/.claude/rules/kb.md, so every session loads global.md
PULL = "pull -q --ff-only"  # setup.py adds a session-start hook that runs this in ~/kb, so the loaded catalog stays fresh
UNATTENDED_MAY_CHANGE = re.compile(r"wiki/[^/]+\.md|index\.md|log\.md")
UNATTENDED_COMMIT = re.compile(r"(dream|lint)\b[^:]*:")  # the commit messages of the lint and dream workflows
NOTE = re.compile(r"raw/memory/[^/]+\.md")
LOG_ENTRY = re.compile(r"## \[\d{4}-\d{2}-\d{2}\] (ingest|query|lint|dream|edit) \| \S.*")
EVIDENCE = re.compile(r"^evidence: \S.{0,199}$", re.M)  # one compact line, see the Memory line in global.md
LINK = re.compile(r"\]\(<([^>]+)>|\]\(([^)\s]+)")
LINK_TARGET = re.compile(r"\]\([^)]*\)")
CODE = re.compile(r"```.*?```|`[^`\n]*`", re.S)
# ponytail: catches CJK only, the usual slip into an English kb; widen if other scripts show up
NON_ENGLISH = re.compile(r"[⺀-鿿가-힯豈-﫿＀-￯]")
SECRET = re.compile(
    r"\b(ghp_[A-Za-z0-9]{36}|github_pat_\w{50,}|sk-[\w-]{32,}|AKIA[0-9A-Z]{16})\b"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----"
)


def read(path):
    return path.read_text(encoding="utf-8-sig")


def frontmatter(text):
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    return m.group(1) if m else ""


def language(root):
    """The kb's language: `language:` in me.md's frontmatter, English if unset."""
    me = root / "me.md"
    m = re.search(r"^language: *(\S.*?) *$", frontmatter(read(me)), re.M) if me.exists() else None
    return m.group(1) if m else "English"


def local_links(page):
    """Yield (target, path) for each relative link in a page, ignoring code."""
    for a, b in LINK.findall(CODE.sub("", read(page))):
        target = a or b
        if not re.match(r"[a-z]+:|#", target):  # skip URLs, mailto, in-page anchors
            yield target, page.parent / unquote(target.split("#")[0])


def pending(root):
    pages = [*(root / "wiki").glob("*.md"), root / "log.md"]
    linked = {path.resolve() for page in pages for _, path in local_links(page)}
    return [r.relative_to(root).as_posix() for r in sorted((root / "raw").rglob("*.md")) if r.resolve() not in linked]


def check(root, staged=False):
    errors = []

    def err(path, msg):
        errors.append(f"{path.relative_to(root).as_posix()}: {msg}")

    for p in root.iterdir():
        if not p.name.startswith(".") and p.name not in TOP_LEVEL:
            err(p, "unexpected top-level entry (allowed: see TOP_LEVEL in scripts/check.py)")

    index = root / "index.md"
    index_text = read(index)
    global_md = root / "global.md"
    if not global_md.exists() or not all(re.search(rf"^@{f}$", read(global_md), re.M) for f in (r"me\.md", r"index\.md")):
        err(global_md, "must exist and import the owner's rules and the catalog with lines `@me.md` and `@index.md`")
    pages = []
    for p in sorted((root / "wiki").iterdir()):
        if p.name == ".gitkeep":
            continue
        if p.is_dir() or p.suffix != ".md":
            err(p, "wiki/ holds only .md files, no subfolders")
            continue
        pages.append(p)
        text = read(p)
        if not KEBAB.fullmatch(p.name):
            err(p, "file name must be lowercase-kebab-case .md")
        if not re.search(r"^updated: \d{4}-\d{2}-\d{2}$", frontmatter(text), re.M):
            err(p, "needs frontmatter `updated: YYYY-MM-DD`")
        if not re.search(r"^# \S", text, re.M):
            err(p, "needs an H1 title")
        if not re.search(r"^## Sources\s*$", text, re.M):
            err(p, "needs a `## Sources` section")
        if not re.search(r"^Search terms: \S", text, re.M):  # terms live here, not in the catalog every session loads
            err(p, "needs a `Search terms: ` line below the summary")
        if f"](wiki/{p.name}" not in index_text:
            err(p, "not listed in index.md")

    for n, line in enumerate(index_text.splitlines(), 1):
        if line.startswith("- [") and len(line) > 600:  # every session loads the catalog
            err(index, f"line {n} has {len(line)} characters; rewrite it in at most 600")

    log = root / "log.md"
    for p in pages + [index, log]:
        if "[[" in CODE.sub("", read(p)):
            err(p, "use Markdown links, not [[wikilinks]]")
        for target, path in local_links(p):
            if not path.exists():
                err(p, f"broken link: {target}")

    for line in read(log).splitlines():
        if line.startswith("## ") and not LOG_ENTRY.fullmatch(line):
            err(log, f"bad log entry: {line}")

    for d in sorted(p for p in (root / "skills").iterdir() if p.is_dir()):
        skill = d / "SKILL.md"
        if not skill.exists():
            err(d, "missing SKILL.md")
            continue
        fm = frontmatter(read(skill))
        if not re.search(rf"^name: {re.escape(d.name)}$", fm, re.M):
            err(skill, "frontmatter `name` must equal the folder name")
        if not re.search(r"^description: \S", fm, re.M):
            err(skill, "frontmatter needs `description`")

    # skills/sources.json is the one list of which skill is global and which is local; scripts/skills.py installs from it
    src = root / "skills" / "sources.json"
    try:
        data = json.loads(read(src)) if src.exists() else {"skills": [], "plugins": []}
        if not all(isinstance(data[k], list) for k in ("skills", "plugins")):
            raise TypeError
        entries = data["skills"] + data["plugins"]
        if not all(isinstance(e, dict) for e in entries):
            raise TypeError
    except (ValueError, KeyError, TypeError, AttributeError):
        err(src, "must be JSON with `skills` and `plugins` lists")
    else:
        try:
            skill_dirs(data)
        except ValueError as exc:
            err(src, str(exc))
        names = set()
        for skill in data["skills"]:
            if not all(isinstance(skill.get(k), str) and skill[k] for k in ("name", "repo", "path", "group")):
                err(src, "skill needs name, repo, path, group")
                continue
            if (None, skill["name"]) in names:
                err(src, f"listed twice: {skill['name']}")
            names.add((None, skill["name"]))
        for plugin in data["plugins"]:
            try:
                validate_plugin(plugin, root)
            except ValueError as exc:
                err(src, str(exc))
                continue
            key = (plugin.get("host", "claude"), plugin["id"])
            if key in names:
                err(src, f"listed twice: {key[0]} {key[1]}")
            names.add(key)
        listed = [e.get("path") for e in data["skills"] if e.get("repo") == "kb"]
        for d in sorted(p for p in (root / "skills").iterdir() if p.is_dir()):
            if f"skills/{d.name}" not in listed:
                err(d, "not listed in skills/sources.json")

    # raw/ is skipped (sources stay as saved, clipped docs often show example keys),
    # except raw/memory/: agents write those notes, so scan them for secrets
    english = language(root).lower() == "english"  # another language is written as chosen, unchecked
    for p in root.rglob("*.md"):
        parts = p.relative_to(root).parts
        if parts[0] == ".git" or parts[0] == "raw" and parts[1] != "memory":
            continue
        text = read(p)
        if SECRET.search(text):
            err(p, "looks like a secret (API key, token or private key)")
        if english and parts[0] != "raw" and NON_ENGLISH.search(LINK_TARGET.sub("]()", text)):  # link targets may name non-English raw files
            err(p, "write in English, the kb's language (`language:` in me.md); only raw/ may hold other languages")

    if staged:
        def staged_files(*args):
            return subprocess.run(
                ["git", "-c", "core.quotePath=false", "diff", "--cached", *args],
                cwd=root, capture_output=True, encoding="utf-8", check=True,
            ).stdout.splitlines()

        for line in staged_files("--name-status", "--diff-filter=MDR", "--", "raw/"):
            errors.append(f"{line.split(chr(9))[1]}: raw/ is immutable, only add new files")
        # ponytail: only newly added notes, so notes saved before the field existed stay valid
        for name in staged_files("--name-only", "--diff-filter=A", "--", "raw/memory/*.md"):
            if not EVIDENCE.search(frontmatter(read(root / name))):
                errors.append(f"{name}: memory notes need frontmatter `evidence:` on one line of at most 200 characters")
        # a problem elsewhere, such as another session's unfinished page, must not hold back a note; CI still reports it
        added = [line.split("\t") for line in staged_files("--name-status")]
        if added and all(status == "A" and NOTE.fullmatch(paths[0]) for status, *paths in added):
            errors = [e for e in errors if e.startswith(tuple(f"{path}:" for _, path in added))]

    return errors


def pushed_problems(root, rev_range):
    """What the pre-commit hook cannot guarantee, checked on the commits of a push: no commit edits raw/, which --no-verify lets through,
    and an unattended run keeps to its limit, since every machine loads global.md, me.md and the skills and runs the scripts.
    Commits reachable from refs/remotes/upstream/ are kb-template's own (CI fetches it there; some are written by Claude),
    so they are skipped; every other commit counts, a merge commit for what it changes against its first parent."""
    out = subprocess.run(
        ["git", "-c", "core.quotePath=false", "log", "--diff-merges=first-parent", "--name-status",
         "--format=%x01%ae%x02%s", rev_range, "--not", "--remotes=upstream"],
        cwd=root, capture_output=True, encoding="utf-8", check=True,
    ).stdout
    bad = set()
    for commit in out.split("\x01")[1:]:
        header, *lines = commit.split("\n")
        author, subject = header.split("\x02", 1)
        cloud = author.endswith("@anthropic.com")
        # ponytail: a scheduled run on a machine commits as the owner and is known only by its message
        unattended = cloud or UNATTENDED_COMMIT.match(subject)
        for status, *paths in (line.split("\t") for line in lines if line):
            if paths[0].startswith("raw/") and status[0] in "MDR":
                bad.add(f"{status[0]} {paths[0]}: raw/ is immutable, only add new files")
                continue
            allowed = status[0] not in "DR" and all(UNATTENDED_MAY_CHANGE.fullmatch(p) for p in paths)
            caught_up = not cloud and status == "A" and NOTE.fullmatch(paths[0])  # a machine's catch-up adds notes
            if unattended and not allowed and not caught_up:
                bad.add(f"{status[0]} {paths[-1]}: an unattended run may not change this")
    return sorted(bad)


def setup_warning(root, home=Path.home()):
    """Warn when this machine is not set up; cloud lint and CI cannot see a machine's own files.
    A warning, not an error, so a machine that is not set up can still commit."""
    claude = home / ".claude"
    if not claude.exists():
        return None
    rule = claude / "rules" / "kb.md"
    hook = subprocess.run(["git", "config", "core.hooksPath"], cwd=root, capture_output=True, encoding="utf-8").stdout.strip()
    settings = claude / "settings.json"
    pulls = settings.exists() and PULL in read(settings)
    if not rule.exists() or read(rule) != RULE or not (home / "kb" / "global.md").exists() or hook != ".githooks" or not pulls:
        return "warning: this machine is not set up for the kb; tell the owner to run `python scripts/setup.py`"
    return None


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if "--pushed" in sys.argv:
        bad = pushed_problems(ROOT, sys.argv[sys.argv.index("--pushed") + 1])
        print("\n".join(bad) or "pushed commits: OK")
        if bad:
            print("Review these commits. Rules: AGENTS.md, Layout and Unattended runs")
        sys.exit(1 if bad else 0)
    if "--pending" in sys.argv:
        todo = pending(ROOT)
        print("\n".join(todo) or "No raw files waiting for ingest.")
        sys.exit(0)
    problems = check(ROOT, staged="--staged" in sys.argv)
    print("\n".join(problems) or "kb check: OK")
    if warning := setup_warning(ROOT):
        print(warning)
    if problems:
        print(f"{len(problems)} problem(s). Rules: AGENTS.md")
        sys.exit(1)
