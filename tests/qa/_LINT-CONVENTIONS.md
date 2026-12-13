# 用例书写约定（lint 可校验部分）

> 只列**机器能判**的约定。语义级 review（覆盖是否完整、AC 质量）仍在 qa-design-review。
> 跑法：`npx tsx scripts/lint-case-design.ts --domain <domain>`（qa.sh 的 case-review-design 节点会自动跑本 feature 的文件）

已有规则 C1–C8 见脚本头部注释。下面是 2026-08-13 demo-b 复盘后新增的 4 条。

## C9 — 硬约束必须有用例守护

**问题**：「Shipment status 至少选 1 项才可保存」只写在 `00-scope-and-traceability.md`，
85 条用例里没有任何一条守它 → 这个 P0 行为长期无人守，靠探索才撞到。

**约定**：`00-*.md` 元文档里的每条硬约束打锚点 `[[CON-<slug>]]`，case 行任意列引用 `CON-<slug>`。

```markdown
<!-- 00-scope-and-traceability.md -->
- [[CON-min-one-status]] Shipment status 至少选 1 项才可保存
```

```markdown
| TC-WES-018 | CON-min-one-status | 业务错误 | … | 一项不选时保存被拦 | P0 | … |
```

lint 会报：
- 声明了 `[[CON-x]]` 但没有 case 引用 → **error**（约束无用例守护）
- case 引用了 `CON-x` 但元文档没声明 → **error**（引用了不存在的约束）
- 元文档里像硬约束（含 必须/至少/不得/上限/最多…）但没打锚点 → **warn**（提醒补锚点）

不想被管的行加 `<!-- lint:C9-ignore -->`。

## C10 — 输入类控件必须有边界 + 业务错误用例

**问题**：Pending time 的阈值输入框（`hour(s)`）在 85 条里零覆盖 —— 边界/等价类/非法值全缺。

**约定**：domain 内一旦出现下列控件，必须**同时**存在 `边界场景` 和 `业务错误` 两类 case 提到它：

| 控件 | 触发词 |
| --- | --- |
| 阈值 / 时长输入 | 阈值、`hour(s)`、小时数、分钟数 |
| 数量上限 | 上限、最多 N、数量限制 |
| 长度 / 字符限制 | 字符、长度、位数 |
| URL / 地址输入 | URL 校验、地址格式、必须以 http |

缺哪类 → **warn** 并指出缺的是哪一类。

## C11 — 同一控件不得有互斥断言（用例过期检测）

**问题形态**：设计稿改了控件文案，新增了新 case 但旧 case 没废弃，两条并存且结论相反。

lint 报 **error** 的两种形态：
1. 同一个反引号控件名附近同时出现「默认开」和「默认关」
2. 同一控件的**肯定式与否定式两版文案**并存
   （`Do not send repeat notification` vs `Send repeat notifications` —— 归一化后同键）

**处理**：旧 case 标 `[SUPERSEDED v?.?.?]` 保留 ID，正文写"已废弃"并指向继承它的新 case
（归档行会自动跳过 active-case 内容检查）。

## C12 — 保存/提交必须断言反馈

**问题**：Save 点了没反应（无 toast、无内联报错、按钮也不置灰、根本不发请求），
现有 Layer 1–4 断言抓不到这种"静默失败"。

**约定**：case 的步骤里含 Save / 保存 / 提交 时，预期结果必须出现
成功 / 失败 / 提示 / 报错 / 校验 / 不可保存 / 被拒 / 拦 之一 → 否则 **warn**。

完整的横切断言清单见 [_SHARED-ASSERTIONS.md](_SHARED-ASSERTIONS.md)。
