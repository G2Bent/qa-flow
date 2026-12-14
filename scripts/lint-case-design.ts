#!/usr/bin/env tsx
/**
 * lint-case-design — deterministic mechanical gate for qa-case-design output.
 *
 * Philosophy: semantic review (coverage, §8.x enumeration, AC quality) stays in
 *   .agents/skills/qa-skill/sub-skills/qa-design-review/SKILL.md (human/LLM review).
 * This lint only enforces the MECHANICAL gates that a grep can decide, so the
 * case-review-design node stops relying on a reviewer running greps by hand.
 *
 * Scans functional case markdown under tests/qa/functional/**, one "case row"
 * = a table row starting with `| TC-`.
 *
 * Rules:
 *   C1  场景类型 must be one of 正向流程/逆向流程/边界场景/业务错误            (error)
 *   C2  建议执行归属 must be Playwright/HTTPRunner/Playwright + HTTPRunner/Manual (error)
 *   C3  用例 ID 格式 TC-{ABBR}-{NNN} 且全文唯一                              (error)
 *   C4  §4.4 execution-state 污染黑名单（全文）                              (error)
 *   C5  §2B.3 wire-level 契约泄漏（仅 case 行）                              (error)
 *   C6  从代码/数据反推的结论 与 工程技巧（仅 case 行，§4.4 2026-06 扩展）   (warn)
 *   C7  每条 case 行含 [Layer 3] 标签                                       (error)
 *   C8  写死 catalog 实例值（应改 seedKey 引用）                             (error)
 *
 * Domain 级规则（跨文件，需要同时看 00-* 元文档 + 全部 case 行）：
 *   C9  00-* 元文档里的硬约束 `[[CON-x]]` 必须被 ≥1 条 case 引用            (error)
 *       + 未打 `[[CON-x]]` 锚点的约束句 → 提醒补锚点                        (warn)
 *   C10 出现输入类控件（阈值/上限/长度…）时必须同时有 边界场景 + 业务错误    (warn)
 *   C11 同一控件出现互斥默认态断言（默认勾选 vs 默认关闭）→ 用例过期/矛盾    (error)
 *   C12 含保存/提交动作的 case 必须断言反馈（成功|失败|提示|报错）           (warn)
 *
 * C9/C10/C11/C12 的动机见 2026-08-13 demo-b 复盘：
 *   - 「至少选 1 项才可保存」只写在 scope 文档、没有 case → P0 行为无用例守护 (C9)
 *   - Pending time 阈值输入框 85 条用例零覆盖                                (C10)
 *   - TC-WES-008「默认勾选」与 TC-WES-039「默认关闭」互斥共存               (C11)
 *   - Save 静默失败（无 toast/无内联报错）无断言可抓                        (C12)
 *
 * 标 [SUPERSEDED ...] / [DEPRECATED] 的归档行（保留 ID、正文"已废弃"、指向继承它的
 * 新 case）不是 active case，跳过 active-case 内容检查（C5/C6/C7/C8）；仅 C1/C2/C3
 * 这类 ID/格式完整性仍校验。
 *
 * Usage:
 *   npx tsx scripts/lint-case-design.ts                      # scan default tree, warn-only print
 *   npx tsx scripts/lint-case-design.ts --files a.md,b.md    # scan listed files
 *   npx tsx scripts/lint-case-design.ts --strict             # any error → exit 1
 *   npx tsx scripts/lint-case-design.ts --json               # machine-readable
 */
import * as fs from 'node:fs'
import * as path from 'node:path'
import { execFileSync } from 'node:child_process'

// Scenario types are part of the artifact contract, so the linter accepts the
// English wording (new artifacts) and the Chinese wording (existing artifacts).
const SCENARIO_ALIASES: Record<string, string> = {
  '正向流程': 'happy path',
  '逆向流程': 'negative path',
  '边界场景': 'boundary',
  '业务错误': 'business error',
}
const SCENARIO_TYPES = new Set([
  ...Object.keys(SCENARIO_ALIASES),
  ...Object.values(SCENARIO_ALIASES),
])

function normalizeScenario(value: string): string {
  const v = value.trim()
  return SCENARIO_ALIASES[v] ?? v
}
// Pytest：接口自动化不是只有 HTTPRunner YAML。真实项目里常见 Python 集成 runner
// （连外部服务 + 轮询导入 + 读自定义字段），YAML 表达不了。
// 词表里没有它，就只能在 HTTPRunner（门禁抱怨没 YAML）和 Manual（撒谎）之间选。
const EXEC_TYPES = new Set(['Playwright', 'HTTPRunner', 'Pytest',
                            'Playwright + HTTPRunner', 'Playwright + Pytest', 'Manual'])

// C4 — execution-state pollution (full file). Mirrors qa-design-review §2B.2 + functional-cases §4.4.
const C4_BLACKLIST =
  /bug_sentinel|今日 RED|今日 GREEN|预期失败|预期通过|BE 未实现|BE 静默丢弃|BE 待补齐|BE 缺字段|BE 没补|FE 未渲染|FE 未实现|FE_NI|frontend_not_implemented|backend_not_implemented|pending-qa-skip|PR #\d+ 删除|测试时如果 BE 没补齐|当 FE 落地后|BE 补齐字段后用例自然 GREEN|负责人决策|负责人 [0-9]{4}-[0-9]{2}-[0-9]{2} 决策/g
// C5 — wire-level contract leak (case rows only). Mirrors qa-design-review §2B.3.
// Generalizable wire-level signals (domain-agnostic) + a few known operation names.
//   part 1: generic transport signals (variables./body./data./filter./status code/operation)
//   part 2 (2026-06 扩展): bare domain field-paths `<entity>.<field>` — the C5 blind spot
//     that let bare `<entity>.<field>` paths (orders.* / items.* / users.*) survive lint 0.
//     These are GraphQL response field paths, not behavior — must降级为行为级 (字段语义落 field_matrix).
const C5_WIRELEVEL =
  /variables\.[a-zA-Z]|\bbody\.[a-zA-Z]|\bdata\.[a-zA-Z]|filter\.[a-z][a-zA-Z]+|status[ _]code|HTTP 200|POST\s+`?\/?\w*\/?graphql|operation\s+`?[A-Z][a-zA-Z]+|\b(?:note|user|comment|reply|like|tag|topic|feed|order|product|item|cart|payment|address|profile)\.[a-z][a-zA-Z]+/g
// file-reference / non-wire tails that the §2 entity regex would otherwise catch
const C5_FILE_TAIL = /\.(md|json|ts|tsx|yaml|yml|py|sh)$/
// C6 — data-distribution conclusion / engineering trick (case rows; conservative). §4.4 2026-06.
// Catches data-distribution conclusions + clear engineering tricks only.
// NOTE: normal date-range filters (e.g. createdAtMin=2026-04-01) are NOT tricks —
// only flag far-future sentinel years (205x-209x) used to force an empty state.
const C6_DATA_CONCLUSION =
  /按 catalog[^|]{0,8}(无匹配|为空|不存在|没有)|占比[^|]{0,6}%|catalog 中[^|]{0,8}(无|不存在).{0,12}订单|zzzz[a-z0-9]*nomatch|=20[5-9]\d-/g

interface Finding {
  file: string
  line: number
  rule: string
  level: 'error' | 'warn'
  caseId: string | null
  msg: string
}

// C8 — catalog 实例值：必须通过 seedKey 引用，不能写死。
// 从 tests/qa/test-data/seeds/catalog.json 递归收集所有「实例值」字符串；
// 枚举 / 状态 / 代码类字段排除（它们在 PRD 过滤器与预期结果里本就该直接出现）。
function loadCatalogInstanceValues(): Array<{ value: string; seedKey: string; field: string }> {
  const out: Array<{ value: string; seedKey: string; field: string }> = []
  const seen = new Set<string>()
  const ENUM_KEY = /^(seedKey|envs|notes|status|.*Status|code|.*Code|type|locale|lang|currency|slug|reason|.*Reason|quantity|.*Quantity)$/
  // 全大写枚举字面量（COMMENT_EMPTY / TOO_MANY_TAGS）不是实例值
  const ENUM_VALUE = /^[A-Z][A-Z0-9_]{2,}$/
  const push = (value: unknown, seedKey: string, field: string) => {
    if (typeof value === 'number') value = String(value)
    if (typeof value !== 'string') return
    const v = value.trim()
    if (v.length < 5 || seen.has(v) || ENUM_VALUE.test(v)) return
    seen.add(v)
    out.push({ value: v, seedKey, field })
  }
  function walk(node: any, seedKey: string) {
    if (!node || typeof node !== 'object') return
    for (const [k, v] of Object.entries(node)) {
      if (ENUM_KEY.test(k)) continue
      if (Array.isArray(v)) {
        for (const el of v) {
          if (el && typeof el === 'object') walk(el, seedKey)
          else push(el, seedKey, k)
        }
      } else if (v && typeof v === 'object') {
        walk(v, seedKey)
      } else {
        push(v, seedKey, k)
      }
    }
  }
  try {
    const raw = JSON.parse(fs.readFileSync('tests/qa/test-data/seeds/catalog.json', 'utf8'))
    const seeds = Array.isArray(raw?.seeds) ? raw.seeds : []
    for (const s of seeds) if (s?.seedKey) walk(s, s.seedKey)
  } catch {
    /* catalog 读不到 → 该规则禁用 */
  }
  return out
}
const C8_VALUES = loadCatalogInstanceValues()

function parseArgs() {
  const argv = process.argv.slice(2)
  const get = (flag: string) => {
    const i = argv.indexOf(flag)
    return i >= 0 ? argv[i + 1] : undefined
  }
  return {
    files: get('--files')?.split(',').map((s) => s.trim()).filter(Boolean),
    // --domain demo-b-notification → 只扫该 domain。qa.sh 的 case-review-design 节点
    // 应该带上它：门禁的是"当前这个 feature"，不是全仓历史用例。
    domain: get('--domain'),
    strict: argv.includes('--strict'),
    json: argv.includes('--json'),
  }
}

function defaultFiles(): string[] {
  // functional case markdown only; exclude meta docs (00-*) which aren't case tables
  // 注意：必须同时收 tracked + untracked。case-design 阶段新写的用例文件通常还没
  // commit，只用 `git ls-files` 会让 lint 静默扫 0 个文件、给出"0 error"的假绿。
  const collected = new Set<string>()
  const add = (out: string) => {
    for (const line of out.split('\n')) {
      const f = line.trim()
      if (f && f.endsWith('.md') && !path.basename(f).startsWith('_') && !path.basename(f).startsWith('00-')) {
        collected.add(f)
      }
    }
  }
  // execFileSync + 参数数组：不经 shell，无注入面（glob 交给 git 自己解析）
  const GLOB = 'tests/qa/functional/**/*.md'
  try {
    add(execFileSync('git', ['ls-files', GLOB], { encoding: 'utf8' }))
    add(execFileSync('git', ['ls-files', '--others', '--exclude-standard', GLOB], { encoding: 'utf8' }))
  } catch {
    /* 非 git 环境 → 回落到文件系统遍历 */
  }
  if (!collected.size) {
    const walk = (dir: string) => {
      let entries: fs.Dirent[]
      try {
        entries = fs.readdirSync(dir, { withFileTypes: true })
      } catch {
        return
      }
      for (const e of entries) {
        const p = path.join(dir, e.name)
        if (e.isDirectory()) walk(p)
        else if (e.name.endsWith('.md') && !e.name.startsWith('00-') && !e.name.startsWith('_')) collected.add(p)
      }
    }
    walk(path.join('tests', 'qa', 'functional'))
  }
  return [...collected]
}

function cells(row: string): string[] {
  return row.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map((c) => c.trim())
}

function lintFile(file: string): Finding[] {
  const found: Finding[] = []
  const text = fs.readFileSync(file, 'utf8')
  const lines = text.split('\n')
  const idSeen = new Map<string, number>()

  // Skip DEPRECATED tombstone files — their mapping/migration tables aren't real
  // case tables (content lives elsewhere). Detected from the title/banner.
  if (/DEPRECATED|已废弃/.test(lines.slice(0, 6).join('\n'))) return found

  lines.forEach((line, idx) => {
    const lineNo = idx + 1
    // C4 — full-file scan
    for (const m of line.matchAll(C4_BLACKLIST)) {
      found.push({ file, line: lineNo, rule: 'C4', level: 'error', caseId: null, msg: `execution-state 污染词 "${m[0]}"（§4.4 黑名单）` })
    }

    if (!/^\|\s*TC-/.test(line.trim())) return
    // ---- case row ----
    const c = cells(line)
    // Only the standard 10-column functional case table counts. Shorter rows
    // (e.g. a 3-column TC→TC mapping table) are not cases — skip the
    // column-position rules to avoid false positives.
    if (c.length < 9) return
    const caseId = c[0] || ''
    // [SUPERSEDED v0.2.3] / [DEPRECATED] 行：保留 ID 不删除的归档行（正文为"已废弃"，
    // 指向继承它的新 case）。它不是 active case，跳过 active-case 内容检查（C5/C6/C7/C8）——
    // 否则归档行天然缺 Layer 3 会让 case-review 每次稳定打印噪音。ID 完整性（C1/C2/C3）仍校验。
    const superseded = /\[(SUPERSEDED|DEPRECATED)\b/i.test(line)
    // C3 — id format + uniqueness
    // module abbrev may be multi-segment (e.g. TC-OD-OV-101 = Order Detail / Overview)
    if (!/^TC-[A-Z]+(-[A-Z]+)*-\d{3}[A-Z]?$/.test(caseId)) {
      found.push({ file, line: lineNo, rule: 'C3', level: 'error', caseId, msg: `用例 ID "${caseId}" 不符合 TC-{ABBR}-{NNN}` })
    } else if (idSeen.has(caseId)) {
      found.push({ file, line: lineNo, rule: 'C3', level: 'error', caseId, msg: `用例 ID "${caseId}" 重复（首见 line ${idSeen.get(caseId)}）` })
    } else {
      idSeen.set(caseId, lineNo)
    }
    // C1 — scenario type (col 2)
    const scenario = c[2] || ''
    if (!SCENARIO_TYPES.has(scenario)) {
      found.push({ file, line: lineNo, rule: 'C1', level: 'error', caseId, msg: `场景类型 "${scenario}" 非法（只允许 happy path / negative path / boundary / business error，或对应的中文写法）` })
    }
    // C2 — exec type (last col)
    const exec = c[c.length - 1] || ''
    if (!EXEC_TYPES.has(exec)) {
      found.push({ file, line: lineNo, rule: 'C2', level: 'error', caseId, msg: `建议执行归属 "${exec}" 非法` })
    }
    // active-case 内容检查（C5/C6/C7/C8）对归档行不适用 —— 归档行正文是"已废弃"，
    // 天然无 Layer 3 / 无实例值，扫了只会产生稳定噪音。
    if (!superseded) {
      // C7 — Layer 3 present (expect col)
      if (!/\[Layer 3\]/.test(line)) {
        found.push({ file, line: lineNo, rule: 'C7', level: 'error', caseId, msg: `缺 [Layer 3] DOM 终态标签` })
      }
      // C5 — wire-level leak (case row)
      for (const m of line.matchAll(C5_WIRELEVEL)) {
        if (C5_FILE_TAIL.test(m[0])) continue // skip file refs (foo.md / bar.json) the entity regex would catch
        found.push({ file, line: lineNo, rule: 'C5', level: 'error', caseId, msg: `case 行含 wire-level 标识 "${m[0]}"（§2B.3，应降级为行为级）` })
      }
      // C6 — data conclusion / trick (case row, warn)
      for (const m of line.matchAll(C6_DATA_CONCLUSION)) {
        found.push({ file, line: lineNo, rule: 'C6', level: 'warn', caseId, msg: `疑似"代码/数据反推结论或工程技巧" "${m[0]}"（§4.4 扩展，应改为 PRD 行为+正常操作）` })
      }
      // C8 — hardcoded catalog instance value (should be a seedKey reference, qa-design-review §6)
      for (const iv of C8_VALUES) {
        if (line.includes(iv.value)) {
          found.push({ file, line: lineNo, rule: 'C8', level: 'error', caseId, msg: `写死实例值 "${iv.value}"（= catalog seed \`${iv.seedKey}\`.${iv.field}）——应改为 seedKey 引用` })
        }
      }
    }
  })
  return found
}

// ===========================================================================
// Domain 级规则（C9 / C10 / C11 / C12）
// 这些规则需要「00-* 元文档 + 该 domain 下所有 case 行」一起看，无法在 lintFile
// 的单文件 scope 里判定。domain = tests/qa/functional/<domain>/。
// ===========================================================================

interface CaseRow {
  file: string
  line: number
  caseId: string
  scenario: string
  text: string   // 整行原文（判定关键词/极性用）
  expect: string // 预期结果列
  steps: string  // 步骤列
}

/** 收集一个 domain 下所有 active case 行（跳过 SUPERSEDED/DEPRECATED 归档行）。 */
function collectCases(files: string[]): CaseRow[] {
  const out: CaseRow[] = []
  for (const file of files) {
    let lines: string[]
    try {
      lines = fs.readFileSync(file, 'utf8').split('\n')
    } catch {
      continue
    }
    if (/DEPRECATED|已废弃/.test(lines.slice(0, 6).join('\n'))) continue
    lines.forEach((line, idx) => {
      if (!/^\|\s*TC-/.test(line.trim())) return
      if (/\[(SUPERSEDED|DEPRECATED)\b/i.test(line)) return
      const c = cells(line)
      if (c.length < 9) return
      out.push({
        file,
        line: idx + 1,
        caseId: c[0] || '',
        scenario: normalizeScenario(c[2] || ''),
        text: line,
        // 10 列标准表：… | 前置条件 | 步骤 | 预期结果 | 建议执行归属
        steps: c[c.length - 4] || '',
        expect: c[c.length - 2] || '',
      })
    })
  }
  return out
}

// ---- C9 -------------------------------------------------------------------
// 约定：00-* 元文档里的硬约束用 `[[CON-<slug>]]` 打锚点，case 行任意列引用 `CON-<slug>`。
// 未被任何 case 引用的约束 = 无用例守护（本次 P0 漏网的根因）。
const C9_ANCHOR = /\[\[(CON-[A-Za-z0-9_-]+)\]\]/g
const C9_CONSTRAINT_HINT = /(必须|至少|不得|禁止|不允许|只能|上限|最多)/
const C9_IGNORE = /<!--\s*lint:C9-ignore\s*-->/

function lintC9(metaFiles: string[], cases: CaseRow[]): Finding[] {
  const found: Finding[] = []
  const declared = new Map<string, { file: string; line: number }>()
  const constraintNoAnchor: Array<{ file: string; line: number; text: string }> = []

  for (const file of metaFiles) {
    let lines: string[]
    try {
      lines = fs.readFileSync(file, 'utf8').split('\n')
    } catch {
      continue
    }
    lines.forEach((line, idx) => {
      if (C9_IGNORE.test(line)) return
      const anchors = [...line.matchAll(C9_ANCHOR)]
      if (anchors.length) {
        for (const m of anchors) {
          if (!declared.has(m[1])) declared.set(m[1], { file, line: idx + 1 })
        }
        return
      }
      // 约束句但没打锚点 → 提醒（只看列表项/表格行，避免整篇散文误报）
      if (/^\s*[-*|]/.test(line) && C9_CONSTRAINT_HINT.test(line) && line.length > 12) {
        constraintNoAnchor.push({ file, line: idx + 1, text: line.trim().slice(0, 60) })
      }
    })
  }

  const referenced = new Set<string>()
  for (const cs of cases) {
    for (const m of cs.text.matchAll(/\bCON-[A-Za-z0-9_-]+/g)) referenced.add(m[0])
  }

  for (const [con, at] of declared) {
    if (!referenced.has(con)) {
      found.push({
        file: at.file, line: at.line, rule: 'C9', level: 'error', caseId: null,
        msg: `硬约束 ${con} 没有任何 case 引用 —— 该约束无用例守护`,
      })
    }
  }
  for (const con of referenced) {
    if (!declared.has(con)) {
      found.push({
        file: '(cases)', line: 0, rule: 'C9', level: 'error', caseId: null,
        msg: `case 引用了未声明的约束 ${con}（00-* 元文档里没有 [[${con}]] 锚点）`,
      })
    }
  }
  for (const c of constraintNoAnchor) {
    found.push({
      file: c.file, line: c.line, rule: 'C9', level: 'warn', caseId: null,
      msg: `疑似硬约束未打 [[CON-x]] 锚点，无法被 C9 守护："${c.text}"`,
    })
  }
  return found
}

// ---- C10 ------------------------------------------------------------------
// 输入类控件一旦出现，必须同时有「边界场景」和「业务错误」两类 case 覆盖它。
// 只写正向用例是反复出现的雷（身份层已明确点过）。
const C10_CONTROLS: Array<{ key: string; re: RegExp }> = [
  { key: '阈值/时长输入', re: /阈值|hour\(s\)|小时数|分钟数/ },
  { key: '数量上限', re: /上限|最多\s*\d|数量限制/ },
  { key: '长度/字符限制', re: /字符|长度|位数/ },
  { key: 'URL/地址输入', re: /URL 校验|地址格式|必须以 http/ },
]

function lintC10(domain: string, cases: CaseRow[]): Finding[] {
  const found: Finding[] = []
  for (const ctl of C10_CONTROLS) {
    const hits = cases.filter((c) => ctl.re.test(c.text))
    if (!hits.length) continue
    const hasBoundary = hits.some((c) => c.scenario === '边界场景')
    const hasError = hits.some((c) => c.scenario === '业务错误')
    if (hasBoundary && hasError) continue
    const at = hits[0]
    // 2026-08-19 端到端实测的级联静默失败：场景类型写成「边界值」（C1 非法，但 C1
    // 不阻断）时，C10 会照常判「缺 边界场景 类用例」——看着像漏了边界用例，其实是
    // 类型名不合法导致 C10 根本无法判定。误导性结论比不报更糟，所以这里要说实话。
    const illegal = hits.filter((c) => !SCENARIO_TYPES.has(c.scenario))
    if (illegal.length) {
      found.push({
        file: at.file, line: at.line, rule: 'C10', level: 'warn', caseId: at.caseId,
        msg: `domain "${domain}" 的「${ctl.key}」控件覆盖**无法判定**：${illegal.length} 条 case 的场景类型非法`
          + `（${[...new Set(illegal.map((c) => c.scenario))].join('/')}）—— 先按 C1 修正场景类型，C10 才有意义`,
      })
      continue
    }
    const missing = [!hasBoundary && '边界场景', !hasError && '业务错误'].filter(Boolean).join(' + ')
    found.push({
      file: at.file, line: at.line, rule: 'C10', level: 'warn', caseId: at.caseId,
      msg: `domain "${domain}" 出现「${ctl.key}」控件（${hits.length} 条 case 提到），但缺 ${missing} 类用例`,
    })
  }
  return found
}

// ---- C11 ------------------------------------------------------------------
// 同一控件（反引号包裹的 UI 文案）在不同 active case 里出现互斥默认态断言 →
// 设计稿变更后旧用例没废弃（TC-WES-008 vs TC-WES-039 就是这个形态）。
const C11_ON = /默认(?:勾选|选中|开启|打开|为\s*ON|开)/
const C11_OFF = /默认(?:未勾|不勾|未选中|关闭|为\s*OFF|关)/
const C11_NEAR = 60 // 控件名与极性词的最大字符距离

function polarityNear(text: string, token: string): 'on' | 'off' | null {
  const i = text.indexOf(token)
  if (i < 0) return null
  const win = text.slice(Math.max(0, i - C11_NEAR), i + token.length + C11_NEAR)
  const on = C11_ON.test(win)
  const off = C11_OFF.test(win)
  if (on && !off) return 'on'
  if (off && !on) return 'off'
  return null
}

/**
 * 把控件文案归一化成「语义键」：小写 → 去否定前缀 → 去非字母数字 → 去尾复数 s。
 * 用于发现同一控件的「肯定/否定两版文案」并存 —— 设计稿改文案后旧用例没废弃。
 * 例：`Do not send repeat notification` 与 `Send repeat notifications`
 *     → 都归一化成 sendrepeatnotification
 */
function semanticKey(label: string): { key: string; negated: boolean } {
  let s = label.trim().toLowerCase()
  let negated = false
  const NEG = [/^do\s+not\s+/, /^don't\s+/, /^dont\s+/, /^no\s+/, /^never\s+/, /^不/, /^禁止/, /^不要/]
  for (const re of NEG) {
    if (re.test(s)) {
      s = s.replace(re, '')
      negated = true
      break
    }
  }
  s = s.replace(/[^a-z0-9一-龥]/g, '')
  s = s.replace(/s$/, '')
  return { key: s, negated }
}

function lintC11Negation(cases: CaseRow[]): Finding[] {
  const found: Finding[] = []
  // semanticKey → 该键下出现过的 (原文案, case)
  const buckets = new Map<string, Map<string, CaseRow>>()
  for (const cs of cases) {
    for (const m of cs.text.matchAll(/`([^`]{6,60})`/g)) {
      const label = m[1].trim()
      if (/^[A-Za-z0-9_.\-/]+$/.test(label)) continue // 代码/枚举值，不是 UI 文案
      if (!/\s|[一-龥]/.test(label)) continue  // 至少是个短语
      const { key } = semanticKey(label)
      if (key.length < 6) continue
      if (!buckets.has(key)) buckets.set(key, new Map())
      if (!buckets.get(key)!.has(label)) buckets.get(key)!.set(label, cs)
    }
  }
  for (const [, variants] of buckets) {
    if (variants.size < 2) continue
    const entries = [...variants.entries()]
    // 只在「一个是否定式、另一个不是」时报 —— 纯大小写/复数差异不算矛盾
    const negs = entries.filter(([l]) => semanticKey(l).negated)
    const poss = entries.filter(([l]) => !semanticKey(l).negated)
    if (!negs.length || !poss.length) continue
    const [nLabel, nCase] = negs[0]
    const [pLabel, pCase] = poss[0]
    found.push({
      file: nCase.file, line: nCase.line, rule: 'C11', level: 'error', caseId: nCase.caseId,
      msg: `同一控件的肯定/否定两版文案并存：\`${nLabel}\`(${nCase.caseId}) vs \`${pLabel}\`(${pCase.caseId} @ ${pCase.file}:${pCase.line}) —— 设计稿改文案后旧用例应标 [SUPERSEDED]`,
    })
  }
  return found
}

function lintC11(cases: CaseRow[]): Finding[] {
  const found: Finding[] = [...lintC11Negation(cases)]
  const map = new Map<string, { on: CaseRow[]; off: CaseRow[] }>()
  for (const cs of cases) {
    for (const m of cs.text.matchAll(/`([^`]{4,60})`/g)) {
      const token = m[1].trim()
      // 只看像 UI 控件文案的 token（含空格的英文短语或中文短语），跳过代码/枚举值
      if (/^[A-Za-z0-9_.\-/]+$/.test(token)) continue
      const p = polarityNear(cs.text, '`' + token + '`')
      if (!p) continue
      if (!map.has(token)) map.set(token, { on: [], off: [] })
      map.get(token)![p].push(cs)
    }
  }
  for (const [token, g] of map) {
    if (g.on.length && g.off.length) {
      const a = g.on[0]
      const b = g.off[0]
      found.push({
        file: a.file, line: a.line, rule: 'C11', level: 'error', caseId: a.caseId,
        msg: `控件 \`${token}\` 默认态断言互斥：${a.caseId}(${a.file}:${a.line}) 说"默认开" vs ${b.caseId}(${b.file}:${b.line}) 说"默认关" —— 旧用例应标 [SUPERSEDED]`,
      })
    }
  }
  return found
}

// ---- C12 ------------------------------------------------------------------
// 横切断言：任何含保存/提交动作的 case，预期结果必须断言"给出反馈"。
// 抓 Save 静默失败（点了没反应、无 toast、无内联报错）这类问题。
// 共享断言清单见 tests/qa/functional/_SHARED-ASSERTIONS.md
const C12_SAVE_ACTION = /\bSave\b|保存|提交|点\s*`?Save/
const C12_FEEDBACK = /成功|失败|提示|报错|toast|Toast|校验|不可保存|被拒|拦/

function lintC12(cases: CaseRow[]): Finding[] {
  const found: Finding[] = []
  for (const cs of cases) {
    const acts = `${cs.steps} ${cs.text}`
    if (!C12_SAVE_ACTION.test(acts)) continue
    if (C12_FEEDBACK.test(cs.expect)) continue
    found.push({
      file: cs.file, line: cs.line, rule: 'C12', level: 'warn', caseId: cs.caseId,
      msg: `含保存/提交动作但预期结果未断言反馈（成功/失败/提示/报错）—— 无法抓静默失败，见 _SHARED-ASSERTIONS.md §1`,
    })
  }
  return found
}

/** 把文件按 domain 目录分组，跑 domain 级规则。 */
function lintDomains(files: string[]): Finding[] {
  const byDomain = new Map<string, string[]>()
  for (const f of files) {
    const m = f.match(/tests\/qa\/functional\/([^/]+)\//)
    if (!m) continue
    const d = m[1]
    if (!byDomain.has(d)) byDomain.set(d, [])
    byDomain.get(d)!.push(f)
  }
  const found: Finding[] = []
  for (const [domain, domainFiles] of byDomain) {
    const cases = collectCases(domainFiles)
    if (!cases.length) continue
    let metaFiles: string[] = []
    try {
      const dir = path.join('tests/qa/functional', domain)
      metaFiles = fs.readdirSync(dir).filter((n) => n.startsWith('00-') && n.endsWith('.md')).map((n) => path.join(dir, n))
    } catch { /* no meta docs */ }
    found.push(...lintC9(metaFiles, cases))
    found.push(...lintC10(domain, cases))
    found.push(...lintC11(cases))
    found.push(...lintC12(cases))
  }
  return found
}

function main() {
  const args = parseArgs()
  let files = (args.files && args.files.length ? args.files : defaultFiles()).filter((f) => fs.existsSync(f))
  if (args.domain) {
    const prefix = path.join('tests', 'qa', 'functional', args.domain) + path.sep
    files = files.filter((f) => f.startsWith(prefix))
    if (!files.length) {
      console.error(`[ERR] --domain "${args.domain}" 下没找到用例文件（${prefix}）`)
      process.exit(2)
    }
  }
  const findings = [...files.flatMap(lintFile), ...lintDomains(files)]
  const errors = findings.filter((f) => f.level === 'error')
  const warns = findings.filter((f) => f.level === 'warn')

  if (args.json) {
    console.log(JSON.stringify({ files: files.length, errors: errors.length, warns: warns.length, findings }, null, 2))
  } else {
    console.log(`--- lint-case-design --- ${files.length} file(s), ${errors.length} error(s) + ${warns.length} warn(s)`)
    for (const f of findings) {
      console.log(`  [${f.rule}] ${f.level} ${f.file}:${f.line} ${f.caseId ? `(${f.caseId}) ` : ''}:: ${f.msg}`)
    }
    if (!args.strict && errors.length) console.log('(warn-only — not failing. Pass --strict to enforce.)')
  }
  if (args.strict && errors.length) process.exit(1)
}

main()
