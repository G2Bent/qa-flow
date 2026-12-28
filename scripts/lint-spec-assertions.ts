#!/usr/bin/env tsx
/**
 * lint-spec-assertions — minimal "code-smell" safety net for Playwright specs.
 *
 * Philosophy: assertion correctness is enforced UPSTREAM in
 *   .agents/skills/qa-skill/references/core/assertion-strength.md §1 (AC 4-layer writing).
 * This lint only catches 3 low-level coding mistakes that survive even when AC is correct.
 *
 * Usage:
 *   npx tsx scripts/lint-spec-assertions.ts                       # config-driven (default warn-only)
 *   npx tsx scripts/lint-spec-assertions.ts --strict               # any error → exit 1
 *   npx tsx scripts/lint-spec-assertions.ts --new-only             # diff vs baseline; new errors → exit 1
 *   npx tsx scripts/lint-spec-assertions.ts --update-baseline      # write current state as new baseline
 *   npx tsx scripts/lint-spec-assertions.ts --json                 # machine-readable
 *   npx tsx scripts/lint-spec-assertions.ts --rule F1,F2           # only run subset
 *   npx tsx scripts/lint-spec-assertions.ts --files path1,path2    # only scan listed files
 *
 * Modes (governed by assertion-strength-config.yaml):
 *   warn-only — print violations, never exit 1 (migration mode)
 *   strict    — any *new* error vs baseline → exit 1
 *   off       — skip lint entirely
 *
 * Rules:
 *   F1  vacuous constant assertion                            (error)
 *   F2  empty catch on waitForRequest/Response                (error)
 *   F12 test has fewer than 2 expect() calls                  (error)
 *
 * Higher-level concerns (mutation probe / affordance-only / sentinel) are
 * upstream AC quality issues; they are enforced via qa-case-design SKILL §2.1
 * not via this lint.
 */
import * as fs from 'node:fs'
import * as path from 'node:path'
import { fileURLToPath } from 'node:url'

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const ENGINE_ROOT = path.resolve(__dirname, '..')
const REPO_ROOT = process.env.QA_FLOW_HOME ? path.resolve(process.env.QA_FLOW_HOME) : ENGINE_ROOT
const ENGINE_CONFIG_PATH = path.join(
  ENGINE_ROOT,
  '.agents/skills/qa-skill/references/core/assertion-strength-config.yaml',
)
const DEFAULT_GLOB_DIRS = [
  path.join(REPO_ROOT, 'tests/e2e/specs'),
]

// ---------------------------------------------------------------------------
// CLI
// ---------------------------------------------------------------------------

const args = process.argv.slice(2)
const FLAGS = {
  strict: args.includes('--strict'),
  newOnly: args.includes('--new-only'),
  updateBaseline: args.includes('--update-baseline'),
  json: args.includes('--json'),
  filesArg: getArgValue('--files'),
  ruleFilter: parseRuleFilter(getArgValue('--rule')),
}

// ---------------------------------------------------------------------------
// Config + baseline loaders
// ---------------------------------------------------------------------------

const CONFIG_PATH = fs.existsSync(path.join(
  REPO_ROOT,
  '.agents/skills/qa-skill/references/core/assertion-strength-config.yaml',
))
  ? path.join(REPO_ROOT, '.agents/skills/qa-skill/references/core/assertion-strength-config.yaml')
  : ENGINE_CONFIG_PATH

interface LintConfig {
  mode: 'warn-only' | 'strict' | 'off'
  baseline_path: string | null
  rule_overrides: Record<string, 'error' | 'warn' | 'off'>
}

function loadConfig(): LintConfig {
  const defaults: LintConfig = { mode: 'warn-only', baseline_path: null, rule_overrides: {} }
  if (!fs.existsSync(CONFIG_PATH)) return defaults
  try {
    // Tiny YAML parser — only handles the fields we need (mode, baseline_path, rule_overrides).
    const raw = fs.readFileSync(CONFIG_PATH, 'utf8')
    const out = { ...defaults }
    for (const line of raw.split('\n')) {
      const m = line.match(/^([\w_]+)\s*:\s*(.*?)\s*(?:#.*)?$/)
      if (!m) continue
      const key = m[1]
      const val = m[2].replace(/^['"]|['"]$/g, '').trim()
      if (key === 'mode' && (val === 'warn-only' || val === 'strict' || val === 'off')) {
        out.mode = val
      } else if (key === 'baseline_path' && val.length > 0) {
        out.baseline_path = val
      }
    }
    // rule_overrides — simple inline form `Fn: severity`
    const overrideMatches = raw.matchAll(/^\s+(F\d+)\s*:\s*(error|warn|off)\s*$/gm)
    for (const m of overrideMatches) {
      out.rule_overrides[m[1]] = m[2] as 'error' | 'warn' | 'off'
    }
    return out
  } catch {
    return defaults
  }
}

interface BaselineFile {
  generated_at: string
  fingerprints: string[] // unique violation keys
}

function loadBaseline(p: string): BaselineFile | null {
  const full = path.isAbsolute(p) ? p : path.join(REPO_ROOT, p)
  if (!fs.existsSync(full)) return null
  try {
    const raw = JSON.parse(fs.readFileSync(full, 'utf8'))
    if (Array.isArray(raw.fingerprints)) return raw as BaselineFile
    // Legacy baseline form (full violation dump from --json) — extract fingerprints.
    if (Array.isArray(raw.violations)) {
      return {
        generated_at: raw.summary?.generated_at ?? new Date().toISOString(),
        fingerprints: (raw.violations as Violation[]).map(violationFingerprint),
      }
    }
    return null
  } catch {
    return null
  }
}

function violationFingerprint(v: Violation): string {
  // Fingerprint MUST be unique per individual violation occurrence — not just
  // per test. Two F1 violations in the same test must yield distinct
  // fingerprints; otherwise a second-occurrence regression would be silently
  // treated as "known" and slip through strict mode.
  //
  // Components:
  //   rule         - F1 / F2 / F12
  //   file         - relative path
  //   testTitle    - test() title (anchors fingerprint to test scope)
  //   snippetHash  - 8-hex hash of the violation snippet (~120-char window
  //                  starting 20 chars before the violation point, captured
  //                  by snippetOf). Two violations of the same rule in the
  //                  same test on different lines have *different surrounding
  //                  code* and therefore distinct hashes — even if the
  //                  violation token itself is literally identical (e.g.
  //                  `expect(44).toBe(44)`).
  //
  // Why no line number: line drift from non-violation refactors (adding
  // test.fail at the top, reformatting, comment edits) was producing false
  // "new violation" alarms for what is the same legacy issue. Snippet hash
  // captures enough positional context without being line-fragile.
  const snippetHash = simpleHash(v.snippet ?? '').toString(16).padStart(8, '0').slice(0, 8)
  return `${v.rule}|${v.file}|${v.testTitle ?? ''}|${snippetHash}`
}

function simpleHash(input: string): number {
  // Non-cryptographic 32-bit djb2; stable across runs.
  let hash = 5381
  for (let i = 0; i < input.length; i++) {
    hash = ((hash << 5) + hash + input.charCodeAt(i)) | 0
  }
  return hash >>> 0
}

const CONFIG = loadConfig()

function getArgValue(flag: string): string | null {
  const idx = args.indexOf(flag)
  if (idx === -1 || idx === args.length - 1) return null
  return args[idx + 1]
}

function parseRuleFilter(raw: string | null): Set<string> | null {
  if (!raw) return null
  return new Set(raw.split(',').map((s) => s.trim()).filter(Boolean))
}

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

type Severity = 'error' | 'warn'

interface Violation {
  rule: string
  severity: Severity
  file: string
  line: number
  column: number
  testTitle: string | null
  message: string
  snippet: string
}

interface TestBlock {
  title: string
  isSkip: boolean
  isSkipRuntime: boolean // test.skip('title', ...) — declarative top-level skip
  startLine: number      // line of the `test(` call
  startIdx: number       // char index of the test() call
  bodyStartIdx: number   // char index of opening `{`
  bodyEndIdx: number     // char index of closing `}`
  body: string
  headerComment: string  // /** ... */ block immediately before the test() call
}

// ---------------------------------------------------------------------------
// File walker
// ---------------------------------------------------------------------------

function listSpecFiles(): string[] {
  if (FLAGS.filesArg) {
    return FLAGS.filesArg
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean)
      .map((p) => (path.isAbsolute(p) ? p : path.join(REPO_ROOT, p)))
      .filter((p) => fs.existsSync(p) && fs.statSync(p).isFile())
  }
  const out: string[] = []
  for (const dir of DEFAULT_GLOB_DIRS) {
    if (!fs.existsSync(dir)) continue
    walk(dir, out)
  }
  return out.filter((f) => f.endsWith('.spec.ts'))
}

function walk(dir: string, out: string[]): void {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name)
    if (entry.isDirectory()) walk(full, out)
    else if (entry.isFile()) out.push(full)
  }
}

// ---------------------------------------------------------------------------
// Parser — extract test blocks via brace matching (regex-light)
// ---------------------------------------------------------------------------

const TEST_DECL_REGEX =
  /(?<![\w.])(test|test\.skip)\s*\(\s*(['"`])([^'"`\\]*(?:\\.[^'"`\\]*)*)\2\s*,\s*(?:async\s*)?(?:\([^)]*\))?\s*=>\s*\{/g

function parseTestBlocks(source: string): TestBlock[] {
  const blocks: TestBlock[] = []
  TEST_DECL_REGEX.lastIndex = 0
  let m: RegExpExecArray | null
  while ((m = TEST_DECL_REGEX.exec(source)) !== null) {
    const fn = m[1]
    const title = m[3]
    const startIdx = m.index
    const bodyStart = source.indexOf('{', m.index + m[0].lastIndexOf(',')) // last `{` after title
    // simpler: the matched regex ends with `=> {`, so body starts at m.index + m[0].length - 1
    const bodyStartIdx = startIdx + m[0].length - 1
    const bodyEndIdx = matchClosingBrace(source, bodyStartIdx)
    if (bodyEndIdx === -1) continue
    const body = source.slice(bodyStartIdx + 1, bodyEndIdx)

    blocks.push({
      title,
      isSkip: fn === 'test.skip',
      isSkipRuntime: false,
      startLine: lineOf(source, startIdx),
      startIdx,
      bodyStartIdx,
      bodyEndIdx,
      body,
      headerComment: extractHeaderComment(source, startIdx),
    })
  }
  return blocks
}

function matchClosingBrace(source: string, openIdx: number): number {
  let depth = 0
  let inStr: string | null = null
  let inLineComment = false
  let inBlockComment = false
  for (let i = openIdx; i < source.length; i++) {
    const c = source[i]
    const next = source[i + 1]
    if (inLineComment) {
      if (c === '\n') inLineComment = false
      continue
    }
    if (inBlockComment) {
      if (c === '*' && next === '/') {
        inBlockComment = false
        i++
      }
      continue
    }
    if (inStr) {
      if (c === '\\') { i++; continue }
      if (c === inStr) inStr = null
      continue
    }
    if (c === '/' && next === '/') { inLineComment = true; i++; continue }
    if (c === '/' && next === '*') { inBlockComment = true; i++; continue }
    if (c === '"' || c === "'" || c === '`') { inStr = c; continue }
    if (c === '{') depth++
    else if (c === '}') {
      depth--
      if (depth === 0) return i
    }
  }
  return -1
}

function lineOf(source: string, idx: number): number {
  let line = 1
  for (let i = 0; i < idx; i++) if (source[i] === '\n') line++
  return line
}

function extractHeaderComment(source: string, testStartIdx: number): string {
  // Walk backwards over whitespace; if we see `*/` collect the preceding /** ... */
  let i = testStartIdx - 1
  while (i >= 0 && /\s/.test(source[i])) i--
  if (i < 1 || !(source[i] === '/' && source[i - 1] === '*')) return ''
  // find the matching `/**`
  const blockEnd = i + 1
  for (let j = i - 2; j >= 1; j--) {
    if (source[j] === '*' && source[j - 1] === '/') {
      return source.slice(j - 1, blockEnd)
    }
  }
  return ''
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

// (mutation keyword detection removed — F5 rule retired in favor of upstream
//  AC quality enforcement via assertion-strength.md §1)

function lineColumnOf(body: string, bodyStartIdx: number, sourceIdx: number, source: string): { line: number; column: number } {
  const absoluteIdx = bodyStartIdx + 1 + sourceIdx
  let line = 1
  let column = 1
  for (let i = 0; i < absoluteIdx; i++) {
    if (source[i] === '\n') { line++; column = 1 }
    else column++
  }
  return { line, column }
}

function snippetOf(source: string, idx: number, span = 100): string {
  const start = Math.max(0, idx - 20)
  const end = Math.min(source.length, idx + span)
  return source.slice(start, end).replace(/\n/g, ' ').trim().slice(0, 160)
}

function findAll(body: string, regex: RegExp): RegExpMatchArray[] {
  regex.lastIndex = 0
  const out: RegExpMatchArray[] = []
  let m: RegExpExecArray | null
  while ((m = regex.exec(body)) !== null) out.push(m)
  return out
}

function shouldRun(rule: string): boolean {
  if (!FLAGS.ruleFilter) return true
  return FLAGS.ruleFilter.has(rule)
}

// ---------------------------------------------------------------------------
// Rules
// ---------------------------------------------------------------------------

function lintFile(filePath: string, source: string): Violation[] {
  const violations: Violation[] = []
  const blocks = parseTestBlocks(source)

  for (const blk of blocks) {
    runRulesOnBlock(filePath, source, blk, violations)
  }

  return violations
}

function push(
  violations: Violation[],
  rule: string,
  severity: Severity,
  filePath: string,
  blk: TestBlock,
  bodyOffset: number,
  message: string,
  source: string,
): void {
  if (!shouldRun(rule)) return
  const { line, column } = lineColumnOf(blk.body, blk.bodyStartIdx, bodyOffset, source)
  violations.push({
    rule,
    severity,
    file: path.relative(REPO_ROOT, filePath),
    line,
    column,
    testTitle: blk.title,
    message,
    snippet: snippetOf(source, blk.bodyStartIdx + 1 + bodyOffset),
  })
}

function runRulesOnBlock(
  filePath: string,
  source: string,
  blk: TestBlock,
  out: Violation[],
): void {
  const body = blk.body

  // Skip rule body for declarative top-level skips (test.skip('title', ...))
  if (blk.isSkip) return

  // ---- F1: vacuous constant assertion --------------------------------------
  if (shouldRun('F1')) {
    // expect(<numericLiteral>).toBe(<sameLiteral>)
    const literalEq = /expect\s*\(\s*(\d+|true|false|null|undefined|"[^"]*"|'[^']*'|`[^`]*`)\s*[^)]*\)\s*\.\s*toBe\s*\(\s*\1\s*\)/g
    for (const m of findAll(body, literalEq)) {
      push(out, 'F1', 'error', filePath, blk, m.index ?? 0,
        `Vacuous constant assertion (expect(${m[1]}).toBe(${m[1]})) — always passes regardless of implementation`, source)
    }
    // expect(<localConst>.length).toBe(<n>) where const declared in same file
    const lengthEq = /expect\s*\(\s*([A-Z_][A-Z_0-9]*|[a-z_][\w]*)\.length\s*[^)]*\)\s*\.\s*toBe\s*\(\s*(\d+)\s*\)/g
    for (const m of findAll(body, lengthEq)) {
      const ident = m[1]
      // Look for `const <ident> = [...]` in the same file source (rough heuristic)
      const declRegex = new RegExp(`\\b(?:const|let|var)\\s+${ident}\\s*[:=]\\s*\\[`, 'g')
      if (declRegex.test(source)) {
        push(out, 'F1', 'error', filePath, blk, m.index ?? 0,
          `Vacuous: expect(${ident}.length).toBe(${m[2]}) where ${ident} is a same-file local array — assertion is independent of implementation`, source)
      }
    }
  }

  // ---- F2: empty catch on network wait -------------------------------------
  if (shouldRun('F2')) {
    // page.waitForRequest(...).catch(() => null|void 0|undefined|0|false)
    const swallowedNet = /page\s*\.\s*(waitForRequest|waitForResponse)\s*\([\s\S]*?\)\s*\.\s*catch\s*\(\s*\(\s*\)\s*=>\s*(null|undefined|void\s*0|0|false|\{\s*\})\s*\)/g
    for (const m of findAll(body, swallowedNet)) {
      push(out, 'F2', 'error', filePath, blk, m.index ?? 0,
        `Network wait (${m[1]}) result swallowed by empty .catch — fails silently when request never fires`, source)
    }
    // try { await ...waitForResponse... } catch { /* empty or comment-only */ }
    const tryEmptyCatch = /try\s*\{[\s\S]*?(?:waitForRequest|waitForResponse)[\s\S]*?\}\s*catch\s*(?:\([^)]*\))?\s*\{\s*(?:\/\/[^\n]*\n\s*|\/\*[\s\S]*?\*\/\s*)*\}/g
    for (const m of findAll(body, tryEmptyCatch)) {
      push(out, 'F2', 'error', filePath, blk, m.index ?? 0,
        `try/catch around waitForRequest/Response with empty catch body`, source)
    }
  }

  // ---- F12: < 2 expect() calls ---------------------------------------------
  if (shouldRun('F12')) {
    const expectCount = findAll(body, /expect\s*\(/g).length
    // exception: pure URL-navigation tests
    const allowedSentinel = /@lint-allow\s+F12/.test(blk.headerComment)
    if (expectCount < 2 && !allowedSentinel) {
      out.push({
        rule: 'F12',
        severity: 'error',
        file: path.relative(REPO_ROOT, filePath),
        line: blk.startLine,
        column: 1,
        testTitle: blk.title,
        message: `Test has only ${expectCount} expect() call(s) — must have ≥2 to verify both action + outcome (use @lint-allow F12 with justification if intentional)`,
        snippet: blk.title,
      })
    }
  }
}

// ---------------------------------------------------------------------------
// Filter @lint-allow exemptions
// ---------------------------------------------------------------------------

function applyExemptions(violations: Violation[], blocks: Map<string, TestBlock[]>): Violation[] {
  return violations.filter((v) => {
    const fileBlocks = blocks.get(v.file) ?? []
    const blk = fileBlocks.find((b) => b.title === v.testTitle)
    if (!blk) return true
    const allowMatch = blk.headerComment.match(/@lint-allow\s+([\w,\s]+)/)
    if (!allowMatch) return true
    const allowed = allowMatch[1].split(/[\s,]+/).filter(Boolean)
    return !allowed.includes(v.rule)
  })
}

// ---------------------------------------------------------------------------
// Main
// ---------------------------------------------------------------------------

function applyRuleOverrides(violations: Violation[]): Violation[] {
  if (Object.keys(CONFIG.rule_overrides).length === 0) return violations
  return violations
    .map((v) => {
      const override = CONFIG.rule_overrides[v.rule]
      if (!override) return v
      if (override === 'off') return null
      return { ...v, severity: override as Severity }
    })
    .filter((v): v is Violation => v !== null)
}

function main(): void {
  // off mode — skip lint entirely.
  // When --json is requested (qa.sh / CI consumers), still emit a valid JSON
  // payload announcing the off state so the consumer can distinguish
  // "intentionally disabled" from "lint failed to run". Without this,
  // qa.sh sees empty stdout and reports "lint did not run" which is the
  // wrong signal — the user explicitly turned it off.
  if (CONFIG.mode === 'off' && !FLAGS.strict && !FLAGS.newOnly) {
    if (FLAGS.json) {
      process.stdout.write(JSON.stringify({
        summary: {
          mode: 'off',
          baseline_path: CONFIG.baseline_path,
          baseline_fingerprints: 0,
          files_scanned: 0,
          total_violations: 0,
          errors: 0,
          warnings: 0,
          new_violations_vs_baseline: 0,
          new_errors_vs_baseline: 0,
          skipped_reason: 'mode=off',
        },
        violations: [],
        new_violations: [],
      }, null, 2) + '\n')
    } else {
      console.log('[assertion-strength] mode=off — lint skipped')
    }
    return
  }

  const files = listSpecFiles()
  if (files.length === 0) {
    console.error('No spec files found under tests/e2e/specs/')
    process.exit(0)
  }

  const allViolations: Violation[] = []
  const blocksByFile = new Map<string, TestBlock[]>()

  for (const file of files) {
    const source = fs.readFileSync(file, 'utf8')
    const rel = path.relative(REPO_ROOT, file)
    const blocks = parseTestBlocks(source)
    blocksByFile.set(rel, blocks)
    allViolations.push(...lintFile(file, source))
  }

  const exempted = applyExemptions(allViolations, blocksByFile)
  const filtered = applyRuleOverrides(exempted)
  const errors = filtered.filter((v) => v.severity === 'error')
  const warns = filtered.filter((v) => v.severity === 'warn')

  // --- Baseline diff (always computed when baseline exists) ----------------
  const baseline = CONFIG.baseline_path ? loadBaseline(CONFIG.baseline_path) : null
  const newOnly = baseline
    ? filtered.filter((v) => !baseline.fingerprints.includes(violationFingerprint(v)))
    : filtered
  const newErrors = newOnly.filter((v) => v.severity === 'error')
  const newWarns = newOnly.filter((v) => v.severity === 'warn')

  // --- Update baseline (one-shot mode) -------------------------------------
  if (FLAGS.updateBaseline) {
    if (!CONFIG.baseline_path) {
      console.error('Cannot --update-baseline: assertion-strength-config.yaml has no baseline_path')
      process.exit(2)
    }
    const out = {
      generated_at: new Date().toISOString(),
      summary: { files_scanned: files.length, total_violations: filtered.length, errors: errors.length, warnings: warns.length },
      fingerprints: filtered.map(violationFingerprint),
    }
    const full = path.isAbsolute(CONFIG.baseline_path) ? CONFIG.baseline_path : path.join(REPO_ROOT, CONFIG.baseline_path)
    fs.mkdirSync(path.dirname(full), { recursive: true })
    fs.writeFileSync(full, JSON.stringify(out, null, 2) + '\n')
    console.log(`[assertion-strength] baseline updated → ${path.relative(REPO_ROOT, full)} (${filtered.length} violations recorded)`)
    return
  }

  // --- Output --------------------------------------------------------------
  if (FLAGS.json) {
    process.stdout.write(JSON.stringify({
      summary: {
        mode: CONFIG.mode,
        baseline_path: CONFIG.baseline_path,
        baseline_fingerprints: baseline?.fingerprints.length ?? 0,
        files_scanned: files.length,
        total_violations: filtered.length,
        errors: errors.length,
        warnings: warns.length,
        new_violations_vs_baseline: newOnly.length,
        new_errors_vs_baseline: newErrors.length,
      },
      violations: filtered,
      new_violations: newOnly,
    }, null, 2) + '\n')
  } else {
    printHumanReport(files.length, filtered, newOnly, baseline)
  }

  // --- Exit code logic -----------------------------------------------------
  // Priority: --strict (legacy: any error fails) > --new-only > config.mode
  if (FLAGS.strict) {
    if (errors.length > 0) process.exit(1)
    return
  }
  if (FLAGS.newOnly) {
    if (newErrors.length > 0) process.exit(1)
    return
  }
  if (CONFIG.mode === 'strict' && newErrors.length > 0) {
    console.error(`\n[assertion-strength] mode=strict + ${newErrors.length} new error(s) vs baseline → can-close BLOCKED\n`)
    process.exit(1)
  }
  // warn-only / off → never block
}

function printHumanReport(
  filesScanned: number,
  violations: Violation[],
  newOnly: Violation[],
  baseline: BaselineFile | null,
): void {
  const errors = violations.filter((v) => v.severity === 'error')
  const warns = violations.filter((v) => v.severity === 'warn')
  const newErrors = newOnly.filter((v) => v.severity === 'error')
  const newWarns = newOnly.filter((v) => v.severity === 'warn')

  // Group by rule
  const byRule = new Map<string, Violation[]>()
  for (const v of violations) {
    if (!byRule.has(v.rule)) byRule.set(v.rule, [])
    byRule.get(v.rule)!.push(v)
  }

  console.log('\n=== assertion-strength lint ===\n')
  console.log(`Mode: ${CONFIG.mode}` + (CONFIG.baseline_path ? `  baseline: ${CONFIG.baseline_path}` : ''))
  console.log(`Scanned ${filesScanned} spec files.`)
  console.log(`Total violations: ${violations.length}  (errors: ${errors.length}, warnings: ${warns.length})`)
  if (baseline) {
    console.log(`Baseline tracks ${baseline.fingerprints.length} known violation(s); new vs baseline: ${newOnly.length} (errors: ${newErrors.length}, warnings: ${newWarns.length})`)
  }
  console.log('')

  if (violations.length === 0) {
    console.log('  ✅ No violations.\n')
    return
  }

  console.log('Violations grouped by rule:\n')
  const ruleOrder = ['F1', 'F2', 'F12']
  for (const rule of ruleOrder) {
    const list = byRule.get(rule)
    if (!list || list.length === 0) continue
    const sev = list[0].severity
    const sevTag = sev === 'error' ? '🔴 error' : '🟡  warn'
    console.log(`  [${rule}] ${sevTag} — ${list.length} occurrence(s)`)
    for (const v of list.slice(0, 5)) {
      const title = v.testTitle ? ` :: ${v.testTitle}` : ''
      console.log(`     ${v.file}:${v.line}${title}`)
      console.log(`        ${v.message}`)
    }
    if (list.length > 5) console.log(`     ... and ${list.length - 5} more`)
    console.log('')
  }

  console.log('Top files by violation count:')
  const byFile = new Map<string, number>()
  for (const v of violations) byFile.set(v.file, (byFile.get(v.file) ?? 0) + 1)
  const sorted = [...byFile.entries()].sort((a, b) => b[1] - a[1]).slice(0, 10)
  for (const [file, n] of sorted) console.log(`  ${n.toString().padStart(3)}  ${file}`)
  console.log('')
}

main()
