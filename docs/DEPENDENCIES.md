# Dependencies and self-check

A workflow most often dies from "discovering a missing dependency halfway through". So qa-flow splits its
dependencies into three tiers and provides the entry point `scripts/qa.sh doctor` — it judges by **the node you
are working on**, and hands you a command for every gap.

## Three tiers

| Tier | Contains | Required from | What happens without it |
|---|---|---|---|
| **required** | bash, python3.9+, PyYAML, git | any node | `qa.sh` does not start at all |
| **advanced** | Node 20+, npm, tsx (installed by `npm ci`), pytest | `automation` onwards | you can design and review, but cannot write or validate scripts |
| **execution** | the Playwright package plus browsers (UI), HTTPRunner or pytest (API) | `execution` | you can reach execution, but cannot really run |

The third tier branches: the Playwright browser is required only when the repository holds
`tests/e2e/specs/**.spec.ts`; an API suite written in pytest needs no `hrp` (`.py` and `.yaml` are treated alike by the gates).

## Checking and installing with doctor

```bash
./scripts/qa.sh doctor                  # everything; non-zero exit only for missing required items
./scripts/qa.sh doctor --for automation # only what writing up to automation needs
./scripts/qa.sh doctor --for execution  # only what a real run needs
./scripts/qa.sh doctor --install        # install whatever is missing (latest versions), then re-check
```

The output is three columns: item / level (required, advanced, not needed yet) / status. `--install` does this:

| Missing item | What doctor does |
|---|---|
| PyYAML | creates `.venv` if absent, then `.venv/bin/pip install -U pyyaml` |
| pytest | `.venv/bin/pip install -U pytest` (installs into the current interpreter when there is no venv) |
| tsx / Playwright package | `npm install` (resolving within the ranges in `package.json`) |
| Playwright browsers | one item per engine in `QA_BROWSERS`: `npx playwright install --with-deps <engine>` for chromium / firefox / webkit. `msedge` / `chrome` are channel builds — doctor tells you to install the vendor browser instead of downloading one, because Playwright drives the copy on the machine |
| HTTPRunner | `go install github.com/httprunner/hrp@latest` when `go` exists, `brew install hrp` on macOS with brew |
| Node / npm / git / python | commands only, never installed for you — these change the system, so they are left to you or your package manager |

## Timing

- `init` ends by suggesting a `doctor` run;
- `enter` / `complete` check automatically at the `automation` and `execution` boundaries, printing any gap and the command that fixes it;
- by default it warns rather than blocks — because one legitimate usage is "write artifacts locally, run execution in CI or another machine, then backfill the report";
- to force blocking (a CI that guarantees a complete environment, for example), export `QA_STRICT_ENV=1` and `enter`/`complete` fail outright on a gap.

## Offline and proxied environments

- Playwright browsers can be pre-seeded: run `npx playwright install chromium firefox webkit` once on a networked machine and
  copy the whole cache directory (macOS `~/Library/Caches/ms-playwright`, Linux `~/.cache/ms-playwright`);
- Python dependencies: `pip download -r scripts/requirements.txt -d wheels`, then offline
  `pip install --no-index --find-links wheels`;
- npm dependencies: `npm ci` first and then package `node_modules`, or configure an internal registry;
- `doctor` never touches the network: it only checks what exists locally and never tries to download.

## What to check beyond the environment

`doctor` covers only the toolchain. The business configuration (target site URL, account, seeding command, how
the report is published) lives in `qa.env`; `doctor` reports whether `qa.env` exists but never validates its
values — the fastest way to do that is
`cd tests/e2e && npx playwright test --list` (config resolution only, no browser).
