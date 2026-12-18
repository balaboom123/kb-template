# Install

How to set up this knowledge base on a machine. An agent (Claude Code, Codex, Gemini CLI or another) follows these steps for its owner; a person can too. On a second machine the same steps apply, and the ones already done are skipped. Before a step that changes something outside the kb folder, tell the owner what it will do. At the end, tell the owner what you did and what is left for them.

1. **Check the tools.** Run `git --version`, `python --version` (`python3` on macOS and Linux; it must be 3.10 or newer) and `gh auth status`. If one is missing, tell the owner how to install it, and install it only with their OK. Signing in to GitHub (`gh auth login`) is the owner's to do. Without gh, the owner can make the repository on GitHub as in step 2 and give you its URL to clone with git.
2. **Get the kb.** If `~/kb` already holds the owner's kb, go on to step 3. Clone into the folder the owner named, or `~/kb` if they named none; step 3 links `~/kb` to it.
   - The owner already has a kb repository (from another machine, or made with **Use this template**): `gh repo clone <repository> "<folder>"`, or `git clone <URL> "<folder>"` without gh.
   - A new kb: run `gh repo create <name> --private --template balaboom123/kb-template` (name `kb` if the owner named none), then clone it as above. The repository must be private, because it will hold the owner's notes. Never fork kb-template: a fork of a public repository is public. If the clone comes out empty, GitHub has not finished copying the template: wait a few seconds, delete the folder and clone again.
3. **Set up the machine.** In the kb folder, run `python scripts/setup.py`. It only adds, so it is safe to run again: the pre-commit check, the `~/kb` link, `~/.claude/rules/kb.md` for Claude Code, a line in the rules file of each other agent installed on this machine (Codex, Gemini CLI, Kimi Code, Copilot CLI, OpenCode, Kiro, Windsurf and Goose: `AGENT_RULES` in `scripts/setup.py`), a session-start pull, permission to save memory notes, and the global skills and plugins declared in `skills/sources.json` (see below). The session-start pull keeps the catalog a session loads at most one session old. It never touches `~/.claude/CLAUDE.md`, and adds only that line to another agent's rules file (when it creates OpenCode's file, also a line that keeps OpenCode following `~/.claude/CLAUDE.md`): those files stay the owner's, for rules of that one machine. Report every line of its output that starts with `SKIP` or `warning`. After the owner installs another agent, run it again.
4. **Any other agent.** If you are an agent that is not Claude Code and not in that list, add this line to your own user-level rules file, after anything already in it:
   ```text
   Before you start work in a session, read ~/kb/global.md and the files its `@` lines name (~/kb/me.md, ~/kb/index.md), and follow them: they are the rules of my knowledge base.
   ```
   Then suggest the owner send kb-template a row for your agent in `AGENT_RULES` ([CONTRIBUTING](.github/CONTRIBUTING.md)), so every kb gets it. Cursor keeps its user rules in its settings, not in a file: ask the owner to paste the line into Cursor Settings → Rules.
5. **Write `me.md`.** Skip this step if `me.md` no longer holds the template's text. Ask the owner, one question at a time, how agents should reply (language, length, tone) and which language the wiki is written in. Put the wiki's language in `language:` in the frontmatter and the reply rules under `## Replies`. Keep it short: every session loads it.
6. **Check and save.** In the kb folder, run `python scripts/check.py` and `python scripts/test_check.py`, and fix every error. If you changed `me.md`, commit it with message `edit: set up me.md` and push.
7. **Scheduled upkeep.** Tell the owner about the three scheduled runs in the README's "Scheduled maintenance" section: a monthly lint and a weekly dream as cloud scheduled tasks at claude.ai/code, and a weekly dream catch-up on this machine (a scheduled task in the Claude desktop app on Windows and macOS, a cron job on Linux). They need Claude Code; with other agents only, ask one to "dream the kb" now and then. If you can create scheduled tasks yourself, offer to, and create them only with the owner's OK.
   On Linux, the catch-up is this cron job, Mondays at 09:00:
   ```bash
   (crontab -l 2>/dev/null; echo "0 9 * * 1 cd ~/kb && $(command -v claude) -p 'Run the dream catch-up of this knowledge base. Read AGENTS.md and follow its Dream workflow under the Unattended runs rules, including commit and push to main. If nothing is worth keeping, change nothing.' --model sonnet --permission-mode auto >> ~/.claude/kb-catchup.log 2>&1") | crontab -
   ```
   A cron job stops when the Claude sign-in expires; `claude setup-token` makes a long-lived one for unattended jobs.
8. **Obsidian (optional).** If the owner uses Obsidian, tell them they can open the kb folder as a vault: `.obsidian/app.json` already sets Markdown links and saves images to `raw/assets/`. In the [Obsidian Web Clipper](https://obsidian.md/clipper) template, set Note location to `raw`.

Then tell the owner how to use the kb: in any project, "save <URL> to the kb", "ingest raw/<file>.md", "check the kb: ...". The README lists the rest.

## Restoring skills and plugins

Keep the desired installs in `skills/sources.json`. Setup links global skills under `.claude/skills`, which Claude Code reads, and `.agents/skills`, which Codex, Gemini CLI, Antigravity and Kimi Code read. `python scripts/skills.py doctor [<project> [<group|name>...]]` lists what differs from the file (for a project with no group or name given, what it already links): missing links, links and copies it does not list, links left in the old `.codex/skills` and `.gemini/skills`, plugins installed outside it, and a project skill that a personal skill or a plugin also provides. `python scripts/skills.py prune [<project>] --apply` removes the stray links; without `--apply` it only lists them, and given groups or names it removes the links to everything else. List in the optional top-level `"keep"` the names the owner keeps outside the file on purpose, such as a skill an app installs: `doctor` shows them as kept and `prune` leaves them. A harness that scans a different directory can use the optional top-level list `"skill_dirs": [".example/skills"]`. These paths apply in both the home directory and projects. [Kimi skill locations](https://moonshotai.github.io/kimi-code/en/customization/skills)

Each row in `plugins` represents one installation. The same ID can appear once per host. For example:

```json
{"host": "codex", "id": "example@catalog", "marketplace": "https://github.com/owner/catalog.git", "group": "global"}
```

| Host | Fields in addition to `id` and `group` | Restore behavior |
|---|---|---|
| `claude` (default for existing rows) | `marketplace` | Claude Code installs in user or local scope. |
| `codex` | `marketplace` | Codex registers the source as needed and installs `name@marketplace` globally. |
| `gemini` | `source` (extension repo URL) | Gemini CLI lists extensions as JSON and installs the named extension globally. Listing an extension authorizes installation with consent. Configure its settings in Gemini. |
| `kimi` | `source` (plugin URL) | The Python Kimi CLI with `kimi plugin info/install` installs globally. |
| `kimi-code` | `source` (plugin URL) | The newer Kimi Code uses its in-app `/plugins install`. Setup checks its registry and reports the exact action for a missing plugin. |

Run `python scripts/setup.py` on a new machine and again after installing a missing CLI. Setup leaves disabled plugins disabled. It checks the Claude marketplace registration and Codex marketplace and installation metadata. A conflicting source (`CONFLICT`) or unverifiable marketplace (`UNVERIFIED`) fails restore without replacing the registration. Gemini and Kimi check reported install sources when available. Missing origin metadata (including Python Kimi's info output) produces an `UNVERIFIED` warning and leaves the installed plugin alone. These checks compare reported locations, not package contents. Installer or inventory errors produce a failing exit status. Only listed plugins are considered. The host selects the version available from the declared source and handles sign-in. [Codex marketplaces](https://developers.openai.com/plugins/build/plugins) · [Gemini extensions](https://geminicli.com/docs/extensions/) · [Kimi CLI plugins](https://moonshotai.github.io/kimi-cli/en/customization/plugins.html) · [Kimi Code plugins](https://moonshotai.github.io/kimi-code/en/customization/plugins.html)

For another plugin system, keep a Python adapter in the owner's KB at `skills/plugin-adapter-<host>.py` and use that host with `id`, `source` and `group`. Setup calls it with four arguments: `status|install ID SOURCE user|local`. Its working directory is the user's home or the selected project. For `status`, exit 0 for present, 10 for missing, 3 for unavailable and any other code for failure. For `install`, return 0 after installing with the host's native interface. Setup queries status again to verify the install. The adapter must reject unsupported scopes and keep status read-only. It travels with the manifest to the next machine.
