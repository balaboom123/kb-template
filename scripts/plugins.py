"""Restore plugins through their host's installer. Custom hosts use the protocol in INSTALL.md."""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path


BUILTINS = {"claude", "codex", "gemini", "kimi", "kimi-code"}


def adapter(root, host):
    return root / "skills" / f"plugin-adapter-{host}.py"


def validate(plugin, root):
    host = plugin.get("host", "claude")
    if not isinstance(host, str) or not re.fullmatch(r"[a-z][a-z0-9-]*", host):
        raise ValueError("invalid plugin host")
    if host not in BUILTINS and not adapter(root, host).is_file():
        raise ValueError(f"unknown plugin host {host}; supply skills/plugin-adapter-{host}.py")
    market = host in {"claude", "codex"}
    source_key = "marketplace" if market else "source"
    for key in ("id", "group", source_key):
        value = plugin.get(key)
        if not isinstance(value, str) or not value.strip() or value.startswith("-"):
            raise ValueError(f"{host} plugin needs a valid {key}")
    if market and not re.fullmatch(r"[\w.-]+@[\w.-]+", plugin["id"]):
        raise ValueError(f"{host} plugin id must be name@marketplace")
    if host in BUILTINS - {"claude"} and plugin["group"] != "global":
        raise ValueError(f"{host} plugins require group global")


def run(args, cwd):
    # npm exposes .cmd shims on Windows. Refuse shell syntax before passing data to a shim.
    if Path(args[0]).suffix.lower() in {".cmd", ".bat"} and any(
            re.search(r'[&|<>^%!"()\r\n]', arg) for arg in args[1:]):
        raise ValueError("shell metacharacter in a Windows batch argument")
    return subprocess.run(args, cwd=cwd, capture_output=True, encoding="utf-8", errors="replace")


def output(result):
    if result.returncode:
        detail = (result.stderr or result.stdout).strip()
        raise ValueError(detail or f"installer exited {result.returncode}")
    return result.stdout


def records(text, key=None):
    data = json.loads(text)
    rows = data[key] if key else data
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError("unexpected plugin inventory")
    return rows


def kimi_home(home):
    # A caller supplying an isolated home must never inherit a live user profile.
    override = os.environ.get("KIMI_CODE_HOME")
    if override and home.resolve() == Path.home().resolve():
        return Path(override).expanduser().resolve()
    return home / ".kimi-code"


def normalize_source(value):
    value = value.rstrip("/")
    match = re.fullmatch(r"(?:(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/))?([\w.-]+/[\w.-]+)", value, re.I)
    if match:
        return "https://github.com/" + match[1].lower().removesuffix(".git")
    return value


class UnverifiedSource(ValueError):
    pass


def check_source(actual, expected):
    if not isinstance(actual, str) or not actual.strip():
        raise UnverifiedSource("host did not report the source")
    if normalize_source(actual) != normalize_source(expected):
        raise ValueError("CONFLICT: source differs from the KB entry")


def nested_source(row, key):
    metadata = row.get(key)
    return metadata.get("source") if isinstance(metadata, dict) else None


def marketplace_present(host, plugin, command):
    market = plugin["id"].split("@")[1]
    text = output(command("plugin", "marketplace", "list", "--json"))
    rows = records(text, "marketplaces" if host == "codex" else None)
    matches = [row for row in rows if row["name"] == market]
    if len(matches) > 1:
        raise ValueError("CONFLICT: ambiguous marketplace name")
    if not matches:
        return False
    row = matches[0]
    if host == "codex":
        actual = nested_source(row, "marketplaceSource")
    elif row.get("source") == "github":
        actual = row.get("repo")
    elif row.get("source") in ("git", "url"):
        actual = row.get("url")
    else:
        actual = None
    check_source(actual, plugin["marketplace"])
    return True


def direct_installed(rows, key, plugin):
    matches = [row for row in rows if row[key] == plugin["id"]]
    if len(matches) > 1:
        raise ValueError("CONFLICT: ambiguous plugin name")
    if not matches:
        return False
    row = matches[0]
    actual = nested_source(row, "installMetadata") if key == "name" else row.get("source")
    check_source(actual, plugin["source"])
    return True


def installed(host, plugin, scope, cwd, command):
    ident = plugin["id"]
    if host == "codex":
        market = ident.split("@")[1]
        rows = records(output(command("plugin", "list", "--marketplace", market, "--json")), "installed")
        for row in rows:
            if row["pluginId"] == ident and row["installed"]:
                check_source(nested_source(row, "marketplaceSource"), plugin["marketplace"])
                return True
        return False
    if host == "claude":
        rows = records(output(command("plugin", "list", "--json")))
        present = any(row["id"] == ident and row["scope"] == scope and
                      (scope == "user" or row.get("projectPath") and Path(row["projectPath"]).resolve() == cwd)
                      for row in rows)
        if present and not marketplace_present(host, plugin, command):
            raise UnverifiedSource("installed plugin has no registered marketplace")
        return present
    if host == "gemini":
        rows = records(output(command("extensions", "list", "--output-format", "json")))
        return direct_installed(rows, "name", plugin)
    if host == "kimi":
        result = command("plugin", "info", ident)
        if result.returncode == 1 and result.stderr.strip() == f"Error: Plugin '{ident}' not found":
            return False
        output(result)
        raise UnverifiedSource("plugin info does not report the source")
    # Kimi Code exposes its installed plugin registry and an interactive installer.
    directory = kimi_home(cwd)
    registry = directory / "plugins" / "installed.json"
    if not registry.exists():
        return False
    return direct_installed(records(registry.read_text(encoding="utf-8"), "plugins"), "id", plugin)


def install_native(host, plugin, scope, command):
    if host == "kimi-code":
        raise ValueError(f"in Kimi Code run /plugins install {plugin['source']}, then rerun setup")
    if host == "kimi":
        output(command("plugin", "install", plugin["source"]))
        return
    if host == "gemini":
        output(command("extensions", "install", plugin["source"], "--consent", "--skip-settings"))
        return

    market = plugin["id"].split("@")[1]

    if not marketplace_present(host, plugin, command):
        output(command("plugin", "marketplace", "add", plugin["marketplace"]))
        if not marketplace_present(host, plugin, command):
            raise ValueError(f"source did not provide marketplace {market}")
    if host == "codex":
        output(command("plugin", "add", plugin["id"]))
    else:
        output(command("plugin", "install", plugin["id"], "--scope", scope))


def restore(plugin, scope, cwd, root):
    host = plugin.get("host", "claude")
    label = f"{host} {plugin['id']} ({scope})"
    if host not in BUILTINS:
        def custom(action):
            args = [sys.executable, str(adapter(root, host)), action, plugin["id"], plugin["source"], scope]
            return run(args, cwd)

        result = custom("status")
        if result.returncode == 3:
            print(f"SKIP  {label}: host unavailable")
            return
        if result.returncode != 10:
            output(result)
            print(f"ok    {label}")
            return
        output(custom("install"))
        output(custom("status"))
    else:
        if scope == "local" and host != "claude":
            raise ValueError(f"{host} has no local plugin installer")
        cli = shutil.which("kimi" if host == "kimi-code" else host)
        if not cli:
            print(f"SKIP  {label}: CLI unavailable")
            return

        def command(*args):
            return run([cli, *args], cwd)

        if installed(host, plugin, scope, cwd, command):
            print(f"ok    {label}")
            return
        install_native(host, plugin, scope, command)
        if not installed(host, plugin, scope, cwd, command):
            raise ValueError("installer returned success but the plugin is missing from its inventory")
    print(f"plugin {label}")


def install_plugins(plugins, scope, cwd, root):
    failed = False
    for plugin in plugins:
        try:
            validate(plugin, root)
            restore(plugin, scope, cwd, root)
        except UnverifiedSource as exc:
            host = plugin.get("host", "claude")
            if host in {"claude", "codex"}:
                failed = True
            print(f"UNVERIFIED  {host} {plugin['id']}: {exc}", file=sys.stderr)
        except (KeyError, ValueError, TypeError, OSError) as exc:
            failed = True
            print(f"FAIL  {plugin.get('host', 'claude')} {plugin.get('id')}: {exc}", file=sys.stderr)
    if failed:
        sys.exit("Plugin restore incomplete. Check FAIL and UNVERIFIED messages above.")
