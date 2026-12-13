![kb: every project knows your kb](.github/cover.png)

# knowledge base template

A personal knowledge base that AI agents maintain for you, built on [kb-template](https://github.com/balaboom123/kb-template). It follows Andrej Karpathy's [LLM Wiki](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f): you collect sources, the agent writes and keeps up the wiki. It is made for [Claude Code](https://code.claude.com/docs) and works with other agents too (Codex, Gemini CLI, Kimi Code, Copilot CLI, OpenCode, Kiro, Windsurf, Goose, Cursor); they all read the same rules in [AGENTS.md](AGENTS.md).

- **Every project knows your kb.** Each agent session reads a catalog with one line per wiki page, and opens a page only when its line matches the task.
- **Memory reaches every machine.** Agents in any project save durable facts (your preferences, decisions, lessons) as one-fact notes; a weekly "dream" files them into the wiki.
- **Rules that hold.** `scripts/check.py` runs before every commit and in GitHub Actions, and blocks anything that breaks the rules.
- **Upkeep on a schedule.** A monthly lint and a weekly dream run as agent tasks, and GitHub Actions checks that they change only what they may.
- **Updates that keep your notes.** The rules and scripts come from the template and your pages and settings stay yours, so a template update merges cleanly.

## Installation

Your kb is a private GitHub repository made from this template; you need Git, Python 3.10+, the [GitHub CLI](https://cli.github.com) signed in with `gh auth login`, and an AI coding agent such as Claude Code, Codex or Gemini CLI. Fill in the `<...>` parts of the prompt below and paste it into your agent, on this machine and on each machine after it. The agent follows [INSTALL.md](INSTALL.md) and asks you only what it needs: how it should reply to you and which language your wiki is in.

```text
Install my private knowledge base. My kb repository: <its URL, or "none" to create a
private one from the template balaboom123/kb-template>. Clone it to <a folder, such as
~/kb>, then read INSTALL.md in that folder and follow it.
```

## Set up a machine (every machine once)

Each machine you use needs a clone of your kb and one run of `python ~/kb/scripts/setup.py` (`python3` on macOS and Linux); the Installation prompt does both. Setup only adds: it points Claude Code and every other agent on the machine at the kb's rules, pulls the kb when a session starts, and installs your global skills, and [INSTALL.md](INSTALL.md) step 3 lists each change. Run it again after you install another agent or add a skill.

By hand: on kb-template, click **Use this template** and make the repository **private** (never fork it: a fork of a public repository is public). Then clone and set up, and follow [INSTALL.md](INSTALL.md) from step 4:

```bash
git clone https://github.com/<you>/<your-kb>.git ~/kb
python ~/kb/scripts/setup.py
```

## Update from the template

Tell your agent "update the kb from the template". It follows the Update workflow in AGENTS.md: it fetches kb-template, tells you what will change, merges it while keeping your files, runs the check and the tests, then commits and pushes. The monthly lint tells you when there is something to update. By hand:

```bash
git remote add upstream https://github.com/balaboom123/kb-template.git   # once
git fetch upstream
git merge upstream/main   # the first time after "Use this template": add --allow-unrelated-histories
```

An update brings scripts that run on your machine, so read what changed in `scripts/`, `.githooks/` and `.github/` before you merge.

## Layout

```
kb/
├─ AGENTS.md     rules for agents (read by Codex and other agents too)
├─ CLAUDE.md     one line, @AGENTS.md, so Claude Code reads the same rules
├─ INSTALL.md    the steps an agent follows to set up the kb on a machine
├─ global.md     the few rules every session on every machine loads; imports me.md and index.md
├─ me.md         yours: your own rules for every session, and the wiki's language
├─ index.md      yours: catalog of all wiki pages; agents read it first
├─ log.md        yours: append-only history
├─ raw/          yours: sources as saved, never edited
│  ├─ assets/    images
│  └─ memory/    one-fact notes agents save from any project
├─ wiki/         yours: pages the agent maintains
├─ skills/       yours: your own skills, and sources.json, the skills and plugins each machine installs
├─ scripts/      check.py enforces the rules; setup.py sets up a machine; skills.py installs skills; plugins.py restores plugins; test_check.py tests them
├─ LICENSE       MIT, for the template's files
├─ .githooks/    runs check.py before every commit
└─ .github/      GitHub Actions runs check.py and the tests after every push; CONTRIBUTING.md
```

Entries marked "yours" belong to you: the template never changes them after you start. Everything else comes from the template; change it there (see Contribute), so your next update stays clean. Agents do not reliably follow written rules, so `scripts/check.py` enforces them before each commit and after each push, and blocks anything that breaks them.

## Usage

| Task | How |
|---|---|
| Save a web page | Obsidian Web Clipper into `raw/`, or tell the agent "save this URL to the kb" |
| Turn a source into wiki pages | "ingest raw/xxx.md" |
| Look something up | "check the kb: ..." |
| Health check | "lint the kb" (also runs monthly, see below) |
| Add a reusable prompt | Write `skills/<name>/SKILL.md`, list it in `skills/sources.json`, then, on each machine, run `python scripts/setup.py` for a `global` skill, or `python scripts/skills.py link <project> <group or skill>...` for any other: a group name links every skill and plugin in that group, and you can name several groups and single skills at once |
| Change your own rules every session loads | Edit `me.md`; each machine gets it at its next `git pull` |
| Get the template's improvements | "update the kb from the template" (see below) |

Run `git pull` before you start and `git push` when you finish.

## How agents reach it

Every Claude Code session on a set-up machine loads `global.md` and, through it, `me.md` and the catalog `index.md`: about one line per wiki page. Other agents cannot import it, so a line in each one's own rules file (such as `~/.codex/AGENTS.md` or `~/.gemini/GEMINI.md`) tells it to read the same files when a session starts. So an agent in any project knows what the kb holds and opens a page when its line matches the task. Nothing else is loaded up front.

Memory flows back in two ways. An agent pushes a one-fact note to `raw/memory/` as it works (the "Memory" section of `global.md`), which reaches the kb at once from any machine. Agents also write Claude Code auto memory on their own, and each machine's weekly catch-up files its durable facts into the wiki, so a fact no agent saved as a note still arrives.

## Scheduled maintenance

`check.py` covers the mechanical rules on every commit and push. Scheduled agent runs handle the rest. They push straight to `main`. What they may change is in AGENTS.md under "Unattended runs", and GitHub Actions fails a push that breaks it. Skim each run's diff; undo a bad run with `git revert`.

| Run | Where | When | What it does |
|---|---|---|---|
| Lint | Cloud scheduled task at claude.ai/code on your kb repo, model Sonnet | Monthly | Fixes mechanical problems, records judgment findings in `wiki/open-findings.md`, reports template updates |
| Dream | Cloud scheduled task on your kb repo, model Sonnet | Weekly | Files the memory notes agents saved in `raw/memory/` into the wiki |
| Dream catch-up | On each machine ([INSTALL.md](INSTALL.md) step 7) | Weekly | Same, plus the durable facts in that machine's Claude Code auto memory |

- Cloud runs use your Claude subscription. Do not put an `ANTHROPIC_API_KEY` in the cloud environment, or runs may be billed to API credits.
- A desktop app task runs only while the app is open; a missed run starts at the next launch.
- `python scripts/check.py --pending` lists raw files and memory notes not ingested yet.

Lint prompt sample:
```text
Run the scheduled lint of this knowledge base. Read AGENTS.md and follow its "Lint"
workflow under the "Unattended runs" rules. Push directly to main, not to a claude/
branch.
```

Dream prompt sample (cloud):
```text
Run the scheduled dream of this knowledge base. Read AGENTS.md and follow its "Dream"
workflow under the "Unattended runs" rules. Push directly to main, not to a claude/
branch.
```

Local catch-up prompt sample:
```text
Run the dream catch-up of my knowledge base. It is the git repo at ~/kb. Go to ~/kb,
read AGENTS.md, and follow its "Dream" workflow under the "Unattended runs" rules,
including commit and push to main. If nothing is worth keeping, change nothing. Reply
with a short list of the wiki pages you changed.
```

## Built on

The method is Karpathy's LLM Wiki. The rules also draw on:

- [Effective context engineering for AI agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents) (Anthropic): load context just in time, which is why you read the index first and then only the pages you need.
- [llms.txt](https://llmstxt.org/): the format of `index.md`.
- [Agent Skills](https://agentskills.io) and [Claude Code skills](https://code.claude.com/docs/en/skills): the format of `skills/`.
- [AGENTS.md](https://agents.md/) and [Claude Code memory](https://code.claude.com/docs/en/memory): one rules file for every tool; `CLAUDE.md` imports it.
- [File over app](https://stephango.com/file-over-app) (Steph Ango): plain Markdown with standard links, readable without any particular app.
- [Claude Code best practices](https://code.claude.com/docs/en/best-practices): rules that must hold are enforced by a check, not just written here.

## Contribute

Fixes and better rules are welcome: every kb gets them at its next update. See [CONTRIBUTING](.github/CONTRIBUTING.md). Your agent can open the pull request from your own kb without sharing any of your notes.

## License

[MIT](LICENSE), for the template's files. Your pages, sources and notes stay yours.
