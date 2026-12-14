# CLAUDE.md

The agent integration guide for this repository lives in `AGENTS.md`. Read it first:

@AGENTS.md

## Claude Code specifics

- The QA skill lives in `.agents/skills/qa-skill/`; `.claude/skills` is a symlink to it, so `/qa-skill` is discovered automatically. If the symlink does not survive on your system, copy or re-link `.agents/skills/qa-skill` into `~/.claude/skills/`.
- When parallelizing large tasks across sub-agents, **never run nodes of the same feature in parallel** (concurrent writes corrupt the state file); different features may run in parallel.
- When you need to change the system under test, read its own `CLAUDE.md` / repository conventions first — this kit does not dictate backend or frontend implementation style.
- Routine commands live in `scripts/qa.sh`. Do not hand-write `state.yaml` or edit state files under `tests/qa/<feature>/` directly.
