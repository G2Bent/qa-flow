# tests/qa/test-data/

测试数据在这里只有一件事：**可入库的兜底真值**（catalog）与联调资料索引。

```
tests/qa/test-data/
├── README.md          本文件
└── seeds/
    └── catalog.json    seed 真值：seedKey + notes + envs.<env>
```

## 能放什么

- `seeds/catalog.json`：`seedKey` → 固定真值。环境不可达时 loader 回退到这里，用例仍可跑
- 联调资料**索引**：账号在哪个环境、谁的 app-key 找谁要

## 不能放什么

- **明文凭证 / token / 私钥**（进了 git 就当作已泄露）
- 从线上随手抓的值（catalog 的语义是「可复现的基准」，不是「昨天线上长什么样」）
- 期望值反推来源（实现驱动断言是反模式，见 `references/catalog-management.md` §0）

## 怎么用

```bash
# spec 里取值（catalog 优先，回退 current.json，都没有则抛错）
import { seed, hasSeed } from '../../seeds/loader'
const note = seed('sample-active')

# 条件用例先守卫
if (hasSeed('sample-tagged-4')) { ... }
```

数据层完整规则：`.agents/skills/qa-skill/references/catalog-management.md`
三种造数策略（API 造数 / seed discovery / catalog 兜底）：`docs/INTEGRATION.md`
