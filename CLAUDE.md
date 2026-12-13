# CLAUDE.md

本仓库的代理接入说明集中在 `AGENTS.md`，请先读它：

@AGENTS.md

## Claude Code 专用补充

- QA 技能在 `.agents/skills/qa-skill/`；`.claude/skills` 是指向它的软链，因此 `/qa-skill` 可直接被发现。如果软链在你的系统上失效，把 `.agents/skills/qa-skill` 复制或再软链到 `~/.claude/skills/` 即可。
- 大任务用子代理并行时，**同一个 feature 的节点不要并行**（`state.yaml` 会被并发写坏）；不同 feature 之间可以并行。
- 需要改被测系统代码时，先读该系统的 `CLAUDE.md` / 代码库约定，本 kit 不规定后端/前端实现风格。
- 常用命令收口在 `scripts/qa.sh`，不要手写 `state.yaml` 或直接改 `tests/qa/<feature>/` 下的状态文件。