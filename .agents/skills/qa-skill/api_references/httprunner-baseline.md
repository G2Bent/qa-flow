# HttpRunner Baseline

Use this reference for the minimum HttpRunner facts that shape this skill.

## Core YAML Shape

- HttpRunner YAML cases are centered on `config` and `teststeps`.
- `config.name` is the short case title.
- Each item in `teststeps` uses a short `name`.
- YAML comments are safe for long-form human guidance because they do not affect execution.

## Common Executable Features

Use these native HttpRunner features instead of inventing custom execution fields:

- `variables`
- `request`
- `extract`
- `validate`
- `setup_hooks`
- `teardown_hooks`

Keep long-form case narration in comments, not in custom executable keys.
For built-in `${...}` function calls that already exist in `hrp`, read `builtin-functions.md`.
For built-in `validate` assertion names and aliases, read `builtin-validators.md`.
For JMESPath expression syntax used by `extract` and `validate.check`, read `jmespath-syntax.md`.

## Extraction and Validation Expressions

- HttpRunner uses JMESPath expressions to extract values from response objects.
- In YAML, `extract` values should be written as JMESPath strings, for example:
  - `rule_id: "body.data.id"`
  - `item_ids: "body.data.items[].id"`
- Response validation checks commonly use the same JMESPath expressions in the `check` position, for example:
  - `- eq: ["body.data.id", "${rule_id}"]`
  - `- contains: ["body.data.items[].id", "${rule_id}"]`
- Quote JMESPath expressions in YAML whenever they contain brackets, wildcard syntax, or quoted identifiers.
- Do not invent JSONPath syntax. For this skill, prefer JMESPath consistently in both `extract` and response-body `validate` checks.
