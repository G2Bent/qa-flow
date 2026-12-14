#!/usr/bin/env tsx
/**
 * lint-spec-fidelity — deterministic anti-drift gate for the automation layer
 * (Playwright specs + HTTPRunner yamls), sibling to lint-case-design.ts.
 *
 * Philosophy: case-design lint guards the *case markdown*; this lint guards the
 * *executable assertions*. It mechanizes the "green ≠ covered" + "single source
 * of truth" + "navigate by a unique key" gates that this repo kept failing on:
 *
 *   S1 hollow stub (error) — a test whose ONLY assertion is `expect(body).toBeVisible()`
 *                        / "Verify page rendered". Passes green but asserts no AC.
 *   S2 fuzzy-key navigation (warn) — navigating by `a[href*="/os/orders/"] ….first()` or
 *                        `getByRole('link',{name:/#<orderNumber>/}).first()`.
 *                        Order numbers are NOT unique across stores → lands on the
 *                        wrong store's order. Use `a[href*="/os/orders/${seed.id}"]`.
 *   S3 hardcoded instance value (warn) — a catalog instance value hardcoded as a literal in the
 *                        spec instead of referenced via seed.<field>. (Single source.)
 *   S4 inline skip (warn)— `test.skip(true, '…')` inside a test body. Legit (FE_NI /
 *                        data_insufficient) but MUST be surfaced — a naive
 *                        "N passed" hides these. Report the reason.
 *   Y1 hardcoded yaml expectation (warn) — an HTTPRunner `expect:` value that duplicates a catalog
 *                        instance value → a 3rd copy of the truth that drifts.
 *                        Reference a seed var / generate from field_matrix instead.
 *
 * Usage (identical to lint-case-design):
 *   npx tsx scripts/lint-spec-fidelity.ts
 *   npx tsx scripts/lint-spec-fidelity.ts --files a.spec.ts,b.yaml
 *   npx tsx scripts/lint-spec-fidelity.ts --strict
 *   npx tsx scripts/lint-spec-fidelity.ts --json
 */
import * as fs from 'node:fs'
import * as path from 'node:path'
import { execSync } from 'node:child_process'

interface Finding {
  file: string
  line: number
  rule: string
  level: 'error' | 'warn'
  caseId: string | null
  msg: string
}

// S3 / Y1 — catalog instance values: reference them through seedKey, never hardcode.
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
const CATALOG_VALUES = loadCatalogInstanceValues()

// Inline suppression (eslint-disable style): a `fidelity-ignore: <RULE> <reason>`
// comment in the test block (block-level S1/S2/S4) or on/above the line (S3/Y1)
// silences that rule for an intentional/false-positive case. Reason is required
// by convention so the exception is documented, not hidden.
const ignoreRe = (rule: string) => new RegExp(`fidelity-ignore:[^\\n]*\\b${rule}\\b`)

function parseArgs() {
  const argv = process.argv.slice(2)
  const get = (flag: string) => {
    const i = argv.indexOf(flag)
    return i >= 0 ? argv[i + 1] : undefined
  }
  return {
    files: get('--files')?.split(',').map((s) => s.trim()).filter(Boolean),
    strict: argv.includes('--strict'),
    json: argv.includes('--json'),
  }
}

function defaultFiles(): string[] {
  try {
    const specs = execSync(`git ls-files 'tests/e2e/specs/**/*.spec.ts'`, { encoding: 'utf8' })
    const yamls = execSync(`git ls-files 'tests/integration/**/*.yaml'`, { encoding: 'utf8' })
    return [...specs.split('\n'), ...yamls.split('\n')]
      .map((s) => s.trim())
      .filter((f) => f && !path.basename(f).startsWith('_')) // skip _auth-jwt-example etc.
  } catch {
    return []
  }
}

const lineOf = (text: string, index: number) => text.slice(0, index).split('\n').length

// ---- Playwright spec ----
function lintSpecFile(file: string): Finding[] {
  const found: Finding[] = []
  const text = fs.readFileSync(file, 'utf8')

  // Split into per-test blocks. Each block starts at a `test(` / `test.skip(` /
  // `test.fixme(` declaration and runs until the next one.
  const starts: number[] = []
  const re = /(^|\n)\s*test(?:\.skip|\.fixme)?\s*\(/g
  let m: RegExpExecArray | null
  while ((m = re.exec(text))) starts.push(m.index + (m[1] ? 1 : 0))
  for (let i = 0; i < starts.length; i++) {
    const block = text.slice(starts[i], i + 1 < starts.length ? starts[i + 1] : undefined)
    const startLine = lineOf(text, starts[i])
    const titleM = block.match(/test(?:\.skip|\.fixme)?\s*\(\s*['"`]([^'"`]+)/)
    const title = titleM?.[1] ?? '(anonymous)'
    const cidM = block.match(/TC-[A-Z]+(?:-[A-Z]+)*-\d{3}[A-Z]?/)
    const caseId = cidM?.[0] ?? null

    const staticSkip = /^\s*test\.skip\s*\(\s*['"`]/.test(block) // test.skip('title', …) — whole test off
    const inlineSkipM = block.match(/test\.(?:skip|fixme)\s*\(\s*true\s*,\s*['"`]([^'"`]{0,80})/)
    const inlineSkip = !!inlineSkipM || /test\.(?:skip|fixme)\s*\(\s*true\b/.test(block)
    const isMock = /page\.route\s*\(/.test(block)
    const nExpect = (block.match(/\bexpect\s*\(/g) || []).length
    const onlyBody =
      (nExpect <= 1 && /locator\(\s*['"]body['"]\s*\)/.test(block)) ||
      /Verify page rendered|Verify Orders heading/.test(block)

    // S4 — inline skip: surface reason (so reports never hide FE_NI / data_insufficient)
    if (inlineSkip) {
      found.push({
        file, line: startLine, rule: 'S4', level: 'warn', caseId,
        msg: `inline test.skip(true) — it will not run: ${inlineSkipM?.[1] ?? '(no reason, add one)'} (the report must count skips explicitly, never as pass)`,
      })
    }
    // S1 — hollow stub (only count a test that actually runs)
    if (onlyBody && !staticSkip && !inlineSkip && !isMock && !ignoreRe('S1').test(block)) {
      found.push({
        file, line: startLine, rule: 'S1', level: 'error', caseId,
        msg: `hollow stub "${title.slice(0, 40)}" — its only assertion is body visibility / page render, no Layer 3 AC asserted (green means nothing)`,
      })
    }
    // S2 — navigation by ambiguous key (within this test)
    if (!staticSkip && !inlineSkip && !ignoreRe('S2').test(block)) {
      if (/href\*=\s*[`'"]\/os\/orders\/[`'"]/.test(block) && /\.first\(\)/.test(block)) {
        found.push({
          file, line: startLine, rule: 'S2', level: 'warn', caseId,
          msg: `navigation by a non-unique key: a[href*="/os/orders/"] … .first(). Order numbers are not unique across shops, so this can click another shop's order — use a[href*="/os/orders/\${seed.id}"]`,
        })
      } else if (/getByRole\(\s*['"]link['"][\s\S]{0,80}orderNumber[\s\S]{0,40}\.first\(\)/.test(block)) {
        found.push({
          file, line: startLine, rule: 'S2', level: 'warn', caseId,
          msg: `navigation by order-number link + .first() — same-number-across-shops risk; locate with seed.id`,
        })
      }
    }
  }

  // S3 — hardcoded catalog instance value as a literal (line scan; seed.<field>
  // references don't contain the literal so they won't match — only true hardcodes do)
  const allLines = text.split('\n')
  allLines.forEach((line, idx) => {
    if (!/getByText\(|toContain\(|toHaveText\(|toMatch\(|expect\(/.test(line)) return
    if (ignoreRe('S3').test(line) || ignoreRe('S3').test(allLines[idx - 1] ?? '') || ignoreRe('S3').test(allLines[idx - 2] ?? '')) return
    for (const iv of CATALOG_VALUES) {
      if (line.includes(`'${iv.value}'`) || line.includes(`"${iv.value}"`) || line.includes(`\`${iv.value}\``)) {
        found.push({
          file, line: idx + 1, rule: 'S3', level: 'warn', caseId: null,
          msg: `hardcoded instance value "${iv.value}" (= catalog seed \`${iv.seedKey}\`.${iv.field}) — reference seed.${iv.field} instead of keeping a second copy`,
        })
      }
    }
  })
  return found
}

// ---- HTTPRunner yaml ----
function lintYamlFile(file: string): Finding[] {
  const found: Finding[] = []
  const lines = fs.readFileSync(file, 'utf8').split('\n')
  lines.forEach((line, idx) => {
    // only `expect:`/`expected:` value lines
    if (!/\bexpect(ed)?\s*:/.test(line)) return
    for (const iv of CATALOG_VALUES) {
      if (line.includes(`'${iv.value}'`) || line.includes(`"${iv.value}"`) || line.includes(`: ${iv.value}`)) {
        found.push({
          file, line: idx + 1, rule: 'Y1', level: 'warn', caseId: null,
          msg: `hardcoded yaml expectation "${iv.value}" (= catalog seed \`${iv.seedKey}\`.${iv.field}) — that is a third copy of the truth and will drift from catalog/live; generate it from field_matrix/seed`,
        })
        break // one finding per line is enough
      }
    }
  })
  return found
}

function main() {
  const args = parseArgs()
  const files = (args.files && args.files.length ? args.files : defaultFiles()).filter((f) => fs.existsSync(f))
  const findings = files.flatMap((f) => (f.endsWith('.yaml') ? lintYamlFile(f) : lintSpecFile(f)))
  const errors = findings.filter((f) => f.level === 'error')
  const warns = findings.filter((f) => f.level === 'warn')

  if (args.json) {
    console.log(JSON.stringify({ files: files.length, errors: errors.length, warns: warns.length, findings }, null, 2))
  } else {
    const byRule = (r: string) => findings.filter((f) => f.rule === r).length
    console.log(`--- lint-spec-fidelity --- ${files.length} file(s), ${errors.length} error(s) + ${warns.length} warn(s)`)
    console.log(`    S1 hollow stub=${byRule('S1')}  S2 fuzzy-key navigation=${byRule('S2')}  S3 spec hardcoded value=${byRule('S3')}  S4 inline-skip=${byRule('S4')}  Y1 yaml hardcoded value=${byRule('Y1')}`)
    for (const f of findings) {
      console.log(`  [${f.rule}] ${f.level} ${f.file}:${f.line} ${f.caseId ? `(${f.caseId}) ` : ''}:: ${f.msg}`)
    }
    if (!args.strict && errors.length) console.log('(warn-only — not failing. Pass --strict to enforce.)')
  }
  if (args.strict && errors.length) process.exit(1)
}

main()
