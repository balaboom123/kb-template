"""Install the agent skills listed in skills/sources.json: the global set on this machine, or a group in one project.

Usage:
  python scripts/skills.py global                            global skills and plugins (setup.py runs this)
  python scripts/skills.py link <project> <group|name>...    project-scoped skills and plugins
  python scripts/skills.py doctor [<project> [<group|name>...]]           what differs from skills/sources.json
  python scripts/skills.py prune [<project> [<group|name>...]] [--apply]  remove the links it does not list

Each third-party repo is cloned once into ~/skills-src/<owner>__<repo>, and every link points there, so a
`git pull` in the clone updates every project. A skill is linked into .claude/skills, which Claude Code reads,
and .agents/skills, which Codex, Gemini CLI, Antigravity and Kimi read. In a project, the links are added to
.git/info/exclude so they are never committed, and a plugin is installed with `--scope local`
(.claude/settings.local.json, also never committed). `global` and `link` only add: anything already at a link
path is left alone and reported. `doctor` reports what the manifest does not explain, and `prune` removes the
links among it; with no group or name given, a project wants what it already links or installs, and with some
given, prune removes the links to everything else.
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from plugins import install_plugins

ROOT = Path(__file__).resolve().parent.parent
TOOLS = (".claude", ".agents")
OLD = (".codex/skills", ".gemini/skills")  # setup linked these too until Codex and Gemini read .agents/skills
APP = {"synced"}  # the Claude app keeps the skills it syncs from claude.ai in ~/.claude/skills/synced
CODEX_APP = {"openai-bundled", "openai-primary-runtime"}  # marketplaces Codex itself ships


def skill_dirs(data):
    """Extra host directories use the same relative path under the home and the project."""
    extra = data.get("skill_dirs", [])
    if not isinstance(extra, list) or not all(
            isinstance(path, str) and re.fullmatch(r"\.[a-zA-Z0-9_-]+(?:/[a-zA-Z0-9_-]+)*/skills", path)
            for path in extra):
        raise ValueError("skill_dirs must list relative paths such as .other/skills")
    return list(dict.fromkeys([*(tool + "/skills" for tool in TOOLS), *extra]))


def link(path, target):
    """Make `path` point at the folder `target`."""
    if path.exists() or path.is_symlink():
        same = path.exists() and path.resolve() == target.resolve()
        print(f"ok    {path}" if same else f"SKIP  {path} exists and is something else; fix it by hand")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":  # a junction needs no admin rights; a symlink does
        subprocess.run(["cmd", "/c", "mklink", "/J", str(path), str(target)], check=True, capture_output=True)
    else:
        path.symlink_to(target, target_is_directory=True)
    print(f"link  {path} -> {target}")


def sources(root=ROOT):
    path = root / "skills" / "sources.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"skills": [], "plugins": []}


def clone_dir(entry, home, root):
    return root if entry["repo"] == "kb" else home / "skills-src" / entry["repo"].replace("/", "__")


def source_dir(entry, home, root):
    """The folder holding the skill's SKILL.md; clones its repo first if this machine lacks it."""
    clone = clone_dir(entry, home, root)
    if not clone.exists():
        clone.parent.mkdir(parents=True, exist_ok=True)
        # skip Git LFS: skills are plain text, and the hook LFS adds trips git's clone protection
        lfs_off = ["-c", "filter.lfs.smudge=", "-c", "filter.lfs.process=", "-c", "filter.lfs.required=false"]
        subprocess.run(["git", *lfs_off, "clone", "-q", f"https://github.com/{entry['repo']}.git", str(clone)],
                       check=True, env={**os.environ, "GIT_LFS_SKIP_SMUDGE": "1"})
        print(f"clone {entry['repo']} -> {clone}")
    folder = clone / entry["path"]
    if not (folder / "SKILL.md").exists():
        sys.exit(f"{entry['name']}: no SKILL.md at {folder}; fix skills/sources.json")
    return folder


def link_skills(entries, base, home, root, directories):
    """Link each skill into every tool's skills/ folder under `base`."""
    for entry in entries:
        target = source_dir(entry, home, root)
        for directory in directories:
            link(base / directory / entry["name"], target)


def exclude(project, rels):
    """Keep the links out of git without touching the project's .gitignore."""
    git = lambda *a: subprocess.run(["git", *a], cwd=project, capture_output=True, encoding="utf-8")
    common = git("rev-parse", "--git-common-dir")
    if common.returncode:
        return  # not a git repo
    prefix = git("rev-parse", "--show-prefix").stdout.strip()
    path = (project / common.stdout.strip()) / "info" / "exclude"
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    new = [f"/{prefix}{rel}" for rel in rels if f"/{prefix}{rel}" not in lines]
    if new:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(lines + new) + "\n", encoding="utf-8")
        print(f"git   {len(new)} link(s) added to {path}")


def install_global(root=ROOT, home=Path.home()):
    data = sources(root)
    link_skills([s for s in data["skills"] if s["group"] == "global"], home, home, root, skill_dirs(data))
    install_plugins([p for p in data["plugins"] if p["group"] == "global"], "user", home, root)


def wanted_entries(data, wanted):
    """The skills and plugins a project asks for by group or name."""
    pick = lambda items, key: [i for i in items if i["group"] in wanted or i[key] in wanted]
    skills = pick(data["skills"], "name")
    plugins = pick([p for p in data["plugins"] if p["group"] != "global" or p.get("host", "claude") == "claude"], "id")
    unknown = set(wanted) - {i["group"] for i in data["skills"] + data["plugins"]} - {s["name"] for s in skills} - {p["id"] for p in plugins}
    if unknown or "global" in wanted:
        sys.exit(f"not a local group or entry in skills/sources.json: {', '.join(sorted(unknown | {'global'} & set(wanted)))}")
    return skills, plugins


def install_local(project, wanted, root=ROOT, home=Path.home()):
    data = sources(root)
    skills, plugins = wanted_entries(data, wanted)
    # exclude first: git lists the files inside a junction, so a run that stops partway must not leave links to commit
    directories = skill_dirs(data)
    exclude(project, [f"{directory}/{s['name']}" for s in skills for directory in directories])
    link_skills(skills, project, home, root, directories)
    install_plugins(plugins, "local", project, root)


def is_link(path):
    """A symlink, or a Windows junction (os.path.isjunction arrived only in Python 3.12)."""
    try:
        return os.path.islink(path) or getattr(os.lstat(path), "st_reparse_tag", None) == 0xA0000003  # IO_REPARSE_TAG_MOUNT_POINT, Windows only
    except OSError:
        return False


def same(a, b):
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def inside(path, base):
    return os.path.normcase(os.path.realpath(path)).startswith(os.path.normcase(os.path.realpath(base)) + os.sep)


def listed(folder):
    """The skills under `folder` that Claude lists to the model, which skips those marked for the user to call only."""
    return [skill.parent.name for skill in sorted(folder.glob("*/SKILL.md"))
            if "\ndisable-model-invocation: true" not in skill.read_text(encoding="utf-8", errors="replace").split("\n---", 1)[0]]


def doctor(project=None, wanted=(), root=ROOT, home=Path.home()):
    """Rows of (status, where, detail) for every way this home, or this project, differs from skills/sources.json."""
    data = sources(root)
    base = project or home
    record = home / ".claude" / "plugins" / "installed_plugins.json"
    installed = json.loads(record.read_text(encoding="utf-8"))["plugins"] if record.exists() else {}
    scope = "local" if project else "user"
    have = {ident for ident, entries in installed.items() for e in entries if e.get("scope") == scope
            and (not project or e.get("projectPath") and same(e["projectPath"], project))}
    if project is None:
        skills = [s for s in data["skills"] if s["group"] == "global"]
        plugins = [p for p in data["plugins"] if p["group"] == "global"]
    else:
        wanted = wanted or {s["name"] for s in data["skills"] for d in skill_dirs(data) if os.path.lexists(
            project / d / s["name"]) and not inside(project / d / s["name"], project)} | have & {p["id"] for p in data["plugins"]}
        skills, plugins = wanted_entries(data, wanted) if wanted else ([], [])
    expect = {s["name"]: clone_dir(s, home, root) / s["path"] for s in skills}
    fix = lambda name: f"python scripts/skills.py link {project} {name}" if project else "python scripts/setup.py"
    files = subprocess.run(["git", "ls-files", "--", *skill_dirs(data), *OLD], cwd=project, capture_output=True,
                           encoding="utf-8").stdout.splitlines() if project else []
    tracked = {(directory, line[len(directory) + 1:].split("/")[0]) for line in files
               for directory in [*skill_dirs(data), *OLD] if line.startswith(directory + "/")}
    rows, seen = [], set()
    for directory in [*skill_dirs(data), *OLD]:
        folder = base / directory
        if os.path.normcase(os.path.realpath(folder)) in seen:
            continue  # a folder linked to another, as .agents/skills to .claude/skills, is checked once
        seen.add(os.path.normcase(os.path.realpath(folder)))
        if directory not in OLD:
            rows += [("missing", folder / name, fix(name)) for name in expect if not os.path.lexists(folder / name)]
        for path in sorted(folder.iterdir()) if folder.is_dir() else ():
            if path.name.startswith(".") or path.name in APP:
                continue
            if not is_link(path) and (directory, path.name) in tracked:
                rows.append(("own", path, "the project's own skill"))
            elif directory in OLD:  # a link here goes wherever it points: no agent needs the folder
                rows.append(("old", path, "no agent needs this folder; prune removes the link" if is_link(path) else "remove by hand"))
            elif project and is_link(path) and inside(path, project):
                rows.append(("own", path, "the project's own skill"))
            elif path.name in expect:
                if not (is_link(path) and same(path, expect[path.name])):
                    rows.append(("wrong", path, f"should link {expect[path.name]}; fix by hand"))
            else:
                rows.append(("extra", path, "not in skills/sources.json; prune removes the link" if is_link(path) else "remove by hand"))
    want = {p["id"] for p in plugins if p.get("host", "claude") == "claude"}
    rows += [("missing", f"plugin {ident}", fix(ident)) for ident in sorted(want - have)]
    rows += [("extra", f"plugin {ident}", f"claude plugin uninstall {ident} --scope {scope}") for ident in sorted(have - want)]
    by_plugin = {ident: listed(Path(e["installPath"]) / "skills") for ident, entries in installed.items()
                 for e in entries if e.get("scope") == "user" and e.get("installPath")}
    if project:
        user = {path.name for path in (home / ".claude" / "skills").iterdir()} if (home / ".claude" / "skills").is_dir() else set()
        ours = project / ".claude" / "skills"
        rows += [("shadow", skill.parent, f"~/.claude/skills/{skill.parent.name} wins over it")
                 for skill in sorted(ours.glob("*/SKILL.md")) if skill.parent.name in user]
        rows += [("dup", ours / name, f"plugin {ident} lists it too")
                 for name in listed(ours) for ident, names in by_plugin.items() if name in names]
    else:
        config = home / ".codex" / "config.toml"
        try:
            import tomllib
        except ImportError:  # shortcut: Python 3.10 has no tomllib, so Codex plugins go unchecked there; drop at 3.11
            tomllib = None
        if config.exists() and tomllib:
            enabled = {ident for ident, value in tomllib.loads(config.read_text(encoding="utf-8")).get("plugins", {}).items()
                       if value.get("enabled", True) and ident.split("@")[-1] not in CODEX_APP}
            codex = {p["id"] for p in plugins if p.get("host") == "codex"}
            rows += [("missing", f"codex plugin {ident}", fix(ident)) for ident in sorted(codex - enabled)]
            rows += [("extra", f"codex plugin {ident}", "not in skills/sources.json") for ident in sorted(enabled - codex)]
    keep = set(data.get("keep", []))  # what the owner keeps outside the list, such as a skill an app installs
    rows = [("kept", where, "in the keep list") if status in ("extra", "old") and (where.name if isinstance(where, Path) else where.split()[-1])
            in keep else (status, where, detail) for status, where, detail in rows]
    counts = [f"{len(listed(base / '.claude' / 'skills'))} in {base / '.claude' / 'skills'}"]
    counts += [f"{len(names)} in plugin {ident}" for ident, names in sorted(by_plugin.items()) if not project and names]
    rows.append(("count", "skills Claude lists", ", ".join(counts)))
    return rows


def prune(project=None, wanted=(), apply=False, root=ROOT, home=Path.home()):
    """Remove the links doctor reports as extra or old; never a folder, a file or a plugin."""
    for status, path, detail in doctor(project, wanted, root, home):
        if status in ("extra", "old") and isinstance(path, Path) and is_link(path):
            if apply:
                os.rmdir(path) if os.name == "nt" else os.unlink(path)  # removes a junction, not what it points to
            print(f"{'removed' if apply else 'would remove'}  {path}")
        elif status in ("extra", "old"):
            print(f"left  {path}: {detail}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    command, args = sys.argv[1:2], [a for a in sys.argv[2:] if a != "--apply"]
    project = Path(args[0]).resolve() if args else None
    if project and command != ["global"] and not project.is_dir():
        sys.exit(f"{project} is not a folder.\n{__doc__}")
    if command == ["global"]:
        install_global()
    elif command == ["link"] and len(args) > 1:
        install_local(project, args[1:])
    elif command == ["doctor"]:
        rows = doctor(project, args[1:])
        for status, where, detail in rows:
            if status != "own":  # the project's own skills are counted, not listed
                print(f"{status:8} {where}  ({detail})")
        sys.exit(1 if any(status not in ("own", "count", "kept") for status, *_ in rows) else 0)
    elif command == ["prune"]:
        prune(project, args[1:], "--apply" in sys.argv)
    else:
        sys.exit(__doc__)
