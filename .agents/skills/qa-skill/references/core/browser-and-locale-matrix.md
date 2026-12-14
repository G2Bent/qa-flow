# Browser and locale matrix

Two dimensions that are cheap to declare and expensive to fake. This file says how the flow
handles them: who decides, what the artifacts have to contain, and what the gate will reject.

## 1. The decision belongs to the requirement, not to the runner

Both dimensions are **quality dimensions** like performance or security. Each one is either

- **in scope** — the requirement says which engines / locales matter, the manifest declares them,
  the run covers them, and the report shows the evidence, or
- **out of scope** — the report carries a row in `未覆盖维度` (unverified dimensions) with a reason,
  an owner who accepts the gap, and a trigger that forces a re-test.

Silence is not an option. A dimension nobody mentioned is a dimension nobody decided, and a green
run then reads as coverage of something that was never tested.

Read the requirement for these signals before deciding:

| Signal in the requirement | Dimension |
| --- | --- |
| "支持 Chrome / Firefox / Safari", a browser support matrix, an enterprise customer on one browser | cross-browser |
| multiple languages, a locale switch, "海外版", currency / date / number formatting | i18n |
| responsive breakpoints, "移动端", an app + web mix | mobile (needs device profiles, not just engines) |

## 2. Cross-browser: the matrix multiplies the cases, it does not add them

The important part: **one case, several engines.** Do not write a separate case per engine for the
same flow — that produces N copies of one assertion and N places to keep in sync. Instead the
manifest declares the engines once and the same suite runs on each:

```json
"matrix": { "browsers": ["chromium", "firefox", "webkit"], "locales": ["zh-CN", "en-US"] }
```

`tests/e2e/playwright.config.ts` turns every entry of `QA_BROWSERS` into one Playwright project, so
`chromium,firefox,webkit` runs each test three times and the report count multiplies with it.

**Write a dedicated case only when the risk is engine-specific**, and then assert the divergence
itself rather than repeating a flow:

| Engine-specific risk | What the case asserts |
| --- | --- |
| `Intl` date / number formatting data differs per engine | rendered label equals what the API returned for that locale, on every engine |
| CSS layout (sticky, scrollbar, viewport units) | the measurable outcome (element reachable and at the expected offset), not a screenshot diff |
| Input semantics (IME, autofill, file picker) | the resulting state after input, driven through the real interaction |
| Media / PDF / clipboard APIs | capability probe, then the behaviour it enables |

`msedge` and `chrome` are **channel** engines: Playwright drives the copy installed on the machine
instead of downloading one. They belong in the matrix only when the supported-browser list names
them, and `doctor` checks they exist — a channel entry on a machine without that browser fails the
run at startup rather than being skipped silently.

## 3. i18n: pin the default, then vary one axis at a time

Rules that keep a locale suite from producing noise:

1. **Pin the product default** (`QA_DEFAULT_LOCALE`). Playwright otherwise adopts the host's locale,
   so the same spec passes on a `zh-CN` laptop and fails on `en-US` CI. That is a test defect
   masquerading as a product defect.
2. **Vary one axis per run.** A matrix of locales × engines is legitimate but it multiplies again;
   decide whether the locale risk is per-engine or global before paying for both.
3. **Assert against the contract, not against prose.** The API is the baseline: the UI must show the
   string the API produced for that locale. A hard-coded `Jan 1, 2026` in a spec fails the day
   someone changes the formatting option.
4. **Always cover the fallback.** An unsupported locale must fall back *visibly* (a header, a field),
   not silently. Silent fallback is how a "translated" product ships in the wrong language.
5. **Do not localise the test data.** Seed data stays in whatever language the product seeds.

What a locale case is worth writing for:

| Case | Assertion |
| --- | --- |
| message translation | same error code, different message per locale; code never changes with the language |
| date / number / currency | same instant or amount, different rendering; raw ISO unchanged |
| region-less tag (`en`, `zh`) | maps onto the supported variant, not passed through raw |
| unsupported locale | default locale returned **and** announced |
| locale switch in the UI | rendering changes, session stays |

## 4. What the close gate rejects

| Condition | Error |
| --- | --- |
| `matrix.browsers` names an engine the runner does not know | CLOSE-GATE-15 |
| `matrix` declared but `browsers` empty | CLOSE-GATE-15 |
| `matrix.default_locale` not in `matrix.locales` | CLOSE-GATE-15 |
| an engine in `matrix.browsers` is never mentioned in the execution report | CLOSE-GATE-15 |
| a locale in `matrix.locales` is never mentioned in the execution report | CLOSE-GATE-15 |
| `Test scope` excludes a dimension with no `未覆盖维度` row, or a row with no owner | CLOSE-GATE-07 |

The report check is deliberately textual: the point is that a human reading the report can see which
engines and locales actually ran. A matrix that exists only in `qa.env` is a wish.

## 5. Cost, and why the default is one engine

Three engines ≈ three times the wall clock. Measured on the demo (15 UI cases): 12.9 s on chromium
alone, 1.1 min across chromium + firefox + webkit. So:

- default is `chromium` alone;
- add engines when the supported-browser list justifies it, and say so in the manifest;
- keep the per-engine suite off the critical path of every local run — the matrix is a CI /
  pre-release activity, not something every edit pays for.