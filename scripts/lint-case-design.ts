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
 *   C1  scenario type must be one of happy path / negative path / boundary / business error   (error)
 *   C2  execution owner must be Playwright / HTTPRunner / Playwright + HTTPRunner / Manual    (error)
 *   C3  case id format TC-{ABBR}-{NNN}, unique across the tree                               (error)
 *   C4  §4.4 execution-state pollution blacklist (whole file)                                 (error)
 *   C5  §2B.3 wire-level contract leak (case rows only)                                       (error)
 *   C6  conclusions reverse-engineered from code or data, and engineering tricks (case rows only, §4.4 2026-06 extension)  (warn)
 *   C7  every case row carries a [Layer 3] tag                                                (error)
 *   C8  hardcoded catalog instance values (should reference a seedKey)                        (error)
 *
 * Domain-level rules (cross-file: the 00-* meta document plus every case row at once):
 *   C9  a hard constraint `[[CON-x]]` in the 00-* meta document must be cited by >=1 case     (error)
 *       + a constraint sentence without the `[[CON-x]]` anchor -> remind to add it             (warn)
 *   C10 an input control (threshold / upper bound / length ...) needs both boundary and business error cases  (warn)
 *   C11 the same control asserted with mutually exclusive default states (checked by default vs off by default) -> stale or contradictory cases  (error)
 *   C12 a case that saves or submits must assert feedback (success | failure | prompt | error)  (warn)
 *
 * Why C9/C10/C11/C12 exist, from the 2026-08-13 demo-b review:
 *   - \"pick at least one item before saving\" lived only in the scope document with no case -> a P0 behavior had no case guarding it (C9)
 *   - the Pending time threshold input had 85 cases and zero coverage                                    (C10)
 *   - TC-WES-008 \"checked by default\" and TC-WES-039 \"off by default\" coexisted as contradictions (C11)
 *   - a silent Save failure (no toast, no inline error) had no assertion able to catch it                 (C12)
 *
 * Rows marked [SUPERSEDED ...] / [DEPRECATED] (id kept, body says deprecated, pointing at the case that
 * inherits it) are not active cases and skip the active-case content checks (C5/C6/C7/C8); id and format
 * integrity (C1/C2/C3) is still checked.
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
// Execution owners come from qa.runners.yaml — the flow assumes no framework. A case row may name any
// declared runner, a combination joined by "+", or Manual. Nothing is hardcoded: a team that runs
// Selenium + a home-grown requests wrapper declares those in qa.runners.yaml and they are valid here.
function loadRunnerNames(): string[] {
  const candidates = [path.join(process.cwd(), 'qa.runners.yaml'), path.join(process.cwd(), 'qa.runners.yml')]
  for (const p of candidates) {
    try {
      const raw = fs.readFileSync(p, 'utf8')
      const names = [...raw.matchAll(/^\s*-\s*name:\s*["']?([\w.-]+)["']?/gm)].map(m => m[1].toLowerCase())
      if (names.length) return names
    } catch {
      // fall through to the next candidate / defaults
    }
  }
  return ['playwright', 'httprunner', 'pytest']
}
const RUNNER_NAMES = loadRunnerNames()

function isValidExecType(exec: string): boolean {
  const v = exec.trim()
  if (!v) return false
  if (v.toLowerCase() === 'manual') return true
  const parts = v.split('+').map(s => s.trim().toLowerCase()).filter(Boolean)
  return parts.length > 0 && parts.every(part => RUNNER_NAMES.some(n => part.includes(n)))
}

// C4 — execution-state pollution (full file). Mirrors qa-design-review §2B.2 + functional-cases §4.4.
const C4_BLACKLIST =
  /bug_sentinel|今日 RED|今日 GREEN|预期失败|预期通过|BE 未实现|BE 静默丢弃|BE 待补齐|BE 缺字段|BE 没补|FE 未渲染|FE 未实现|FE_NI|frontend_not_implemented|backend_not_implemented|pending-qa-skip|PR #\d+ 删除|测试时如果 BE 没补齐|当 FE 落地后|BE 补齐字段后用例自然 GREEN|负责人决策|负责人 [0-9]{4}-[0-9]{2}-[0-9]{2} 决策/g
// C5 — wire-level contract leak (case rows only). Mirrors qa-design-review §2B.3.
// Generalizable wire-level signals (domain-agnostic) + a few known operation names.
//   part 1: generic transport signals (variables./body./data./filter./status code/operation)
//   part 2 (2026-06 extension): bare domain field-paths `<entity>.<field>` — the C5 blind spot
//     that let bare `<entity>.<field>` paths (orders.* / items.* / users.*) survive lint 0.
//     These are GraphQL response field paths, not behavior — must be downgraded to behavior level (field semantics belong in field_matrix).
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

// C8 — catalog instance values: they must be referenced through seedKey, never hardcoded.
// Recursively collect every instance-value string from tests/qa/test-data/seeds/catalog.json;
// enum / state / code fields are excluded (they belong in the PRD filter and expected result anyway).
function loadCatalogInstanceValues(): Array<{ value: string; seedKey: string; field: string }> {
  const out: Array<{ value: string; seedKey: string; field: string }> = []
  const seen = new Set<string>()
  const ENUM_KEY = /^(seedKey|envs|notes|status|.*Status|code|.*Code|type|locale|lang|currency|slug|reason|.*Reason|quantity|.*Quantity)$/
  // upper-case enum literals (COMMENT_EMPTY / TOO_MANY_TAGS) are not instance values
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
    /* catalog not readable -> this rule is off */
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
    // --domain demo-b-notification -> scan that domain only. qa.sh's case-review-design node
    // should pass it: the gate is about the current feature, not the repo's historical cases.
    domain: get('--domain'),
    strict: argv.includes('--strict'),
    json: argv.includes('--json'),
  }
}

function defaultFiles(): string[] {
  // functional case markdown only; exclude meta docs (00-*) which aren't case tables
  // Note: tracked and untracked files both count. Case files written during case-design are usually not
  // committed yet, so `git ls-files` alone would silently scan 0 files and report a fake green \"0 error\".
  const collected = new Set<string>()
  const add = (out: string) => {
    for (const line of out.split('\n')) {
      const f = line.trim()
      if (f && f.endsWith('.md') && !path.basename(f).startsWith('_') && !path.basename(f).startsWith('00-')) {
        collected.add(f)
      }
    }
  }
  // execFileSync with an argument array: no shell, no injection surface (globs left to git itself)
  const GLOB = 'tests/qa/functional/**/*.md'
  try {
    add(execFileSync('git', ['ls-files', GLOB], { encoding: 'utf8' }))
    add(execFileSync('git', ['ls-files', '--others', '--exclude-standard', GLOB], { encoding: 'utf8' }))
  } catch {
    /* not a git environment -> fall back to a filesystem walk */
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
    // [SUPERSEDED v0.2.3] / [DEPRECATED] rows: archived rows that keep the id (body says deprecated and
    // points at the case inheriting it). Not an active case, so the active-case content checks (C5/C6/C7/C8) skip it —
    // otherwise an archived row's missing Layer 3 would print noise on every case-review. Id integrity (C1/C2/C3) is still checked.
    const superseded = /\[(SUPERSEDED|DEPRECATED)\b/i.test(line)
    // C3 — id format + uniqueness
    // module abbrev may be multi-segment (e.g. TC-OD-OV-101 = Order Detail / Overview)
    if (!/^TC-[A-Z]+(-[A-Z]+)*-\d{3}[A-Z]?$/.test(caseId)) {
      found.push({ file, line: lineNo, rule: 'C3', level: 'error', caseId, msg: `case id "${caseId}" does not match TC-{ABBR}-{NNN}` })
    } else if (idSeen.has(caseId)) {
      found.push({ file, line: lineNo, rule: 'C3', level: 'error', caseId, msg: `case id "${caseId}" is duplicated (first seen at line ${idSeen.get(caseId)})` })
    } else {
      idSeen.set(caseId, lineNo)
    }
    // C1 — scenario type (col 2)
    const scenario = c[2] || ''
    if (!SCENARIO_TYPES.has(scenario)) {
      found.push({ file, line: lineNo, rule: 'C1', level: 'error', caseId, msg: `scenario type "${scenario}" is invalid (only happy path / negative path / boundary / business error, or their Chinese spellings)` })
    }
    // C2 — exec type (last col)
    const exec = c[c.length - 1] || ''
    if (!isValidExecType(exec)) {
      found.push({ file, line: lineNo, rule: 'C2', level: 'error', caseId, msg: `execution owner "${exec}" is invalid (declare the framework in qa.runners.yaml; valid: ${RUNNER_NAMES.join(' / ')} / Manual / a "+" combination)` })
    }
    // The active-case content checks (C5/C6/C7/C8) do not apply to archived rows — their body is deprecated,
    // they have no Layer 3 and no instance values by nature, and scanning them only produces steady noise.
    if (!superseded) {
      // C7 — Layer 3 present (expect col)
      if (!/\[Layer 3\]/.test(line)) {
        found.push({ file, line: lineNo, rule: 'C7', level: 'error', caseId, msg: `missing the [Layer 3] DOM final-state tag` })
      }
      // C5 — wire-level leak (case row)
      for (const m of line.matchAll(C5_WIRELEVEL)) {
        if (C5_FILE_TAIL.test(m[0])) continue // skip file refs (foo.md / bar.json) the entity regex would catch
        found.push({ file, line: lineNo, rule: 'C5', level: 'error', caseId, msg: `the case row carries the wire-level token "${m[0]}" (§2B.3, should be downgraded to behavior level)` })
      }
      // C6 — data conclusion / trick (case row, warn)
      for (const m of line.matchAll(C6_DATA_CONCLUSION)) {
        found.push({ file, line: lineNo, rule: 'C6', level: 'warn', caseId, msg: `possible \"conclusion reverse-engineered from code or data, or an engineering trick\" "${m[0]}" (§4.4 extension, should become a PRD behavior plus a normal operation)` })
      }
      // C8 — hardcoded catalog instance value (should be a seedKey reference, qa-design-review §6)
      for (const iv of C8_VALUES) {
        if (line.includes(iv.value)) {
          found.push({ file, line: lineNo, rule: 'C8', level: 'error', caseId, msg: `hardcoded instance value "${iv.value}" (= catalog seed \`${iv.seedKey}\`.${iv.field}) — reference the seedKey instead` })
        }
      }
    }
  })
  return found
}

// ===========================================================================
// Domain-level rules (C9 / C10 / C11 / C12)
// These need \"the 00-* meta document plus every case row under the domain\" at once and cannot be decided
// within lintFile's single-file scope. domain = tests/qa/functional/<domain>/.
// ===========================================================================

interface CaseRow {
  file: string
  line: number
  caseId: string
  scenario: string
  text: string   // the whole raw row (used to judge keywords and polarity)
  expect: string // expected-result column
  steps: string  // steps column
}

/** Collect every active case row under a domain (archived SUPERSEDED/DEPRECATED rows are skipped). */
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
        // the 10-column standard table: ... | Preconditions | Steps | Expected result | Execution owner
        steps: c[c.length - 4] || '',
        expect: c[c.length - 2] || '',
      })
    })
  }
  return out
}

// ---- C9 -------------------------------------------------------------------
// Convention: hard constraints in the 00-* meta document are anchored as `[[CON-<slug>]]`, and any case column may cite `CON-<slug>`.
// A constraint no case cites = no case guards it (the root cause of the P0 that slipped through).
const C9_ANCHOR = /\[\[(CON-[A-Za-z0-9_-]+)\]\]/g
const C9_CONSTRAINT_HINT = /(必须|至少|不得|禁止|不允许|只能|上限|最多|must|at least|shall not|never|only|at most|max)/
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
      // a constraint sentence without an anchor -> remind (only list items and table rows, to avoid prose false positives)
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
        msg: `hard constraint ${con} is cited by no case — nothing guards it`,
      })
    }
  }
  for (const con of referenced) {
    if (!declared.has(con)) {
      found.push({
        file: '(cases)', line: 0, rule: 'C9', level: 'error', caseId: null,
        msg: `a case cites the undeclared constraint ${con} (there is no [[${con}]] anchor in the 00-* meta document)`,
      })
    }
  }
  for (const c of constraintNoAnchor) {
    found.push({
      file: c.file, line: c.line, rule: 'C9', level: 'warn', caseId: null,
      msg: `a hard constraint looks unanchored, so C9 cannot guard it: "${c.text}"`,
    })
  }
  return found
}

// ---- C10 ------------------------------------------------------------------
// Once an input control appears it needs both a boundary case and a business-error case covering it.
// Writing only happy-path cases is a recurring trap (already called out explicitly at the identity layer).
const C10_CONTROLS: Array<{ key: string; re: RegExp }> = [
  { key: 'threshold / duration input', re: /阈值|hour\(s\)|小时数|分钟数|threshold|duration/ },
  { key: 'quantity upper bound', re: /上限|最多\s*\d|数量限制|upper bound|max(?:imum)?\s*\d/ },
  { key: 'length / character limit', re: /字符|长度|位数|max length|character limit/ },
  { key: 'URL / address input', re: /URL 校验|地址格式|必须以 http|must start with http/ },
]

function lintC10(domain: string, cases: CaseRow[]): Finding[] {
  const found: Finding[] = []
  for (const ctl of C10_CONTROLS) {
    const hits = cases.filter((c) => ctl.re.test(c.text))
    if (!hits.length) continue
    const hasBoundary = hits.some((c) => normalizeScenario(c.scenario) === 'boundary')
    const hasError = hits.some((c) => normalizeScenario(c.scenario) === 'business error')
    if (hasBoundary && hasError) continue
    const at = hits[0]
    // A cascading silent failure measured end to end on 2026-08-19: when a scenario type was written as \"boundary value\" (illegal for C1,
    // but C1 only warned), C10 still reported \"missing boundary cases\" — it looked like missing boundary cases when in fact
    // the illegal type name made C10 unable to decide at all. A misleading conclusion is worse than none, so say it plainly.
    const illegal = hits.filter((c) => !SCENARIO_TYPES.has(c.scenario))
    if (illegal.length) {
      found.push({
        file: at.file, line: at.line, rule: 'C10', level: 'warn', caseId: at.caseId,
        msg: `domain "${domain}" control \"${ctl.key}\" coverage **cannot be decided**: ${illegal.length} case(s) carry an illegal scenario type`
          + ` (${[...new Set(illegal.map((c) => c.scenario))].join('/')}) — fix the scenario types per C1 first, then C10 means something`,
      })
      continue
    }
    const missing = [!hasBoundary && 'boundary', !hasError && 'business error'].filter(Boolean).join(' + ')
    found.push({
      file: at.file, line: at.line, rule: 'C10', level: 'warn', caseId: at.caseId,
      msg: `domain "${domain}" contains the control \"${ctl.key}\" (mentioned by ${hits.length} case(s)) but lacks ${missing} case(s)`,
    })
  }
  return found
}

// ---- C11 ------------------------------------------------------------------
// The same control (UI copy in backticks) asserted with mutually exclusive default states across active cases ->
// a stale case survived a design change (TC-WES-008 vs TC-WES-039 is exactly this shape).
const C11_ON = /默认(?:勾选|选中|开启|打开|为\s*ON|开)|(?:checked|selected|enabled|on) by default/
const C11_OFF = /默认(?:未勾|不勾|未选中|关闭|为\s*OFF|关)|(?:unchecked|cleared|disabled|off) by default/
const C11_NEAR = 60 // max character distance between the control name and the polarity word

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
 * Normalize control copy into a semantic key: lowercase -> drop negation prefixes -> drop non-alphanumerics -> drop a trailing plural s.
 * Used to find a control whose affirmative and negative copy coexist — the design changed and the old case was not retired.
 * Example: `Do not send repeat notification` and `Send repeat notifications`
 *     -> both normalize to sendrepeatnotification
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
  // semanticKey -> (raw copy, case) pairs seen under that key
  const buckets = new Map<string, Map<string, CaseRow>>()
  for (const cs of cases) {
    for (const m of cs.text.matchAll(/`([^`]{6,60})`/g)) {
      const label = m[1].trim()
      if (/^[A-Za-z0-9_.\-/]+$/.test(label)) continue // code or enum value, not UI copy
      if (!/\s|[一-龥]/.test(label)) continue  // at least a phrase
      const { key } = semanticKey(label)
      if (key.length < 6) continue
      if (!buckets.has(key)) buckets.set(key, new Map())
      if (!buckets.get(key)!.has(label)) buckets.get(key)!.set(label, cs)
    }
  }
  for (const [, variants] of buckets) {
    if (variants.size < 2) continue
    const entries = [...variants.entries()]
    // report only when one form is negative and the other is not — pure case or plural differences are no contradiction
    const negs = entries.filter(([l]) => semanticKey(l).negated)
    const poss = entries.filter(([l]) => !semanticKey(l).negated)
    if (!negs.length || !poss.length) continue
    const [nLabel, nCase] = negs[0]
    const [pLabel, pCase] = poss[0]
    found.push({
      file: nCase.file, line: nCase.line, rule: 'C11', level: 'error', caseId: nCase.caseId,
      msg: `the affirmative and negative copy of the same control coexist: \`${nLabel}\`(${nCase.caseId}) vs \`${pLabel}\`(${pCase.caseId} @ ${pCase.file}:${pCase.line}) — the old case should be marked [SUPERSEDED] after a design change`,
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
      // only tokens that look like UI copy (an English phrase with spaces, or a Chinese phrase); skip code and enum values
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
        msg: `control \`${token}\` has contradictory default-state assertions: ${a.caseId}(${a.file}:${a.line}) says \"on by default\" vs ${b.caseId}(${b.file}:${b.line}) says \"off by default\" — the old case should be marked [SUPERSEDED]`,
      })
    }
  }
  return found
}

// ---- C12 ------------------------------------------------------------------
// Cross-cutting assertion: any case that saves or submits must assert feedback in its expected result.
// This catches silent Save failures (clicked, nothing happened, no toast, no inline error).
// The shared assertion list lives in tests/qa/functional/_SHARED-ASSERTIONS.md
const C12_SAVE_ACTION = /\bSave\b|保存|提交|点\s*`?Save|submit/
const C12_FEEDBACK = /成功|失败|提示|报错|toast|Toast|校验|不可保存|被拒|拦|success|failure|error|validation|disabled|cannot save/

function lintC12(cases: CaseRow[]): Finding[] {
  const found: Finding[] = []
  for (const cs of cases) {
    const acts = `${cs.steps} ${cs.text}`
    if (!C12_SAVE_ACTION.test(acts)) continue
    if (C12_FEEDBACK.test(cs.expect)) continue
    found.push({
      file: cs.file, line: cs.line, rule: 'C12', level: 'warn', caseId: cs.caseId,
      msg: `a case saves or submits but its expected result asserts no feedback (success / failure / prompt / error) — silent failures cannot be caught, see _SHARED-ASSERTIONS.md §1`,
    })
  }
  return found
}

/** Group files by domain directory and run the domain-level rules. */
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
      console.error(`[ERR] no case file found under --domain "${args.domain}" (${prefix})`)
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
