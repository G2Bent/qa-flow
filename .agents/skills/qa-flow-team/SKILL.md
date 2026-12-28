---
name: qa-flow-team
description: Use when a task needs the full qa-flow QA workflow (requirement clauses, test points, cases, reviews, automation, execution, close gate) with separate author and reviewer roles, or when installing the qa-flow engine into the current project.
---

# qa-flow-team

This skill is an entry wrapper for the self-contained qa-flow engine. It works in Codex, Claude Code, Cursor and any Agent Skills host without cloning this repository.

## Where is the engine?

Resolve `ENGINE_ROOT` from the location of this file: walk up until you find `scripts/qa.sh` — that
directory is the engine root (it also holds `skills/qa-skill/SKILL.md` or `.agents/skills/qa-skill/SKILL.md`, and `templates/`).

- Installed from the expert package (`qa-flow-team/skills/qa-skill`): `ENGINE_ROOT` = the package root.
- Installed from this repository: `ENGINE_ROOT` = the repository root.

## How to use it in the current project

1. Export the project root so artifacts land here, not in the engine:
   ```bash
   export QA_FLOW_HOME="$(pwd)"
   ```
2. Read the authoritative rules first: `<ENGINE_ROOT>/skills/qa-skill/SKILL.md` (or
   `.agents/skills/qa-skill/SKILL.md`), then the sub-skill for the current node and the step prompt
   from `templates/flows/`.
3. Run the state machine with `<ENGINE_ROOT>/scripts/qa.sh`:
   ```bash
   bash <ENGINE_ROOT>/scripts/qa.sh init <feature>
   bash <ENGINE_ROOT>/scripts/qa.sh doctor --for design
   bash <ENGINE_ROOT>/scripts/qa.sh enter <feature> gap-analysis
   bash <ENGINE_ROOT>/scripts/qa.sh complete <feature> gap-analysis --artifact <path>
   bash <ENGINE_ROOT>/scripts/qa.sh status <feature>
   bash <ENGINE_ROOT>/scripts/qa.sh can-close <feature>
   ```
4. Respect the three hard rules: state only moves through `qa.sh`, artifacts come from generators
   (never hand-written HTML reports), and a failing gate sends you back to the owning node.

## Author / reviewer split

`case-review-design` and `case-review-execution` require `--reviewer != --author`. Run the design,
automation, execution and report nodes as `qa-author` (`--author qa-author`), and the two review nodes
as `qa-reviewer` (`--reviewer qa-reviewer`). When running as a single model, simulate the two roles as
separate passes and never reuse the same identity for both sides.
