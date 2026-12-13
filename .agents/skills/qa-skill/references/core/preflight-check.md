# QA Preflight

在进入任何测试设计、自动化整理或执行前，先完成前置检查。

## 必查项

### 输入与资料

- 当前 feature 的 PRD、需求说明或验收标准是否可定位
- 当前 feature 的设计稿、UX 说明或页面状态说明是否可定位
- 当前 feature 的前端设计、实现说明或相关改动文件是否可定位
- 当前 feature 的后端设计、契约说明、实现说明或相关改动文件是否可定位
- 当前 feature 已有的 QA 文档、E2E、接口自动化或 execution profile 约定是否可定位

### 测试对象

- 能否识别这是页面、接口还是混合需求
- 能否识别主流程、关键边界、错误处理和数据正确性风险
- Bug 修复是否已明确影响范围与回归点

### 环境与工具

- 页面环境是否可访问
- 接口环境是否可访问
- Playwright 是否具备运行条件
- HTTPRunner 是否具备运行条件

### 测试数据

- catalog `tests/qa/test-data/seeds/catalog.json` 是否存在（数据 source of truth，详见 `references/catalog-management.md`）
- catalog 是否覆盖当前 feature 需要的 seed key 与字段（无则先在 `00-test-data-planning` / case-design 阶段补 catalog）
- live verification 快照是否存在（`tests/e2e/seeds/current.json`，由 `tests/e2e/seeds/discover.ts` 产出，仅用于 drift detect）
- catalog ↔ live 是否存在漂移（任一漂移视为 P0）
- 主流程数据是否具备
- 异常流和边界数据是否具备
- 是否缺少特定权限账号、商家、项目、订单或其它业务实体

## 结果分级

只允许输出三种结论：

1. 全部通过：进入完整流程
2. 部分缺失：进入降级模式，并明确跳过项
3. 关键缺失：停止继续，先输出缺口和阻塞原因

## 建议输出

```md
## Preflight Check

- 输入文档：通过 / 缺失
- 设计资料：通过 / 缺失
- 前后端资料：通过 / 缺失
- 已有 QA 基线：通过 / 缺失
- 页面环境：通过 / 缺失
- 接口环境：通过 / 缺失
- Catalog `<domain>.json`：通过 / 缺失 / 部分覆盖
- Live verification 快照：通过 / 缺失（仅 drift detect 用）
- Catalog ↔ live 漂移：无 / 有（列具体 seed key）
- 测试数据：通过 / 缺失
- 自动化工具：通过 / 缺失

结论：完整执行 / 降级执行 / 阻塞
```
