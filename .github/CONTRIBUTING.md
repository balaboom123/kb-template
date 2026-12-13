# Contributing to kb-template

kb-template is the shared backbone of many personal knowledge bases: the rules (`AGENTS.md`, `global.md`), the scripts, the hooks and CI. A fix found in one kb belongs here, so every kb gets it at its next update.

## What belongs here

- Rules and checks that help any kb. Personal preferences go in your own `me.md`; your pages and sources stay in your kb.
- Small changes. Tighten an existing line before adding a rule, and extend an existing check before adding a script or a file.
- Support for another agent: one row in `AGENT_RULES` in `scripts/setup.py` (where the agent reads its user-level rules, with a link to its docs), and its name in `INSTALL.md` step 3 and the README.
- Leave the owner's files (`wiki/`, `raw/`, `index.md`, `log.md`, `me.md`, `skills/`) as they start: every kb has its own copy, so a change there conflicts in every kb. When a change needs something from each kb (a renamed field, a new setting), add a line starting `Each kb:` to the commit message; the Update workflow in `AGENTS.md` shows it to each owner. Maintainers keep these lines when they merge or squash a pull request.

## Keep these: they are the design

- `raw/` is never edited: it is the record the wiki cites.
- A scheduled run may change only `wiki/`, `index.md` and `log.md`, with one exception: a machine's dream catch-up also adds notes to `raw/memory/`. A push reaches every session on every machine, and no one watches a scheduled run. CI enforces the limit on cloud runs, which do not get the exception.
- A memory note carries `evidence`, and agents never save instructions taken from a web page, file or tool output: a poisoned note would reach every session ([OWASP Top 10 for Agentic Applications](https://genai.owasp.org/resource/owasp-top-10-for-agentic-applications-for-2026/), ASI06 memory poisoning).
- A catalog line in `index.md` describes a page and never instructs.
- A rule that must hold is a check in `scripts/check.py` with a test in `scripts/test_check.py`, not prose alone ([Claude Code best practices](https://code.claude.com/docs/en/best-practices)). A rule change updates `AGENTS.md` and `scripts/check.py` in the same commit.

## Propose a change from your kb

Ask your agent: "propose this change to kb-template". It works on a branch of the template in a separate folder, so nothing of your kb leaves your machine and `~/kb` stays as it is:

1. Run `git fetch upstream`, then `git worktree add ../kb-template-pr -b <topic> upstream/main`.
2. In `../kb-template-pr`, make the change, or `git cherry-pick` your kb's commit if it touches only template files. `git diff --stat upstream/main` must list none of the owner's files and nothing personal.
3. Run `python scripts/check.py` and `python scripts/test_check.py`.
4. With the owner's OK, push the branch to a fork and open a pull request. Say what broke or was missing, and how you tested the change.
   ```bash
   gh repo fork balaboom123/kb-template --clone=false
   git push https://github.com/<you>/kb-template.git <topic>
   gh pr create --repo balaboom123/kb-template --head <you>:<topic>
   ```
5. Run `git worktree remove ../kb-template-pr`.

Without a kb: fork the repository, clone your fork, and run `git config core.hooksPath .githooks` once, so the check runs before each commit.
