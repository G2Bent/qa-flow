#!/usr/bin/env python3
"""
qa-flow-selftest — 端到端自检 qa flow 的每个门禁是否真的会拦。

由来（2026-08-19）：门禁逐个单测都「通过」，但把一个全新需求真正走一遍才发现
它们在关键时刻不生效。本文件把那次端到端验证固化成可重跑的回归套件 ——
**每条断言都对应一个当时真实存在的缺陷**，注释里标了缺陷编号。

它会在真实目录树里造一个合成 feature（默认 `flowselftest`），跑完 10 个节点，
逐个注入反例验证阻断，最后清理干净。不打任何真实环境（probe 用本地合成 JSON）。

用法：
  python3 scripts/qa-flow-selftest.py            # 跑全部，结束后清理
  python3 scripts/qa-flow-selftest.py --keep     # 保留产物便于排查
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
F = "flowselftest"

FUNC = f"tests/qa/functional/{F}"
REPORTS = f"tests/qa/reports/{F}"
API = f"tests/qa/functional/{F}"
SPECS = f"tests/e2e/specs/{F}"
INTEG = f"tests/integration/{F}"
GAP = f"tests/qa/functional/{F}"
WF = f"tests/qa/workflows/{F}.json"

PASSED: list[str] = []
FAILED: list[str] = []


def sh(cmd: list[str], timeout: int = 240) -> tuple[int, str]:
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=timeout)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def qa(*args: str) -> tuple[int, str]:
    return sh(["bash", "scripts/qa.sh", *args])


def write(rel: str, text: str) -> None:
    path = os.path.join(ROOT, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def check(name: str, ok: bool, detail: str = "") -> None:
    (PASSED if ok else FAILED).append(name)
    print(f"  {'✓' if ok else '✗'} {name}")
    if not ok and detail:
        print("      " + detail.strip().replace("\n", "\n      ")[:600])


def expect_block(name: str, out: str, rc: int, must_contain: str) -> None:
    """门禁必须拦住，且理由里要出现指定关键字（防止「因为别的原因恰好拦住了」）。"""
    check(name, rc != 0 and must_contain in out,
          f"rc={rc} 期望包含 {must_contain!r}\n{out}")


def expect_pass(name: str, out: str, rc: int) -> None:
    check(name, rc == 0, f"rc={rc}\n{out}")


# ---------------------------------------------------------------------------
# 素材
# ---------------------------------------------------------------------------

PRD_PATH = "product/prds/product/flowselftest.md"

PRD = """# selftest 合成需求

## 需求描述
- 推送开关 X：打开后事件触发会推送，关闭则不推送，刷新后保持当前值
- 阈值：用户可填 1-720（单位小时），决定推送聚合窗口

## 验收标准
| 条款 | 验收口径 |
| --- | --- |
| AC-001 | 开关 on / off / persist 三态行为正确，且改完配置运行时真的生效 |
| AC-002 | 阈值 1-720 可用；0 / 721 / 非数字 / 空值均被拒并有明确提示 |

## 硬约束
- 开关关闭时阈值不参与判定

## 风险
- 阈值单位为小时，端到端等待成本高，本轮以后端读模型代替

## 待确认项
- 暂无：组合态由 CON-combo 约束，行为模型已登记
"""

SCOPE_BAD_NO_CLAUSE = """# selftest 差异分析

- 需求类型：产品需求
- 需求来源：product/prds/product/flowselftest.md
- 判定基线：PRD「验收标准」章节的 AC 条款

## 差异清单
- 新增开关 X，开=推送，关=不推送

## 风险
TBD

## 待确认项
- 无
"""

SCOPE_BAD_PLACEHOLDER = """# selftest 范围

- 需求类型：产品需求
- 需求来源：product/prds/product/flowselftest.md
- 判定基线：PRD「验收标准」章节的 AC 条款

## 差异清单
- AC-001 新增开关 X，开=推送，关=不推送
- AC-002 阈值输入框，范围 1-720

## 风险
TBD

## 待确认项
- 无
"""

SCOPE_GOOD = """# selftest scope

- Requirement type: product
- Requirement source: product/prds/product/flowselftest.md
- Baseline: the AC clauses in the PRD's acceptance-criteria section

## Gap list
- AC-001 adds switch X: on = push, off = no push
- AC-002 adds a threshold input, range 1-720

## Hard constraints
- [[CON-combo]] the threshold does not apply while the switch is off

## Risks
- AC-001 and AC-002 interact: the combined state is undefined in the requirement, so behavior is ambiguous
- The 720 upper bound needs consistent handling on both sides

## Open questions
- none: the PRD defines both clauses and the upstream review left nothing open
"""

ENUM_DOC = """# selftest 枚举

## 枚举清单
| 枚举 | 值域 |
| --- | --- |
| 文件家族 | A、B、C |
| 通道类型 | X、Y |

## 风险
- 两个枚举的组合态未定义

## 待确认项
- 暂无：评审无遗留（见上游 PRD）
"""

MODEL_BAD_KEYS = """feature: flowselftest
toggles:
  - id: push-switch
    name: 推送开关 X
number_inputs:
  - id: threshold
invariants:
  - id: CON-x
    desc: 键名写错（应为 text）
"""

MODEL_GOOD = """feature: flowselftest
jira: SELFTEST-1

controls:
  - id: push-switch
    name: 推送开关 X
    kind: toggle
    default: off

  - id: threshold
    name: 阈值
    kind: number_input
    domain: {min: 1, max: 720, unit: hour}

effect_chains:
  - control: push-switch
    path: [admin_ui, subscription_store, push_worker]
    cache: [worker_in_memory]

invariants:
  - id: CON-combo
    text: 开关关闭时阈值不生效

waivers: []
"""

# V1/V2：领域自有编号族（≥3 成员且前缀含连字符才算条款族）+ 散文里的外部文档引用
OWN_NUMBERING = """# selftest 自有编号

## 产品规则
| 编号 | 规则 |
| --- | --- |
| RULE-ST-001 [[CON-RULE-ST-001]] | 开关控制是否推送 |
| RULE-ST-002 [[CON-RULE-ST-002]] | 阈值范围 1-720 |
| RULE-ST-003 [[CON-RULE-ST-003]] | 开关关闭时阈值不生效 |

## 风险
- 三条规则的组合态未在需求中定义
- 执行账号须符合 PRD AC-99 的访问限制（引用外部文档，不是本需求条款）

## 待确认项
- 暂无：评审无遗留（见上游 PRD 评审记录）
"""

# V2：评审文档里的编号是过程条目，不是需求条款
REVIEW_DOC = """# selftest 用例设计评审

## 评审发现
| 编号 | 状态 | 严重度 | 位置 | 说明 |
| --- | --- | --- | --- | --- |
| DR-ST-001 | resolved | High | 01-cases.md | 双侧边界已补齐 |
| DR-ST-002 | resolved | Medium | 01-cases.md | 场景类型合法 |
| DR-ST-003 | deferred | Low | 00-scope.md | 组合态歧义待 PM 确认 |

## 风险
- DR-ST-003 未收敛前组合态断言为 Conditional

## 待确认项
- 暂无：其余两项已 resolved（见上方表格）
"""

CASE_ROWS = [
    ("TC-FS-001", "AC-001", "正向流程", "开关", "开关打开后触发事件收到推送", "P0",
     "有评论且 endpoint valid", "1. 打开开关 X 2. Save 3. 触发事件",
     "[Layer 2] Save 200 成功 [Layer 3] DOM 终态：开关 on、保存成功提示 [Layer 4] 收到推送；OBL-push-switch-on"),
    ("TC-FS-002", "AC-001", "逆向流程", "开关", "开关关闭后触发事件收不到推送", "P0", "同上",
     "1. 关闭开关 X 2. Save 3. 触发事件",
     "[Layer 2] Save 成功 [Layer 3] DOM 终态：开关 off、保存成功提示 [Layer 4] 不收到推送；OBL-push-switch-off"),
    ("TC-FS-003", "AC-001", "正向流程", "开关", "开关状态刷新后回显一致", "P1", "同上",
     "1. 保存 2. 刷新页面",
     "[Layer 2] 保存成功 [Layer 3] DOM 终态：刷新后仍为已保存值 [Layer 4] 无回退；OBL-push-switch-persist"),
    ("TC-FS-004", "AC-001", "正向流程", "开关", "配置改完运行时真生效（不只验落库）", "P0", "同上",
     "1. 改开关 2. 不重启直接触发事件",
     "[Layer 2] 保存成功 [Layer 3] DOM 终态：新值回显 [Layer 4] 推送按新值生效；OBL-push-switch-effect-takes-effect"),
    ("TC-FS-005", "AC-001", "正向流程", "开关", "subscription_store 读到变更后的值", "P1", "同上",
     "1. 改开关并保存 2. 查 store",
     "[Layer 2] 保存成功 [Layer 3] DOM 终态：新值回显 [Layer 4] store 读到新值；OBL-push-switch-effect-consumer-subscription_store"),
    ("TC-FS-006", "AC-001", "正向流程", "开关", "push_worker 读到变更后的值", "P1", "同上",
     "1. 改开关并保存 2. 查 worker 配置",
     "[Layer 2] 保存成功 [Layer 3] DOM 终态：新值回显 [Layer 4] worker 读到新值；OBL-push-switch-effect-consumer-push_worker"),
    ("TC-FS-007", "AC-001", "正向流程", "开关", "worker 内存缓存在变更后失效", "P1", "同上",
     "1. 改开关并保存 2. 不重启 worker 触发事件",
     "[Layer 2] 保存成功 [Layer 3] DOM 终态：新值回显 [Layer 4] 缓存失效按新值推送；OBL-push-switch-effect-cache-worker_in_memory"),
    ("TC-FS-008", "AC-002", "边界场景", "阈值", "阈值下界 1 可保存且生效", "P0", "同上",
     "1. 填 1 2. Save 3. 触发",
     "[Layer 2] Save 200 成功 [Layer 3] DOM 终态：显示 1、保存成功提示 [Layer 4] 按 1 生效；OBL-threshold-boundary_min"),
    ("TC-FS-009", "AC-002", "边界场景", "阈值", "阈值上界 720 可保存且生效", "P0", "同上",
     "1. 填 720 2. Save 3. 触发",
     "[Layer 2] Save 200 成功 [Layer 3] DOM 终态：显示 720、保存成功提示 [Layer 4] 按 720 生效；OBL-threshold-boundary_max"),
    ("TC-FS-010", "AC-002", "业务错误", "阈值", "阈值 0 被拒且有明确提示", "P0", "同上",
     "1. 填 0 2. Save",
     "[Layer 2] 不发请求或返回失败 [Layer 3] DOM 终态：报错「范围 1-720」 [Layer 4] 配置不变；OBL-threshold-invalid_below_min"),
    ("TC-FS-011", "AC-002", "业务错误", "阈值", "阈值 721 被拒且有明确提示", "P0", "同上",
     "1. 填 721 2. Save",
     "[Layer 2] 不发请求或返回失败 [Layer 3] DOM 终态：报错「范围 1-720」 [Layer 4] 配置不变；OBL-threshold-invalid_above_max"),
    ("TC-FS-012", "AC-002", "业务错误", "阈值", "阈值非数字被拒且有明确提示", "P1", "同上",
     "1. 填 abc 2. Save",
     "[Layer 2] 保存失败 [Layer 3] DOM 终态：报错提示 [Layer 4] 配置不变；OBL-threshold-invalid_nonnumeric"),
    ("TC-FS-013", "AC-002", "业务错误", "阈值", "阈值空值被拒且有明确提示", "P1", "同上",
     "1. 清空 2. Save",
     "[Layer 2] 保存失败 [Layer 3] DOM 终态：报错「不能为空」 [Layer 4] 配置不变；OBL-threshold-empty"),
    ("TC-FS-014", "AC-001", "逆向流程", "组合", "开关关闭时阈值不生效", "P0", "同上",
     "1. 关开关 2. 改阈值并保存 3. 触发事件",
     "[Layer 2] 保存成功 [Layer 3] DOM 终态：阈值不参与判定 [Layer 4] 阈值不生效且不推送；OBL-CON-combo CON-combo"),
]

RISK_BLOCK = """
## 风险和不覆盖项
- worker 缓存 TTL 未从代码取证，TC-FS-007 依赖手工等待，存在时序假阴性风险
- 阈值单位为小时，TC-FS-008/009 端到端需等待 ≥1h，本轮以后端读模型 + worker 日志代替
"""


def cases_md(cols: int = 10) -> str:
    """cols=10 规范格式；cols=7 用于复现「列数不足被静默丢弃」。"""
    if cols == 10:
        hdr = "| 用例 ID | 条款 | 场景类型 | 模块 | 标题 | 优先级 | 前置条件 | 步骤 | 预期结果 | 建议执行归属 |"
        sep = "|" + "---|" * 10
        body = "\n".join("| " + " | ".join([*r, "Playwright"]) + " |" for r in CASE_ROWS)
    else:
        hdr = "| 用例 ID | 标题 | 优先级 | 前置 | 步骤 | 预期结果 | 建议执行归属 |"
        sep = "|" + "---|" * 7
        body = "\n".join(
            f"| {r[0]} | {r[4]} | {r[5]} | {r[6]} | {r[7]} | {r[8]} | Playwright |" for r in CASE_ROWS)
    return f"# selftest 用例\n\n## 功能测试用例\n\n{hdr}\n{sep}\n{body}\n{RISK_BLOCK}"


PROBES = """feature: flowselftest
vars:
  env: staging
probes:
  - id: switch-config-shape
    desc: 合成 probe（不打真实环境），仅用于验证差分门禁
    cmd: python3 -c "import json;print(json.dumps({'data':{'endpoints':[{'version':'v1','push_enabled':True,'threshold':24}]}}))"
    extract: .data.endpoints
    sort_by: version
    keep: [version, push_enabled, threshold]
expected_changes: []
"""

SPEC = """import { test, expect } from '@playwright/test'

// TC-FS-001
test('TC-FS-001 开关打开后收到推送', async ({ page }) => {
  await page.goto('/settings')
  await page.getByTestId('push-switch').check()
  await page.getByRole('button', { name: 'Save' }).click()
  await expect(page.getByText('Saved')).toBeVisible()
  await expect(page.getByTestId('push-switch')).toBeChecked()
})

// TC-FS-002
test('TC-FS-002 开关关闭后不推送', async ({ page }) => {
  await page.goto('/settings')
  await page.getByTestId('push-switch').uncheck()
  await page.getByRole('button', { name: 'Save' }).click()
  await expect(page.getByText('Saved')).toBeVisible()
  await expect(page.getByTestId('push-switch')).not.toBeChecked()
})
"""

API_YML = """config:
  name: flowselftest api
teststeps:
  - name: "TC-FS-005 subscription_store 读到新值"
    request:
      method: GET
      url: "/v1/settings"
    validate:
      - check: status_code
        assert: equals
        expect: 200
      - check: body.data.push_enabled
        assert: equals
        expect: true
      - {check: '${rt($response)}', comparator: less_than, expect: 700}
"""


def stub_yml() -> str:
    """同质空心壳：N 个 step 断言完全相同 —— G5 必须识破。"""
    ids = [r[0] for r in CASE_ROWS[2:]]
    steps = "\n".join(f"""  - name: "{i} 覆盖"
    request:
      method: GET
      url: "/v1/settings"
    validate:
      - check: status_code
        assert: equals
        expect: 200
      - {{check: '${{rt($response)}}', comparator: less_than, expect: 700}}""" for i in ids)
    return f"config:\n  name: stub\nteststeps:\n{steps}\n"


def manifest(waiver_key: str = "case_id", drop_approver: bool = False) -> str:
    ids = [r[0] for r in CASE_ROWS[2:]]
    w = []
    for i in ids:
        e = {waiver_key: i, "reason": "自检合成 feature，仅落地示例脚本", "date": "2026-08-19"}
        if not drop_approver:
            e["approved_by"] = "selftest"
        w.append(e)
    return json.dumps({
        "feature": F, "build": "001", "default_profile": "full",
        "profiles": {"full": {"desc": "完整执行"}},
        # manifest 必须列全 SoT 里的用例 —— 2026-08-20 新增的漂移检查抓到本 fixture
        # 自己在说谎：manifest 只列 3 条而用例 md 有 14 条，manifest 驱动的门禁
        # （field_matrix / 豁免 / 负控台账）对另外 11 条完全失效。
        "functional_cases": [
            {"case_id": r[0], "title": r[4], "priority": r[5],
             "execution_type": "Playwright"}
            for r in CASE_ROWS
        ],
        "api_cases": [{"case_id": "TC-FS-005", "title": "settings 读模型", "priority": "P1"}],
        "field_matrix": [
            {"field_path": "data.push_enabled", "endpoint": "GET /v1/settings", "data_type": "bool",
             "priority": "P0", "status": "covered", "covered_by_api_case": "TC-FS-005",
             "file": f"{INTEG}/99-api.yml", "locator": "body.data.push_enabled"},
            {"field_path": "ui.push-switch", "endpoint": "UI /settings", "data_type": "bool",
             "priority": "P0", "status": "covered", "covered_by_api_case": "TC-FS-001",
             "file": f"{SPECS}/switch.spec.ts", "locator": "getByTestId('push-switch')"},
        ],
        "automation_waivers": w,
    }, ensure_ascii=False, indent=2)


REVIEW_DESIGN = """# selftest 用例设计评审

- 评审人: selftest-reviewer
- 被审节点: case-design
- 评审依据: 需求条款 / 行为模型 / 用例表（按合约不读实现代码）

## 检查项
| 检查项 | 结论 | 证据 |
| --- | --- | --- |
| 需求条款是否全部落成用例 | 通过 | AC-001 见 TC-FS-001 / TC-FS-004，AC-002 见 TC-FS-008 / TC-FS-011 |
| 行为模型义务是否全覆盖 | 通过 | 14 条 obligation 均挂到 TC-FS-001..TC-FS-014 |
| 边界是否双侧成对 | 通过 | TC-FS-008 / TC-FS-009 与 TC-FS-010 / TC-FS-011 成对 |
| 是否验「改完真生效」而非只验落库 | 通过 | TC-FS-004 的 Layer 4 覆盖运行时生效链 |

## 评审发现
- 零发现：本轮逐条核了条款映射、义务挂载、双侧边界、生效链四处，未发现阻塞项
- 查证点 1：AC-001 → TC-FS-001 / TC-FS-002 / TC-FS-003
- 查证点 2：AC-002 → TC-FS-008 / TC-FS-009 / TC-FS-010 / TC-FS-011
- 查证点 3：OBL-push-switch-effect-takes-effect → TC-FS-004，另 OBL-CON-combo 见 TC-FS-014

## 结论
Pass
"""

REVIEW_EXEC = """# selftest 执行设计评审

- 评审人: selftest-reviewer-2
- 被审节点: execution-design
- 评审依据: manifest / 执行设计文档 / 现有脚本（wire 级实现设计）

## 检查项
| 检查项 | 结论 | 证据 |
| --- | --- | --- |
| 字段矩阵是否指向真实 locator | 通过 | field_matrix 两行分别见 TC-FS-005 与 TC-FS-001 的脚本映射 |
| 接口用例是否落到 HTTPRunner | 通过 | TC-FS-005 映射到 integration 用例 99-api.yml |
| 自动化归属是否可执行 | 通过 | TC-FS-001 / TC-FS-002 映射到 Playwright 脚本 |
| 未落地项是否显式豁免 | 通过 | TC-FS-003 至 TC-FS-014 均在 manifest 豁免清单中，且带 approved_by |

## 评审发现
- 零发现：字段矩阵、脚本映射、豁免清单三处逐项核对，未发现阻塞项
- 查证点 1：data.push_enabled 在 TC-FS-005 断言
- 查证点 2：ui.push-switch 在 TC-FS-001 断言
- 查证点 3：OBL-threshold-boundary_max 见 TC-FS-009 归属映射

## 结论
Pass
"""

EXEC_DESIGN = f"""# selftest 执行设计

## 执行设计范围
- 14 条功能用例 + 1 条接口用例

## 功能用例执行归属映射
| 用例 ID | 归属 | 文件 |
| --- | --- | --- |
| TC-FS-001 | Playwright | {SPECS}/switch.spec.ts |
| TC-FS-002 | Playwright | {SPECS}/switch.spec.ts |
| TC-FS-005 | HTTPRunner | {INTEG}/99-api.yml |

## 接口测试用例
| 用例 ID | 接口 | 说明 |
| --- | --- | --- |
| TC-FS-005 | GET /v1/settings | 读模型返回变更后的 push_enabled |

## 字段覆盖矩阵
见 manifest field_matrix：data.push_enabled、ui.push-switch 均 covered

## 自动化文件映射
- {SPECS}/switch.spec.ts
- {INTEG}/99-api.yml

## 执行 Profile 计划
- full：全部 14 条

## 风险和不覆盖项
- 阈值单位为小时，端到端等待以 worker 日志替代，存在时序假阴性风险
"""


def verdict_table(prefix: str = "") -> str:
    rows = ["| 用例 ID | 判定 | 证据 |", "| --- | --- | --- |"]
    rows += [f"| {r[0]} | PASS | {REPORTS}/baselines/before.json |" for r in CASE_ROWS]
    return prefix + "\n".join(rows)


def exec_report(total: int = 14) -> str:
    return f"""# selftest 执行报告 2026-08-19

## 执行 Profile
- full

## 测试执行结果
- 用例总数 {total} 条：14 PASS / 0 FAIL

## 逐条结果
{verdict_table()}

## Lighthouse 性能监控
LH_OPT_OUT: 自检合成 feature，无真实页面可注册

## 可视化报告
- 本地: [flowselftest-full-qa-report-2026-08-19.html](flowselftest-full-qa-report-2026-08-19.html)
UPLOAD_BLOCKED: 自检合成 feature，不上传合成报告

## 风险和不覆盖项
- 11 条自动化已在 manifest 显式豁免，真实需求需补齐脚本
"""


FINAL_REPORT = f"""# selftest 最终测试报告

## 测试范围
- 14 条功能用例（AC-001 / AC-002）

## 执行 Profile
- full

## 测试执行结果
- 用例总数 14 条：14 PASS / 0 FAIL / 0 BLOCKED

## 逐条结果
{verdict_table()}

## 覆盖摘要
- 条款 AC-001 / AC-002 全覆盖；obligation 14/14；自动化 3/14 + 11 条显式豁免

## 覆盖情况
- 行为差分：before → after 非预期差异 0 处

## 断言强度 lint 摘要
- mode: strict，new vs baseline 0

## 人工发布检查
| 检查项 | 结论 | 证据 |
| --- | --- | --- |
| 发布前置条件 | 已确认 | selftest 2026-12-13 复核环境可达 |
| 回滚方式 | 通过 | 回滚脚本见 RUNBOOK 第 6 节 |
| 监控与告警 | 通过 | 面板截图 selftest-dashboard.png |

## Lighthouse 性能监控
LH_OPT_OUT: 自检合成 feature，无真实页面可注册

## 性能结果
| 场景 | 类型 | p95 | 错误率 | rps | 结论 |
| --- | --- | --- | --- | --- | --- |
| smoke | smoke | 88ms | 0 | 42.7 | pass |

## 缺陷清单
- 无缺陷：自检合成需求

## 发布结论
- 可发布

## 风险和不覆盖项
- 11 条自动化已显式豁免，真实需求需补齐脚本后才可依赖回归
"""


# ---------------------------------------------------------------------------
# 清理
# ---------------------------------------------------------------------------

def cleanup() -> None:
    for rel in [FUNC, REPORTS, API, SPECS, INTEG]:
        shutil.rmtree(os.path.join(ROOT, rel), ignore_errors=True)
    for rel in [WF, PRD_PATH, f"{GAP}/01-gap-analysis.md"]:
        try:
            os.remove(os.path.join(ROOT, rel))
        except OSError:
            pass


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", action="store_true", help="结束后保留产物便于排查")
    args = ap.parse_args()

    for rel in (FUNC, PRD_PATH):
        if os.path.exists(os.path.join(ROOT, rel)):
            print(f"[ERR] {rel} 已存在 —— 先清理再跑（上次 --keep 的残留？）")
            return 2

    print(f"=== qa flow 自检 (feature={F}) ===\n")

    # ---- 环境自检：doctor 必须能按阶段判定，且设计阶段不要求浏览器 ----
    print("[0] doctor · 环境自检")
    rc, out = sh([sys.executable, "scripts/qa-doctor.py", "--for", "design", "--json"])
    detail = out
    try:
        report = json.loads(out)
        ok = rc == 0 and report.get("target") == "design" and isinstance(report.get("items"), list)
    except json.JSONDecodeError:
        ok = False
    check("doctor 在 design 阶段可通过（不要求浏览器）", ok, detail)

    try:
        # ---- 缺陷 F1：全新需求还没有 functional 目录时，G1/G2 曾静默 return [] ----
        print("[1] gap-analysis · 全新 feature 无 functional 目录")
        write(PRD_PATH, PRD)          # 需求必须先落库，否则需求来源无法解析
        write(f"{GAP}/01-gap-analysis.md", SCOPE_BAD_NO_CLAUSE)
        qa("enter", F, "gap-analysis")
        rc, out = qa("complete", F, "gap-analysis", "--artifact", f"{GAP}/01-gap-analysis.md")
        expect_block("F1 无条款编号必须拦（路径直检兜底）", out, rc, "没有任何条款编号")
        expect_block("G2 占位章节必须拦", out, rc, "holds only a placeholder")
        os.remove(os.path.join(ROOT, f"{GAP}/01-gap-analysis.md"))

        # ---- G1/G2 在有 functional 目录时 ----
        print("\n[2] gap-analysis · functional 目录已存在")
        write(f"{FUNC}/00-scope.md", SCOPE_BAD_PLACEHOLDER)
        rc, out = qa("complete", F, "gap-analysis", "--artifact", f"{FUNC}/00-scope.md")
        expect_block("G2 风险/待确认项写 TBD 必须拦", out, rc, "holds only a placeholder")
        write(f"{FUNC}/00-scope.md", SCOPE_GOOD)
        rc, out = qa("complete", F, "gap-analysis", "--artifact", f"{FUNC}/00-scope.md")
        expect_pass("gap-analysis 合规产物放行", out, rc)

        # ---- V1/V2/V3：G1 的条款词表（用 demo-e 真需求验证时发现）----
        print("\n[2b] G1 条款词表")
        write(f"{FUNC}/00-own-numbering.md", OWN_NUMBERING)
        write(f"{FUNC}/00-case-review-design.md", REVIEW_DOC)
        rc, out = sh([sys.executable, "-c",
                      "import importlib.util as u,json;"
                      "s=u.spec_from_file_location('g','scripts/qa-gates.py');"
                      "m=u.module_from_spec(s);s.loader.exec_module(m);"
                      f"print(json.dumps(m.g1({F!r}),ensure_ascii=False,default=str))"])
        try:
            g1r = json.loads(out)
        except Exception:
            g1r = {}
        check("V1 领域自有编号族必须被认出（RULE-ST-001..003）",
              "RULE-ST" in (g1r.get("prefixes") or []), out)
        check("V1 优先级 P0/P1 之类单段前缀不得当成条款",
              not any(p in (g1r.get("prefixes") or []) for p in ("P", "L", "B", "Q")), out)
        check("V2 散文里引用 PRD 的条款判为外部引用，不计入覆盖",
              "AC-99" in (g1r.get("external_refs") or []), out)
        check("V1 [[CON-x]] 锚点不得被当成新条款族（否则同一规则计两次）",
              "CON-RULE-ST" not in (g1r.get("prefixes") or [])
              and not any(str(c).startswith("CON-") for c in (g1r.get("unreferenced") or [])), out)
        check("V2 评审文档的 DR-ST-00x 不得当成需求条款",
              not any(str(c).startswith("DR-") for c in (g1r.get("unreferenced") or [])), out)
        rc, out = sh([sys.executable, "scripts/qa-gates.py", "sections", F])
        check("V3 单门禁子命令不得打印未运行门禁的假零",
              "元文档 0 份" not in out and "G1 条款" not in out, out)
        for f_ in ("00-own-numbering.md", "00-case-review-design.md"):
            os.remove(os.path.join(ROOT, FUNC, f_))

        # ---- V4：绕过路径（2026-08-20 实测的漏洞）----
        # INITIAL_NODES 允许直接从 case-design 起步，而 CLOSE-GATE-03 原先不要求
        # gap-analysis / behavior-model → 整套 obligation 机制可以被完全绕过还能关单。
        print("\n[2c] 绕过路径")
        write(f"{FUNC}/01-cases.md", cases_md(cols=10))
        rc, out = sh(["bash", "scripts/qa.sh", "enter", F + "-bypass", "case-design"])
        _bp = F + "-bypass"
        os.makedirs(os.path.join(ROOT, "tests/qa/functional", _bp), exist_ok=True)
        write(f"tests/qa/functional/{_bp}/00-scope.md", SCOPE_GOOD)
        write(f"tests/qa/functional/{_bp}/01-cases.md", cases_md(cols=10))
        rc, out = qa("complete", _bp, "case-design", "--artifact",
                     f"tests/qa/functional/{_bp}/01-cases.md", "--author", "selftest-bypass")
        expect_block("V4 从 case-design 起步、无 behavior-model 必须被拦（不得静默放过）",
                     out, rc, "缺 behavior-model")
        shutil.rmtree(os.path.join(ROOT, "tests/qa/functional", _bp), ignore_errors=True)
        for _f in (f"tests/qa/workflows/{_bp}.json",):
            try:
                os.remove(os.path.join(ROOT, _f))
            except OSError:
                pass
        os.remove(os.path.join(ROOT, FUNC, "01-cases.md"))

        # ---- behavior-model ----
        print("\n[3] behavior-model")
        rc, out = qa("complete", F, "behavior-model", "--artifact", f"{FUNC}/00-scope.md")
        expect_block("缺 behavior-model 必须拦", out, rc, "缺 behavior-model")

        # 缺陷 F4：未知顶层键静默忽略 / invariants 缺 text 直接 KeyError
        write(f"{FUNC}/00-behavior-model.yaml", MODEL_BAD_KEYS)
        rc, out = sh([sys.executable, "scripts/derive-obligations.py", F])
        check("F4 未识别顶层键必须报出（曾静默忽略）", "未识别的顶层键" in out, out)
        check("F4 invariants 缺 text 必须报错（曾抛 KeyError）",
              "缺 id 或 text" in out and "Traceback" not in out, out)
        rc, out = qa("complete", F, "behavior-model", "--artifact", f"{FUNC}/00-behavior-model.yaml")
        check("结构错误的模型必须拦（0 obligation / 无法派生）",
              rc != 0 and ("0 条 obligation" in out or "无法派生" in out), out)

        # V9：新需求不得跳过 behavior-model（两条绕过路径都要堵死）。
        # 已发布需求可显式豁免（有日期有理由），但新域一律要求 —— 机制守的是后面的需求。
        rc, out = sh([sys.executable, "scripts/derive-obligations.py", "brandnew_unregistered"])
        check("V9 未登记的新域缺模型必须报错（不得静默放过）",
              rc != 0 and ("缺 behavior-model" in out or "domain 目录不存在" in out), out)

        # V8：需求枚举 ↔ 模型控件对账。
        # 2026-08-20 重做轮实证：同一份 demo-e 需求建两次模型，派生 22 vs 47 条 ——
        # 差的全是需求「枚举清单」里写了、模型里没建的控件。obligation 机制保证
        # 「建了模的要素一定有用例」，保证不了「需求里的要素都建了模」。
        write(f"{FUNC}/00-enums.md", ENUM_DOC)
        write(f"{FUNC}/00-behavior-model.yaml", MODEL_GOOD)   # 没有 file-format 控件
        rc, out = sh([sys.executable, "scripts/derive-obligations.py", F])
        check("V8 需求枚举没在模型里建控件必须报出（否则该要素零用例）",
              "没有对应控件" in out, out)
        os.remove(os.path.join(ROOT, FUNC, "00-enums.md"))

        # 缺陷 F3：声明了 max 却不派生上界
        write(f"{FUNC}/00-behavior-model.yaml", MODEL_GOOD)
        rc, out = sh([sys.executable, "scripts/derive-obligations.py", F])
        check("F3 number_input 声明 max 必须派生上界 obligation",
              "OBL-threshold-boundary_max" in out and "OBL-threshold-invalid_above_max" in out, out)
        rc, out = qa("complete", F, "behavior-model", "--artifact", f"{FUNC}/00-behavior-model.yaml")
        expect_pass("behavior-model 合规放行", out, rc)

        # ---- case-design ----
        print("\n[4] case-design")
        # 缺陷 F2：列数不足的用例表被整体静默丢弃，覆盖率假性为 0
        write(f"{FUNC}/01-cases.md", cases_md(cols=7))
        rc, out = sh([sys.executable, "scripts/derive-obligations.py", F])
        check("F2 列数不足的用例行必须报出（曾静默丢弃）", "列（规范 ≥9 列），被丢弃" in out, out)

        write(f"{FUNC}/01-cases.md", cases_md(cols=10))
        rc, out = qa("complete", F, "case-design", "--artifact", f"{FUNC}/01-cases.md",
                     "--author", "selftest-author")
        expect_pass("case-design 全覆盖放行（obligation 14/14）", out, rc)

        # ---- case-review-design：baseline before + C1 结构规则 ----
        print("\n[5] case-review-design")
        write(f"{REPORTS}/review-design.md", REVIEW_DESIGN)
        rc, out = qa("complete", F, "case-review-design",
                     "--artifact", f"{REPORTS}/review-design.md",
                     "--reviewer", "selftest-reviewer", "--decision", "Pass")
        expect_block("缺 before 行为快照必须拦", out, rc, "缺行为快照 probe 声明")

        write(f"{FUNC}/00-baseline-probes.yaml", PROBES)
        rc, out = sh([sys.executable, "scripts/baseline.py", "capture", F, "--label", "before"])
        check("baseline before 快照可抓取", rc == 0, out)

        # 缺陷 F7：C1 非法场景类型不阻断 → C10 输入控件覆盖判定静默失效
        bad = cases_md(cols=10).replace("| 边界场景 |", "| 边界值 |")
        write(f"{FUNC}/01-cases.md", bad)
        rc, out = sh(["npx", "tsx", "scripts/lint-case-design.ts", "--files", f"{FUNC}/01-cases.md"])
        check("F7 C10 在场景类型非法时必须说「无法判定」而非误报缺用例",
              "无法判定" in out, out)
        rc, out = qa("complete", F, "case-review-design",
                     "--artifact", f"{REPORTS}/review-design.md",
                     "--reviewer", "selftest-reviewer", "--decision", "Pass")
        expect_block("F7 C1 非法场景类型必须阻断（其余规则依赖它）", out, rc, "场景类型非法（C1）")

        write(f"{FUNC}/01-cases.md", cases_md(cols=10))
        rc, out = qa("complete", F, "case-review-design",
                     "--artifact", f"{REPORTS}/review-design.md",
                     "--reviewer", "selftest-reviewer", "--decision", "Pass")
        expect_pass("case-review-design 放行", out, rc)

        # ---- execution-design ----
        print("\n[6] execution-design")
        write(f"{SPECS}/switch.spec.ts", SPEC)
        write(f"{INTEG}/99-api.yml", API_YML)
        write(f"{API}/04-execution-manifest.json", manifest())
        write(f"{REPORTS}/execution-design.md", EXEC_DESIGN)
        qa("enter", F, "execution-design")
        rc, out = qa("complete", F, "execution-design",
                     "--artifact", f"{REPORTS}/execution-design.md",
                     "--manifest", f"{API}/04-execution-manifest.json",
                     "--author", "selftest-architect")
        expect_pass("execution-design 放行", out, rc)

        write(f"{REPORTS}/review-execution.md", REVIEW_EXEC)
        rc, out = qa("complete", F, "case-review-execution",
                     "--artifact", f"{REPORTS}/review-execution.md",
                     "--reviewer", "selftest-reviewer-2", "--decision", "Pass")
        expect_pass("case-review-execution 放行", out, rc)

        # ---- automation：G5 ----
        print("\n[7] automation · G5 自动化覆盖")
        write(f"{API}/04-execution-manifest.json", json.dumps(
            {**json.loads(manifest()), "automation_waivers": []}, ensure_ascii=False, indent=2))
        rc, out = qa("complete", F, "automation", "--artifact", f"{SPECS}/switch.spec.ts")
        expect_block("G5 标了自动化却无脚本必须拦", out, rc, "没有任何脚本引用它")

        # V6：field_matrix 声明的 field_path 必须真的出现在脚本里（[F-MATRIX]）。
        # 2026-08-20 实测：field_path 原先只出现在报错信息里，从没比对过脚本内容 ——
        # 于是断言指错字段（「值在任意路径」而非「值在该字段」）时，
        # lint-spec-assertions / G5 / lint-spec-fidelity 三个门禁全过。
        bad = json.loads(manifest())
        bad["field_matrix"].append({
            "field_path": "data.never_asserted_anywhere", "endpoint": "GET /v1/settings",
            "data_type": "string", "priority": "P1", "status": "covered",
            "covered_by_api_case": "TC-FS-005",
            "file": f"{INTEG}/99-api.yml", "locator": "body.data.never_asserted_anywhere"})
        write(f"{API}/04-execution-manifest.json", json.dumps(bad, ensure_ascii=False, indent=2))
        rc, out = qa("complete", F, "automation", "--artifact", f"{SPECS}/switch.spec.ts")
        expect_block("V6 field_matrix 声明的字段脚本里没断言必须拦（[F-MATRIX]）",
                     out, rc, "F-MATRIX")
        write(f"{API}/04-execution-manifest.json", manifest())

        # V7：红灯自证（第 4 层）。伪证必须被识破 —— 这是唯一能证明断言「真的会红」的机制。
        import importlib.util as _u
        _s = _u.spec_from_file_location("nc", os.path.join(ROOT, "scripts/negative-control.py"))
        _nc = _u.module_from_spec(_s)
        _s.loader.exec_module(_nc)
        good = {"case_id": "TC-FS-001", "mutation": "m1", "went_red": True,
                "red_reason": "字段 X 落错位置", "expect_reason_contains": "落错",
                "produced_by": "runner --prove"}
        check("V7 合法负控记录必须放行", _nc.valid_record(good)[0] is True, str(_nc.valid_record(good)))
        for lbl, mut in (
            ("没变红（断言没有力量）", {"went_red": False}),
            ("红了但原因不对（TC-D-002 的形状）", {"red_reason": "别的原因：连接超时"}),
            ("人手填的（无 produced_by）", {"produced_by": ""}),
            ("没声明期望的失败原因", {"expect_reason_contains": ""}),
            ("exempt 但没写理由", {"exempt": True, "exempt_reason": ""}),
        ):
            ok, why = _nc.valid_record({**good, **mut})
            check(f"V7 伪证必须识破：{lbl}", ok is False, f"被放行了，why={why}")

        # 给自检的合成 feature 补一份**合法**台账 —— 同时验证门禁的放行路径
        write(f"{REPORTS}/negative-controls.json", json.dumps({"records": [
            {"case_id": cid, "mutation": "flip-asserted-value",
             "mutation_desc": "把被断言的值改成错的",
             "went_red": True, "red_reason": "断言失败：期望值不符",
             "expect_reason_contains": "期望值不符",
             "observed_at": "2026-08-19T00:00:00+08:00",
             "produced_by": "selftest fixture"}
            for cid in ("TC-FS-001", "TC-FS-002", "TC-FS-005")
        ]}, ensure_ascii=False, indent=2))

        # V10：豁免不是通过方式。2026-08-20 实测：用「就是不想写」把 3 条 obligation
        # 全豁免，case-design 直接放行（0 覆盖 / 3 豁免 / uncovered 0 / exit 0）。
        _wp = "waiveselftest"
        os.makedirs(os.path.join(ROOT, "tests/qa/functional", _wp), exist_ok=True)
        for lbl, reason, expect in (
            ("拒测式理由", "就是不想写", "理由不成立"),
            ("正当理由但 100% 豁免", "依赖下游服务尚未部署到测试环境，本轮无法构造触发条件", "全部靠豁免"),
        ):
            write(f"tests/qa/functional/{_wp}/00-behavior-model.yaml",
                  "feature: waiveselftest\ncontrols:\n  - id: sw\n    name: 开关\n"
                  "    kind: toggle\ninvariants: []\nwaivers:\n"
                  + "".join(f"  - {{obligation: OBL-sw-{k}, reason: {reason}, "
                            f"approved_by: selftest, date: 2026-08-20}}\n"
                            for k in ("on", "off", "persist")))
            rc, out = sh([sys.executable, "scripts/derive-obligations.py", _wp])
            check(f"V10 豁免滥用必须拦：{lbl}", rc != 0 and expect in out, out)
        shutil.rmtree(os.path.join(ROOT, "tests/qa/functional", _wp), ignore_errors=True)

        # V11：跨文件同质样板 —— per-file 阈值可以靠拆小文件规避
        for i in range(3):
            steps = "\n".join(
                f'  - name: "TC-ST-{i*4+j:03d} 覆盖"\n    request: {{method: GET, url: "/v1/x"}}\n'
                f'    validate:\n      - check: status_code\n        assert: equals\n'
                f'        expect: 200' for j in range(4))
            write(f"{INTEG}/8{i}-split.yml", f"config:\n  name: p{i}\nteststeps:\n{steps}\n")
        rc, out = sh([sys.executable, "-c",
                      "import importlib.util as u,json,glob;"
                      "s=u.spec_from_file_location('g','scripts/qa-gates.py');"
                      "m=u.module_from_spec(s);s.loader.exec_module(m);"
                      f"fs=sorted(glob.glob('{INTEG}/8*-split.yml'));"
                      "print(json.dumps(sum(len(v) for v in m.cross_file_stub_cases(fs).values())))"])
        try:
            n_stub = int(out.strip().splitlines()[-1])
        except Exception:
            n_stub = 0
        check("V11 拆成小文件的同质样板必须被跨文件识破", n_stub >= 5, out)
        for i in range(3):
            os.remove(os.path.join(ROOT, INTEG, f"8{i}-split.yml"))

        # V13：负控的「需自证」必须取自用例 md（SoT），不能取 manifest。
        # 2026-08-20 实测：原实现从 manifest 读 —— 把 manifest 砍到 3 条，
        # 「需自证」就从 8 变 3，负控门禁被一行删除绕过。
        _mf = json.loads(manifest())
        _full = len([c for c in _mf["functional_cases"]
                     if any(k in c["execution_type"].lower()
                            for k in ("playwright", "httprunner", "pytest"))])
        _mf["functional_cases"] = _mf["functional_cases"][:1]
        _mf["automation_waivers"] = []
        write(f"{API}/04-execution-manifest.json", json.dumps(_mf, ensure_ascii=False, indent=2))
        rc, out = sh([sys.executable, "scripts/negative-control.py", "check", F, "--json"])
        try:
            need = json.loads(out).get("required", -1)
        except Exception:
            need = -1
        check("V13 砍 manifest 不得让负控的「需自证」变少（须取自 SoT）",
              need >= _full, f"required={need} 期望 >= {_full}\n{out}")
        write(f"{API}/04-execution-manifest.json", manifest())

        # V14：SoT 里需自动化但 manifest 未登记 → manifest 驱动的门禁全失效
        _mf2 = json.loads(manifest())
        _mf2["functional_cases"] = [c for c in _mf2["functional_cases"]
                                    if c["case_id"] != "TC-FS-005"]
        write(f"{API}/04-execution-manifest.json", json.dumps(_mf2, ensure_ascii=False, indent=2))
        rc, out = sh([sys.executable, "-c",
                      "import importlib.util as u,json;"
                      "s=u.spec_from_file_location('g','scripts/qa-gates.py');"
                      "m=u.module_from_spec(s);s.loader.exec_module(m);"
                      f"print(json.dumps(m.g5({F!r}),ensure_ascii=False,default=str))"])
        try:
            errs = json.loads(out).get("errors") or []
        except Exception:
            errs = []
        check("V14 SoT 有、manifest 未登记的用例必须报出（否则门禁对它失效）",
              any("manifest 驱动" in e for e in errs), out)
        write(f"{API}/04-execution-manifest.json", manifest())

        # V15：接口层用例有判定必须有验证载荷（G6）。
        # 2026-08-20 评审意见：接口自动化只写「PASS + 单号」，读者无法判断断言比了
        # 哪几个字段 —— 一个单号不是验证载荷。开启时存量接口用例几乎全是零载荷。
        # 探针需要一条**接口归属**（HTTPRunner/Pytest）的用例 —— 合成 feature 的
        # 14 条全是 Playwright，G6 对它们不适用（UI 用例靠截图，不强制 JSON 载荷）。
        IFACE_CASE = (
            "# selftest 接口用例\n\n## 功能测试用例\n\n"
            "| 用例 ID | 条款 | 场景类型 | 模块 | 标题 | 优先级 | 前置条件 | 步骤 | 预期结果 | 建议执行归属 |\n"
            + "|" + "---|" * 10 + "\n"
            "| TC-FS-015 | AC-001 | 正向流程 | 接口 | store 读回 push_enabled | P0 | 有单 | 1. 查 store |"
            " [Layer 3] DOM 终态：读到新值；OBL-push-switch-effect-consumer-subscription_store | Pytest |\n"
            "\n## 风险和不覆盖项\n- 探针用例，验证 G6 接口证据门禁\n")
        write(f"{FUNC}/02-iface-cases.md", IFACE_CASE)
        write(f"{REPORTS}/_g6probe.md",
              "# probe\n\n| 用例 | 判定 |\n|---|---|\n| TC-FS-015 | PASS |\n")

        def g6probe():
            rc_, out_ = sh([sys.executable, "-c",
                            "import importlib.util as u,json;"
                            "s=u.spec_from_file_location('g','scripts/qa-gates.py');"
                            "m=u.module_from_spec(s);s.loader.exec_module(m);"
                            f"print(json.dumps(m.g6({F!r},['{REPORTS}/_g6probe.md']),"
                            "ensure_ascii=False,default=str))"])
            try:
                return json.loads(out_), out_
            except Exception:
                return {}, out_

        j6, raw = g6probe()
        check("V15 接口层用例有判定但无证据载荷必须报出（G6）",
              bool(j6.get("errors")) and j6.get("need") == 1, raw)

        os.makedirs(os.path.join(ROOT, REPORTS, "evidence"), exist_ok=True)
        write(f"{REPORTS}/evidence/TC-FS-015.json", json.dumps({
            "case_id": "TC-FS-015", "captured_at": "2026-08-20T00:00:00+00:00",
            "oracle": "probe",
            "how": {"runner": "curl", "endpoint": "GET /v1/settings", "读回方式": "读 data.push_enabled"},
            "request": {"method": "GET", "url": "/v1/settings"},
            "response": {"status": 200, "body": {"data": {"push_enabled": True}}},
            "asserted": {"data.push_enabled": {"expected": True, "actual": True}},
        }, ensure_ascii=False))
        j6b, raw_b = g6probe()
        check("V15 有 asserted 段的证据文件应放行", not j6b.get("errors"), raw_b)

        # 有文件 ≠ 有载荷：asserted 为空必须识破
        write(f"{REPORTS}/evidence/TC-FS-015.json",
              json.dumps({"case_id": "TC-FS-015", "asserted": {}}, ensure_ascii=False))
        j6c, raw_c = g6probe()
        check("V15 证据文件存在但 asserted 为空必须识破（有文件≠有载荷）",
              any("asserted" in e and "不成立" in e for e in (j6c.get("errors") or [])), raw_c)

        os.remove(os.path.join(ROOT, FUNC, "02-iface-cases.md"))
        os.remove(os.path.join(ROOT, REPORTS, "_g6probe.md"))
        shutil.rmtree(os.path.join(ROOT, REPORTS, "evidence"), ignore_errors=True)

        # V12：判定冲突（同一 case 既 PASS 又 FAIL）
        write(f"{REPORTS}/_cf1.md", "# A\n| 用例 | 判定 |\n|---|---|\n| TC-FS-001 | PASS |\n")
        write(f"{REPORTS}/_cf2.md", "# B\n| 用例 | 判定 |\n|---|---|\n| TC-FS-001 | FAIL |\n")
        rc, out = sh([sys.executable, "-c",
                      "import importlib.util as u,json;"
                      "s=u.spec_from_file_location('g','scripts/qa-gates.py');"
                      "m=u.module_from_spec(s);s.loader.exec_module(m);"
                      f"r=m.g3({F!r},['{REPORTS}/_cf1.md','{REPORTS}/_cf2.md'],'quick');"
                      "print(json.dumps(r,ensure_ascii=False,default=str))"])
        try:
            j = json.loads(out)
        except Exception:
            j = {"errors": []}
        check("V12 同一 case 既 PASS 又 FAIL 必须拦（本轮提交物）",
              any("自相矛盾" in e for e in j.get("errors") or []), out)
        for f_ in ("_cf1.md", "_cf2.md"):
            os.remove(os.path.join(ROOT, REPORTS, f_))

        write(f"{INTEG}/98-stub.yml", stub_yml())
        rc, out = qa("complete", F, "automation", "--artifact", f"{SPECS}/switch.spec.ts")
        expect_block("G5 同质空心壳必须识破", out, rc, "断言**完全相同**")
        os.remove(os.path.join(ROOT, f"{INTEG}/98-stub.yml"))

        # 缺陷：豁免只认 case_id，写 case 会失效且报错信息指错方向
        write(f"{API}/04-execution-manifest.json", manifest(waiver_key="case", drop_approver=True))
        rc, out = sh([sys.executable, "-c",
                      "import importlib.util as u,json;"
                      "s=u.spec_from_file_location('g','scripts/qa-gates.py');"
                      "m=u.module_from_spec(s);s.loader.exec_module(m);"
                      f"print(json.dumps(m.g5({F!r}),ensure_ascii=False,default=str))"])
        check("豁免缺 approved_by 必须如实报缺失字段", "缺 approved_by" in out, out)

        write(f"{API}/04-execution-manifest.json", manifest(waiver_key="case"))
        rc, out = qa("complete", F, "automation", "--artifact", f"{SPECS}/switch.spec.ts")
        expect_pass("豁免写 case 键也应生效（曾只认 case_id）", out, rc)

        # ---- execution：baseline diff + G3/G4 ----
        print("\n[8] execution · 行为差分 + G3/G4")
        write(f"{REPORTS}/execution-2026-08-19-full/result.md", exec_report())
        rc, out = qa("complete", F, "execution",
                     "--artifact", f"{REPORTS}/execution-2026-08-19-full/result.md", "--profile", "full")
        expect_block("缺 after 快照必须拦", out, rc, "缺 `after` 行为快照")

        sh([sys.executable, "scripts/baseline.py", "capture", F, "--label", "after"])
        # 注入非预期行为变更
        ap_ = os.path.join(ROOT, REPORTS, "baselines", "after.json")
        with open(ap_, encoding="utf-8") as fh:
            snap = json.load(fh)

        def flip(o):
            if isinstance(o, dict):
                for k, v in o.items():
                    if k.endswith("push_enabled"):
                        o[k] = False
                    else:
                        flip(v)
            elif isinstance(o, list):
                for i in o:
                    flip(i)

        flip(snap)
        with open(ap_, "w", encoding="utf-8") as fh:
            json.dump(snap, fh, ensure_ascii=False, indent=2)
        rc, out = qa("complete", F, "execution",
                     "--artifact", f"{REPORTS}/execution-2026-08-19-full/result.md", "--profile", "full")
        expect_block("行为差分：非预期变更必须拦", out, rc, "非预期行为变更")

        sh([sys.executable, "scripts/baseline.py", "capture", F, "--label", "after"])
        # G4 数字不自洽
        write(f"{REPORTS}/execution-2026-08-19-full/result.md", exec_report(total=12))
        rc, out = qa("complete", F, "execution",
                     "--artifact", f"{REPORTS}/execution-2026-08-19-full/result.md", "--profile", "full")
        expect_block("G4 用例总数不自洽必须拦", out, rc, "数字不自洽")

        write(f"{REPORTS}/execution-2026-08-19-full/result.md", exec_report())
        rc, out = qa("complete", F, "execution",
                     "--artifact", f"{REPORTS}/execution-2026-08-19-full/result.md", "--profile", "release")
        expect_pass("execution 放行（release）", out, rc)

        # ---- V5：判定词识别（2026-08-20 实测）----
        print("\n[8b] 判定词识别")
        write(f"{REPORTS}/_verdict_probe.md",
              "# probe\n\n命中 TC-FS-001 的失败前提是 X。\nTC-FS-002 的通过条件尚未确认。\n")
        rc, out = sh([sys.executable, "-c",
                      "import importlib.util as u,json;"
                      "s=u.spec_from_file_location('g','scripts/qa-gates.py');"
                      "m=u.module_from_spec(s);s.loader.exec_module(m);"
                      f"print(json.dumps(m.g3({F!r},['{REPORTS}/_verdict_probe.md'],'quick'),default=str))"])
        try:
            j = json.loads(out)
        except Exception:
            j = {"judged": -1}
        check("V5 只在散文里提到的 case 不得算成已判定（否则判定率虚高）",
              j.get("judged") == 0, out)
        write(f"{REPORTS}/_verdict_probe.md",
              "# probe\n\n| 用例 | 判定 |\n|---|---|\n| TC-FS-001 | OBSERVED |\n")
        rc, out = sh([sys.executable, "-c",
                      "import importlib.util as u,json;"
                      "s=u.spec_from_file_location('g','scripts/qa-gates.py');"
                      "m=u.module_from_spec(s);s.loader.exec_module(m);"
                      f"print(json.dumps(m.g3({F!r},['{REPORTS}/_verdict_probe.md'],'quick'),default=str))"])
        try:
            j2 = json.loads(out)
        except Exception:
            j2 = {"judged": -1}
        check("V5 OBSERVED 是合法判定（harness 会产出它；词表漏了它会逼人写成 PASS）",
              j2.get("judged") == 1, out)
        os.remove(os.path.join(ROOT, REPORTS, "_verdict_probe.md"))

        # ---- report ----
        print("\n[9] report")
        no_verdict = FINAL_REPORT.replace(verdict_table(), "- 全部通过")
        write(f"{REPORTS}/result.md", no_verdict)
        rc, out = qa("complete", F, "report", "--artifact", f"{REPORTS}/result.md")
        expect_block("G3 报告无逐条判定必须拦", out, rc, "没有任何逐条判定")

        # release profile 的人工发布检查：只标 profile、不写检查，等于把 release 当 full 用
        no_release = FINAL_REPORT.split("## 人工发布检查")[0] + "## 风险和不覆盖项\n- 11 条自动化已显式豁免\n"
        write(f"{REPORTS}/result.md", no_release)
        rc, out = qa("complete", F, "report", "--artifact", f"{REPORTS}/result.md")
        expect_block("G13 release 缺人工发布检查必须拦", out, rc, "人工发布检查")

        write(f"{REPORTS}/result.md", FINAL_REPORT)
        rc, out = qa("complete", F, "report", "--artifact", f"{REPORTS}/result.md")
        expect_pass("report 放行", out, rc)

        # ---- close gate ----
        print("\n[10] can-close")
        # 缺陷 F8：rt lint 曾全仓扫，别的 feature 的存量债会堵死本 feature 关单
        rc, out = sh([sys.executable, "scripts/lint-httprunner-rt.py", "--feature", F])
        check("F8 rt lint 必须只扫本 feature（曾全仓扫）",
              "demo-a" not in out, out)

        # --date 必须显式传：qa-html-report 默认用「今天」命名产物，而自检里的报告
        # 路径与回链是固定日期 —— 跨天跑就会生成 ...-<今天>.html 而回链指向旧名，
        # close gate 报「linked report does not exist」。这类失败原先被静默忽略。
        rc, out = sh([sys.executable, "scripts/qa-html-report.py", F,
                      "--result", f"{REPORTS}/execution-2026-08-19-full/result.md",
                      "--date", "2026-08-19", "--no-screenshots"])
        check("HTML 可视化报告可生成（失败不得静默忽略）", rc == 0, out)
        rc, out = qa("can-close", F)
        expect_pass("整条 flow 可走到关单（无死锁门禁）", out, rc)

        # ---- G14：压测声明与结果必须对得上，且阈值真的会拦 ----
        print("[11] G14 压测结果")
        mp = os.path.join(ROOT, f"{API}/04-execution-manifest.json")
        with open(mp, encoding="utf-8") as fh:
            base_manifest = json.load(fh)
        perf_manifest = dict(base_manifest)
        perf_manifest["performance"] = {
            "scenarios": [{
                "name": "smoke", "type": "smoke",
                "script": "tests/performance/load/rednote-lite.js",
                "thresholds": {"p95_ms": 300, "error_rate": 0.01},
            }]
        }
        with open(mp, "w", encoding="utf-8") as fh:
            json.dump(perf_manifest, fh, ensure_ascii=False, indent=2)

        rc, out = qa("can-close", F)
        expect_block("G14 声明压测但没有结果必须拦", out, rc, "CLOSE-GATE-14")

        perf_result = {
            "scenario": "smoke", "type": "smoke",
            "script": "tests/performance/load/rednote-lite.js",
            "started_at": "2026-12-14T10:00:00.000Z",
            "duration_s": 10, "vus": 5, "environment": "local",
            "metrics": {"p50_ms": 31, "p95_ms": 88, "p99_ms": 140, "error_rate": 0, "rps": 42.7},
            "thresholds": {"p95_ms": 300, "error_rate": 0.01},
            "verdict": "pass",
        }
        write(f"{REPORTS}/perf/smoke.json", json.dumps(perf_result, ensure_ascii=False, indent=2))
        rc, out = qa("can-close", F)
        expect_pass("G14 合规压测结果放行", out, rc)

        perf_result["metrics"]["p95_ms"] = 900
        write(f"{REPORTS}/perf/smoke.json", json.dumps(perf_result, ensure_ascii=False, indent=2))
        rc, out = qa("can-close", F)
        expect_block("G14 p95 超阈值必须拦", out, rc, "PERF-THRESHOLD")

        # 撤掉声明：不声明就不触发（避免把压测变成所有人的负担）
        with open(mp, "w", encoding="utf-8") as fh:
            json.dump(base_manifest, fh, ensure_ascii=False, indent=2)
        rc, out = qa("can-close", F)
        expect_pass("未声明压测时不触发 G14", out, rc)

    finally:
        if not args.keep:
            cleanup()
        else:
            print(f"\n[--keep] 产物保留在 {FUNC} / {REPORTS} / {API} / {SPECS} / {INTEG}")

    print(f"\n=== 结果：{len(PASSED)} 通过 / {len(FAILED)} 失败 ===")
    for f in FAILED:
        print(f"  ✗ {f}")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
