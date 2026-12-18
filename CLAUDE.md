@AGENTS.md

## Claude Code

- Stay in this checkout on `main` (AGENTS.md, Working agreements): no
  worktree sessions or worktree subagents, which make branches of their own.
- Project skills: each `.claude/skills/<name>` is a link to
  `.agents/skills/<name>`. Edit the files under `.agents/skills/`; there is
  one copy.
- On Windows, clone with symlinks enabled (Developer Mode on, then
  `git config core.symlinks true` before checkout), or the skill links arrive
  as plain text files and Claude Code finds no skills.
- Personal instructions and settings go in `CLAUDE.local.md` and
  `.claude/settings.local.json`; both are ignored by git.
