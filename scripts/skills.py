"""Install the agent skills listed in skills/sources.json: the global set on this machine, or a group in one project.

Usage:
  python scripts/skills.py global                            global skills and Claude plugins (setup.py runs this)
  python scripts/skills.py link <project> <group|name>...    local skills and Claude plugins for one project

Each third-party repo is cloned once into ~/skills-src/<owner>__<repo>, and every link points there, so a
`git pull` in the clone updates every project. A skill is linked into the skills/ folder of all four tools
(.claude, .agents, .codex, .gemini). In a project, the links are added to .git/info/exclude so they are never
committed, and a plugin is installed with `--scope local` (.claude/settings.local.json, also never committed).
It only adds: anything already at a link path is left alone and reported.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = (".claude", ".agents", ".codex", ".gemini")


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


def source_dir(entry, home, root):
    """The folder holding the skill's SKILL.md; clones its repo first if this machine lacks it."""
    clone = root if entry["repo"] == "kb" else home / "skills-src" / entry["repo"].replace("/", "__")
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


def link_skills(entries, base, home, root):
    """Link each skill into every tool's skills/ folder under `base`."""
    for entry in entries:
        target = source_dir(entry, home, root)
        for tool in TOOLS:
            link(base / tool / "skills" / entry["name"], target)


def install_plugins(plugins, scope, cwd):
    claude = shutil.which("claude")  # the full path: on Windows a bare name only finds .exe, not npm's claude.cmd
    if plugins and not claude:
        print("SKIP  Claude plugins: no `claude` on PATH")
        return
    for plugin in plugins:
        # adding a marketplace that is already there only fails harmlessly
        subprocess.run([claude, "plugin", "marketplace", "add", plugin["marketplace"]], cwd=cwd, capture_output=True)
        run = subprocess.run([claude, "plugin", "install", plugin["id"], "--scope", scope],
                             cwd=cwd, capture_output=True, encoding="utf-8")
        status = "plugin" if run.returncode == 0 else "FAIL "
        last = ((run.stdout or run.stderr).strip().splitlines() or [""])[-1]
        print(f"{status} {plugin['id']} ({scope}) {last}")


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
    link_skills([s for s in data["skills"] if s["group"] == "global"], home, home, root)
    install_plugins([p for p in data["plugins"] if p["group"] == "global"], "user", home)


def install_local(project, wanted, root=ROOT, home=Path.home()):
    data = sources(root)
    pick = lambda items, key: [i for i in items if i["group"] in wanted or i[key] in wanted]
    skills, plugins = pick(data["skills"], "name"), pick(data["plugins"], "id")
    unknown = set(wanted) - {i["group"] for i in data["skills"] + data["plugins"]} - {s["name"] for s in skills} - {p["id"] for p in plugins}
    if unknown or "global" in wanted:
        sys.exit(f"not a local group or entry in skills/sources.json: {', '.join(sorted(unknown | {'global'} & set(wanted)))}")
    # exclude first: git lists the files inside a junction, so a run that stops partway must not leave links to commit
    exclude(project, [f"{tool}/skills/{s['name']}" for s in skills for tool in TOOLS])
    link_skills(skills, project, home, root)
    install_plugins(plugins, "local", project)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1:2] == ["global"]:
        install_global()
    elif sys.argv[1:2] == ["link"] and len(sys.argv) > 3:
        install_local(Path(sys.argv[2]).resolve(), sys.argv[3:])
    else:
        sys.exit(__doc__)
