# Requirement clause registry: <feature>

> This file is the single registry of "which clauses this feature must honour". Its path is fixed:
> `tests/qa/functional/<feature>/00-<any name>.md` (the `00-` prefix marks it as a meta file, so it
> is never treated as a case file).
>
> Why a separate registry: requirement files live under `product/prds/`, cases live under
> `tests/qa/functional/`, and gate G1 reconciles only the clauses registered here against case rows.
> Without this file clause coverage cannot be computed and `complete` turns red with
> "no clause ids in the requirement document".
>
> Prefixes are limited to AC / US / FLOW / REQ / SPEC and must be followed by a number.

- Requirement file: <product/prds/product/<feature>.md or product/prds/technical/<feature>.md>
- Requirement type: <product / technical>

| Clause | Description | Guarded by |
| --- | --- | --- |
| AC-01 | <one sentence that can be verified> | <Playwright / API / manual> |
| AC-02 | <one sentence that can be verified> | <Playwright / API / manual> |

## Out of scope for this round

> State explicitly what is **not** guarded. Otherwise everything mentioned upstream silently counts
> as covered.
> Clause ids listed here do not count as coverage — writing them here means "not guarded this round".

- <e.g. multi-coupon stacking and cross-border tax have their own requirement upstream, no clauses registered here this round>
