# kb

A personal knowledge base that AI agents maintain for you, built on [kb-template](https://github.com/balaboom123/kb-template). It follows Andrej Karpathy's [LLM Wiki](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f): you collect sources, the agent writes and keeps up the wiki. It is made for [Claude Code](https://code.claude.com/docs) and works with other agents too (Codex, Gemini CLI, Copilot CLI, OpenCode, Kiro, Windsurf, Goose, Cursor); they all read the same rules in [AGENTS.md](AGENTS.md).

- **Every project knows your kb.** Each agent session reads a catalog with one line per wiki page, and opens a page only when its line matches the task.
- **Memory reaches every machine.** Agents in any project save durable facts (your preferences, decisions, lessons) as one-fact notes; a weekly "dream" files them into the wiki.
- **Rules that hold.** `scripts/check.py` runs before every commit and in GitHub Actions, and blocks anything that breaks the rules.
- **Upkeep on a schedule.** A monthly lint and a weekly dream run as agent tasks; a cloud run may change only the wiki, the catalog and the log.
- **Updates that keep your notes.** The rules and scripts come from the template and your pages and settings stay yours, so a template update merges cleanly.

## Installation

Your kb is a private GitHub repository made from this template, cloned to a folder on each machine you use. Your agent installs it: you paste one prompt, it follows [INSTALL.md](INSTALL.md), and you answer its questions.

You need a GitHub account, Git, Python 3.10 or newer, and an AI coding agent (Claude Code, Codex, Gemini CLI or another). Install the [GitHub CLI](https://cli.github.com) and sign in once with `gh auth login`, so the agent can create and clone the repository for you.

**1. Pick a name and a folder.** A name for the repository, such as `kb`, and a folder for the clone, such as `~/kb` or `D:\kb`. Any folder works: setup links `~/kb` to it, and every agent finds the kb there.

**2. Paste a prompt into your agent**, with the `<...>` parts filled in.

To start a new kb:

```text
Install my private knowledge base from kb-template. Create a private GitHub repository named <kb-name> from the template balaboom123/kb-template, clone it to <kb-folder>, then read INSTALL.md in that folder and follow it.
```

To install a kb you already have: on your next machine, or one you made with **Use this template**:

```text
Install my private knowledge base on this machine. My repository is <repository-URL>. Clone it to <kb-folder>, then read INSTALL.md in that folder and follow it.
```

**3. Answer the agent.** It checks your tools, sets up the machine, and asks how agents should reply to you and which language your wiki is written in. At the end it tells you what is left for you:
- signing in to GitHub, if you have not;
- in Cursor, pasting one line into Settings → Rules ([INSTALL.md](INSTALL.md) step 4);
- scheduling the upkeep runs (see Scheduled maintenance).

**4. Check that it works.** Open a new agent session in any other folder and ask `Where is my knowledge base, and what language is its wiki in?` The agent should answer `~/kb` and the language you chose without searching for them. If it does not, run `python ~/kb/scripts/setup.py` again and read the lines that start with `SKIP` or `warning`.

Then use it from any project: "save <URL> to the kb", "ingest raw/<file>.md", "check the kb: ..." (see Usage).

**By hand.**

1. On [kb-template](https://github.com/balaboom123/kb-template), click **Use this template** → **Create a new repository**, and make it **private**: it will hold your notes. Do not fork it to start a kb: a fork of a public repository is public.
2. Set up your machine (next section).
3. Edit `me.md`: how agents should reply to you, and `language:`, the language your wiki is written in.
4. In any project, ask your agent to "save <URL> to the kb", and later "check the kb: ...".

## Set up a machine (once per machine)

Your agent does this when it follows [INSTALL.md](INSTALL.md). By hand:

1. Clone your kb and run the setup script (`python3` on macOS/Linux):
   ```bash
   git clone https://github.com/<you>/<your-kb>.git ~/kb
   ```
   ```bash
   python ~/kb/scripts/setup.py
   ```
   The script is safe to run again and only adds things:
   - turns on the pre-commit check;
   - links `~/kb` to the clone, if the clone lives somewhere else;
   - links each global skill in `skills/sources.json` into `~/.claude/skills` and the other tools' skills folders, and installs the global Claude plugins;
   - writes `~/.claude/rules/kb.md`, one line that imports `global.md`, so every session loads the kb's rules, `me.md` and the catalog;
   - adds a line to the rules file of each other agent installed on the machine (Codex, Gemini CLI, Copilot CLI, OpenCode, Kiro, Windsurf, Goose) that tells it to read the same files, since they cannot import Claude Code's rule; the list is `AGENT_RULES` in `scripts/setup.py`, and [INSTALL.md](INSTALL.md) covers any other agent, and Cursor;
   - adds a session-start hook to `~/.claude/settings.json` that pulls the kb in the background, so the catalog a session loads is at most one session old;
   - allows agents in any project to save a memory note to the kb without a permission prompt.

   It never touches `~/.claude/CLAUDE.md`, and adds only that one line to another agent's rules file: those files stay yours, for rules of that one machine. Run it again after you install another agent.
2. Schedule the weekly catch-up (see Scheduled maintenance).
   - Windows and macOS: in the Claude desktop app, create a weekly scheduled task with the local catch-up prompt.
   - Linux (no desktop app): add a cron job, Mondays at 09:00:
     ```bash
     (crontab -l 2>/dev/null; echo "0 9 * * 1 cd ~/kb && $(command -v claude) -p 'Run the dream catch-up of this knowledge base. Read AGENTS.md and follow its Dream workflow under the Unattended runs rules, including commit and push to main. If nothing is worth keeping, change nothing.' --model sonnet --permission-mode auto >> ~/.claude/kb-catchup.log 2>&1") | crontab -
     ```
     A cron job stops when the Claude sign-in expires; `claude setup-token` makes a long-lived one for unattended jobs.
3. Optional: open the folder as an Obsidian vault. `.obsidian/app.json` already sets Markdown links and saves images to `raw/assets/`. In the [Obsidian Web Clipper](https://obsidian.md/clipper) template, set Note location to `raw`.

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
├─ scripts/      check.py enforces the rules; setup.py sets up a machine; skills.py installs skills; test_check.py tests them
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
| Add a reusable prompt | Write `skills/<name>/SKILL.md`, list it in `skills/sources.json`, then run `python scripts/setup.py` again on each machine |
| Change your own rules every session loads | Edit `me.md`; each machine gets it at its next `git pull` |
| Get the template's improvements | "update the kb from the template" (see below) |

Run `git pull` before you start and `git push` when you finish.

## How agents reach it

Every Claude Code session on a set-up machine loads `global.md` and, through it, `me.md` and the catalog `index.md`: about one line per wiki page. Other agents cannot import it, so a line in each one's own rules file (such as `~/.codex/AGENTS.md` or `~/.gemini/GEMINI.md`) tells it to read the same files when a session starts. So an agent in any project knows what the kb holds and opens a page when its line matches the task. Nothing else is loaded up front.

Memory flows back in two ways. An agent pushes a one-fact note to `raw/memory/` as it works (the "Memory" section of `global.md`), which reaches the kb at once from any machine. Agents also write Claude Code auto memory on their own, and each machine's weekly catch-up files its durable facts into the wiki, so a fact no agent saved as a note still arrives.

## Scheduled maintenance

`check.py` covers the mechanical rules on every commit and push. Scheduled agent runs handle the rest. They push straight to `main` under the "Unattended runs" rules in AGENTS.md, and may change only `wiki/`, `index.md` and `log.md`; GitHub Actions fails a cloud run's push that changes anything else. Skim each run's diff; undo a bad run with `git revert`.

| Run | Where | When | What it does |
|---|---|---|---|
| Lint | Cloud scheduled task at claude.ai/code on your kb repo, model Sonnet | Monthly | Fixes mechanical problems, records judgment findings in `log.md`, reports template updates |
| Dream | Cloud scheduled task on your kb repo, model Sonnet | Weekly | Files the memory notes agents saved in `raw/memory/` into the wiki |
| Dream catch-up | On each machine (setup step 2) | Weekly | Same, plus the durable facts in that machine's Claude Code auto memory |

- Cloud runs use your Claude subscription. Do not put an `ANTHROPIC_API_KEY` in the cloud environment, or runs may be billed to API credits.
- A desktop app task runs only while the app is open; a missed run starts at the next launch.
- `python scripts/check.py --pending` lists raw files and memory notes not ingested yet.

Lint prompt:
```text
Run the scheduled lint of this knowledge base. Read AGENTS.md and follow its "Lint" workflow under the "Unattended runs" rules. Push directly to main, not to a claude/ branch.
```

Dream prompt (cloud):
```text
Run the scheduled dream of this knowledge base. Read AGENTS.md and follow its "Dream" workflow under the "Unattended runs" rules. Push directly to main, not to a claude/ branch.
```

Local catch-up prompt:
```text
Run the dream catch-up of my knowledge base. It is the git repo at ~/kb. Go to ~/kb, read AGENTS.md, and follow its "Dream" workflow under the "Unattended runs" rules, including commit and push to main. If nothing is worth keeping, change nothing. Reply with a short list of the wiki pages you changed.
```

## Update from the template

Tell your agent "update the kb from the template". It follows the Update workflow in AGENTS.md: it fetches kb-template, tells you what will change, merges it while keeping your files, runs the check and the tests, then commits and pushes. The monthly lint tells you when there is something to update. By hand:

```bash
git remote add upstream https://github.com/balaboom123/kb-template.git   # once
git fetch upstream
git merge upstream/main   # the first time after "Use this template": add --allow-unrelated-histories
```

An update brings scripts that run on your machine, so read what changed in `scripts/`, `.githooks/` and `.github/` before you merge.

## Contribute

Fixes and better rules are welcome: every kb gets them at its next update. See [CONTRIBUTING](.github/CONTRIBUTING.md). Your agent can open the pull request from your own kb without sharing any of your notes.

## License

[MIT](LICENSE), for the template's files. Your pages, sources and notes stay yours.
